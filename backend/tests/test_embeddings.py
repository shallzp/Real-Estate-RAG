import math
from typing import Any

import pytest

from app.embeddings import model as embedding_module
from app.embeddings.model import (
    EmbeddingModelManager,
    generate_embedding,
    generate_embeddings,
)


PROPERTY_DOCUMENT = (
    "Property Type: Apartment. Bedrooms: 2. Bathrooms: 2. "
    "Rental Price: 2500. Location: Guildford. "
    "Property Description: Two bedroom apartment."
)


def test_single_property_document_embedding_is_finite_and_dimensioned() -> None:
    vector = generate_embedding(PROPERTY_DOCUMENT)

    assert len(vector) == 384
    assert all(isinstance(value, float) and math.isfinite(value) for value in vector)


def test_multiple_documents_generate_one_vector_each() -> None:
    vectors = generate_embeddings(
        [
            PROPERTY_DOCUMENT,
            "Property Type: Flat. Bedrooms: 1. Rental Price: 850. "
            "Location: Cheltenham.",
        ],
        batch_size=1,
    )

    assert len(vectors) == 2
    assert len(vectors[0]) == len(vectors[1]) == 384
    assert all(math.isfinite(value) for vector in vectors for value in vector)


def test_large_input_is_encoded_in_configured_batches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = embedding_module.embedding_model_manager
    original_encode = manager.encode
    batch_sizes: list[int] = []

    def track_batch_size(texts: list[str], **options: Any) -> Any:
        batch_sizes.append(len(texts))
        return original_encode(texts, **options)

    monkeypatch.setattr(manager, "encode", track_batch_size)

    vectors = generate_embeddings(
        [PROPERTY_DOCUMENT, PROPERTY_DOCUMENT, PROPERTY_DOCUMENT],
        batch_size=2,
    )

    assert len(vectors) == 3
    assert batch_sizes == [2, 1]


def test_empty_list_returns_no_embeddings() -> None:
    assert generate_embeddings([]) == []


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("  \n ", ValueError),
        (None, TypeError),
    ],
)
def test_invalid_document_text_is_rejected(text: object, error: type[Exception]) -> None:
    with pytest.raises(error):
        generate_embedding(text)  # type: ignore[arg-type]


def test_model_manager_loads_model_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded_model = embedding_module.embedding_model_manager.get_model()
    manager = EmbeddingModelManager()
    load_count = 0

    def return_loaded_model(model_name: str) -> object:
        nonlocal load_count
        assert model_name == embedding_module.settings.embedding_model_name
        load_count += 1
        return loaded_model

    monkeypatch.setattr(manager, "_load_model", return_loaded_model)

    first = manager.get_model()
    second = manager.get_model()

    assert first is second is loaded_model
    assert load_count == 1


def test_model_loading_failure_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = EmbeddingModelManager()

    def fail_to_load(_: str) -> object:
        raise RuntimeError("model files unavailable")

    monkeypatch.setattr(manager, "_load_model", fail_to_load)

    with pytest.raises(embedding_module.EmbeddingError, match="Unable to load"):
        manager.get_model()


def test_batch_size_must_be_positive() -> None:
    with pytest.raises(ValueError, match="greater than zero"):
        generate_embeddings([PROPERTY_DOCUMENT], batch_size=0)


def test_encoding_failure_is_reported_without_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = embedding_module.EmbeddingModelManager()

    class BrokenEncoder:
        def encode(self, texts: object, **options: Any) -> object:
            del texts, options
            raise RuntimeError("model unavailable")

    monkeypatch.setattr(manager, "_load_model", lambda _: BrokenEncoder())
    monkeypatch.setattr(embedding_module, "embedding_model_manager", manager)

    with pytest.raises(embedding_module.EmbeddingError, match="failed to encode"):
        generate_embedding(PROPERTY_DOCUMENT)
