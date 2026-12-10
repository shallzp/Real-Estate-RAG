"""Dataset-scoped semantic retrieval of property records."""

from __future__ import annotations

import logging
import math
from typing import Any

from app.core.config import settings
from app.embeddings.model import generate_embedding, preprocess_embedding_text
from app.retrieval.filters import FilterValidationError, build_metadata_filter
from app.vectorstore.chroma_client import (
    CollectionNotFoundError,
    VectorStoreError,
    has_documents,
    query_documents,
)

logger = logging.getLogger(__name__)


class RetrievalInputError(ValueError):
    """Raised when a query or top-k value is invalid."""


class DatasetNotFoundError(LookupError):
    """Raised when the requested dataset has no indexed property records."""


def retrieve_properties(
    query: str,
    dataset_id: str,
    top_k: int = settings.retrieval_default_top_k,
    filters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return semantically similar properties matching exact metadata filters.

    ChromaDB cosine distances are returned as ``distance``; lower values mean
    closer vectors, but distance does not guarantee factual relevance.
    """
    if not isinstance(query, str):
        raise RetrievalInputError("Query must be a string.")
    try:
        normalized_query = preprocess_embedding_text(query)
    except (TypeError, ValueError) as error:
        raise RetrievalInputError("Query cannot be empty.") from error

    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise RetrievalInputError("dataset_id must be a non-empty string.")
    dataset_id = dataset_id.strip()
    if isinstance(top_k, bool) or not isinstance(top_k, int):
        raise RetrievalInputError("top_k must be an integer.")
    if top_k <= 0:
        raise RetrievalInputError("top_k must be greater than zero.")
    if top_k > settings.retrieval_max_top_k:
        raise RetrievalInputError(
            f"top_k cannot exceed the configured maximum "
            f"({settings.retrieval_max_top_k})."
        )

    try:
        where = build_metadata_filter(dataset_id, filters)
    except FilterValidationError:
        raise

    try:
        dataset_exists = has_documents({"dataset_id": dataset_id})
    except CollectionNotFoundError as error:
        raise DatasetNotFoundError(
            f"Dataset '{dataset_id}' has no indexed property records."
        ) from error
    except VectorStoreError:
        logger.exception("Unable to check indexed records for dataset '%s'.", dataset_id)
        raise

    if not dataset_exists:
        raise DatasetNotFoundError(
            f"Dataset '{dataset_id}' has no indexed property records."
        )

    query_embedding = generate_embedding(normalized_query)
    try:
        matches = query_documents(query_embedding, where, top_k)
    except VectorStoreError:
        logger.exception("Property retrieval failed for dataset '%s'.", dataset_id)
        raise

    ids = matches["ids"][0]
    documents = matches["documents"][0]
    metadatas = matches["metadatas"][0]
    distances = matches["distances"][0]

    results: list[dict[str, Any]] = []
    for document_id, document, metadata, distance in zip(
        ids,
        documents,
        metadatas,
        distances,
        strict=True,
    ):
        property_id = metadata.get("property_id")
        result_dataset_id = metadata.get("dataset_id")
        if not isinstance(property_id, str) or result_dataset_id != dataset_id:
            raise VectorStoreError(
                f"Stored record '{document_id}' has invalid source metadata."
            )
        numeric_distance = float(distance)
        if not math.isfinite(numeric_distance):
            raise VectorStoreError(
                f"Stored record '{document_id}' has a non-finite distance."
            )
        results.append(
            {
                "document_id": document_id,
                "property_id": property_id,
                "document": document,
                "metadata": metadata,
                "distance": numeric_distance,
                "dataset_id": result_dataset_id,
            }
        )

    return results
