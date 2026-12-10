"""Managed Sentence Transformers model and Chroma-compatible embeddings."""

from __future__ import annotations

import logging
import math
import threading
import unicodedata
from collections.abc import Iterator, Sequence
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmbeddingError(RuntimeError):
    """Raised when an embedding model cannot load or encode valid input."""


class EmbeddingModelManager:
    """Lazily load and retain one model instance per configured model name."""

    def __init__(self) -> None:
        self._model: Any | None = None
        self._model_name: str | None = None
        self._lock = threading.Lock()
        self._inference_lock = threading.Lock()

    def _load_model(self, model_name: str) -> Any:
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(model_name)

    def get_model(self) -> Any:
        model_name = settings.embedding_model_name.strip()
        if not model_name:
            raise EmbeddingError("The embedding model name cannot be empty.")

        if self._model is not None and self._model_name == model_name:
            return self._model

        with self._lock:
            if self._model is not None and self._model_name == model_name:
                return self._model
            try:
                model = self._load_model(model_name)
            except Exception as error:
                logger.exception("Unable to load embedding model '%s'.", model_name)
                raise EmbeddingError(
                    f"Unable to load embedding model '{model_name}'."
                ) from error

            self._model = model
            self._model_name = model_name
            logger.info("Loaded embedding model '%s'.", model_name)
            return model

    def encode(self, texts: Sequence[str], **options: Any) -> Any:
        """Serialize inference batches to bound concurrent model memory use."""
        model = self.get_model()
        with self._inference_lock:
            return model.encode(list(texts), **options)


embedding_model_manager = EmbeddingModelManager()


def preprocess_embedding_text(text: str) -> str:
    """Apply the shared normalization used for documents and future queries."""
    if not isinstance(text, str):
        raise TypeError("Embedding input must be a string.")
    normalized = " ".join(unicodedata.normalize("NFKC", text).split())
    if not normalized:
        raise ValueError("Embedding input cannot be empty.")
    return normalized


def _validate_batch_size(batch_size: int | None) -> int:
    resolved_batch_size = (
        settings.embedding_batch_size if batch_size is None else batch_size
    )
    if isinstance(resolved_batch_size, bool) or not isinstance(resolved_batch_size, int):
        raise TypeError("Embedding batch size must be an integer.")
    if resolved_batch_size <= 0:
        raise ValueError("Embedding batch size must be greater than zero.")
    return resolved_batch_size


def _validated_vectors(encoded: Any, expected_count: int) -> list[list[float]]:
    try:
        vectors = encoded.tolist()
    except AttributeError as error:
        raise EmbeddingError("The embedding model returned an invalid result.") from error

    if not isinstance(vectors, list) or len(vectors) != expected_count:
        raise EmbeddingError(
            "The embedding model returned an unexpected number of vectors."
        )

    result: list[list[float]] = []
    expected_dimension: int | None = None
    for vector in vectors:
        if not isinstance(vector, list) or not vector:
            raise EmbeddingError("The embedding model returned an empty vector.")
        if expected_dimension is None:
            expected_dimension = len(vector)
        if len(vector) != expected_dimension:
            raise EmbeddingError("The embedding model returned inconsistent dimensions.")

        converted: list[float] = []
        for value in vector:
            try:
                numeric_value = float(value)
            except (TypeError, ValueError, OverflowError) as error:
                raise EmbeddingError(
                    "The embedding model returned a non-numeric value."
                ) from error
            if not math.isfinite(numeric_value):
                raise EmbeddingError(
                    "The embedding model returned a non-finite value."
                )
            converted.append(numeric_value)
        result.append(converted)
    return result


def _encode_batch(texts: Sequence[str]) -> list[list[float]]:
    try:
        encoded = embedding_model_manager.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=settings.embedding_normalize_embeddings,
            show_progress_bar=False,
        )
    except Exception as error:
        logger.exception("Embedding model failed to encode a batch.")
        raise EmbeddingError("The embedding model failed to encode the input.") from error
    return _validated_vectors(encoded, expected_count=len(texts))


def iter_embedding_batches(
    text_list: Sequence[str],
    batch_size: int | None = None,
) -> Iterator[list[list[float]]]:
    """Yield encoded batches, limiting peak model-encoding memory usage."""
    if isinstance(text_list, (str, bytes)) or not isinstance(text_list, Sequence):
        raise TypeError("Embedding input must be a sequence of strings.")

    resolved_batch_size = _validate_batch_size(batch_size)
    normalized_texts = [preprocess_embedding_text(text) for text in text_list]
    for start in range(0, len(normalized_texts), resolved_batch_size):
        batch = normalized_texts[start : start + resolved_batch_size]
        yield _encode_batch(batch)


def generate_embeddings(
    text_list: Sequence[str],
    batch_size: int | None = None,
) -> list[list[float]]:
    """Generate vectors for multiple texts and return Python float lists.

    An empty text list returns an empty list. Individual blank documents are
    invalid and raise ``ValueError``. Results are compatible with ChromaDB's
    ``embeddings`` argument; no vectors are synthesized on failure.
    """
    vectors: list[list[float]] = []
    for batch in iter_embedding_batches(text_list, batch_size=batch_size):
        vectors.extend(batch)
    return vectors


def generate_embedding(text: str) -> list[float]:
    """Generate one Chroma-compatible vector using the shared model pipeline."""
    return generate_embeddings([text], batch_size=1)[0]
