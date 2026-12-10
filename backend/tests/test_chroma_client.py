from dataclasses import replace
from pathlib import Path

import pytest

from app.embeddings.model import generate_embeddings
from app.vectorstore.chroma_client import (
    CollectionNotFoundError,
    PersistentChromaStore,
    VectorDocument,
)


@pytest.fixture(scope="module")
def property_documents() -> list[VectorDocument]:
    dataset_id = "dataset-test"
    texts = [
        "Property Type: Apartment. Bedrooms: 2. Rental Price: 1000. Location: Guildford.",
        "Property Type: Terraced. Bedrooms: 3. Rental Price: 2500. Location: Bromley.",
    ]
    embeddings = generate_embeddings(texts, batch_size=2)
    return [
        VectorDocument(
            id=f"{dataset_id}:P-{index}",
            document=text,
            embedding=embedding,
            metadata={
                "dataset_id": dataset_id,
                "property_id": f"P-{index}",
                "type": property_type,
                "address": address,
                "price": price,
            },
        )
        for index, (text, embedding, address, property_type, price) in enumerate(
            zip(
                texts,
                embeddings,
                ("Guildford", "Bromley"),
                ("Apartment", "Terraced"),
                (1000, 2500),
                strict=True,
            ),
            start=1,
        )
    ]


def test_collection_crud_upsert_and_dataset_deletion(
    tmp_path: Path,
    property_documents: list[VectorDocument],
) -> None:
    store = PersistentChromaStore(tmp_path / "chroma")

    collection = store.create_collection()
    assert collection.name == store.collection_name
    assert store.add_documents(property_documents, batch_size=1) == 2
    assert store.add_documents(property_documents) == 0
    assert store.get_collection_stats()["document_count"] == 2
    assert store.get_collection_stats("dataset-test")["document_count"] == 2
    assert store.has_documents({"dataset_id": "dataset-test"}) is True
    assert store.has_documents() is True
    assert store.has_documents({"dataset_id": "another-dataset"}) is False
    assert store.count_documents() == 2
    assert len(store.get_documents(None, limit=10)) == 2
    metadata = store.get_document_metadata(
        {"dataset_id": "dataset-test"},
        limit=10,
    )
    assert {item["address"] for item in metadata} == {"Guildford", "Bromley"}
    assert len(store.get_document_metadata(None, limit=10)) == 2

    first = property_documents[0]
    stored = store.get_document(first.id, "dataset-test")
    assert stored is not None
    assert stored["document"] == first.document
    assert stored["metadata"]["property_id"] == "P-1"
    assert stored["metadata"]["dataset_id"] == "dataset-test"
    assert len(stored["embedding"]) == len(first.embedding)

    wrong_dataset = store.get_document(first.id, "another-dataset")
    assert wrong_dataset is None
    assert store.delete_document(first.id, "another-dataset") is False

    updated = replace(first, document="Updated property details.")
    assert store.upsert_documents([updated]) == 1
    assert store.get_collection_stats()["document_count"] == 2
    assert store.get_document(first.id, "dataset-test")["document"] == (
        "Updated property details."
    )

    assert store.delete_document(first.id, "dataset-test") is True
    assert store.delete_dataset("dataset-test") == 1
    assert store.get_collection_stats()["document_count"] == 0


def test_persistent_records_survive_client_recreation(
    tmp_path: Path,
    property_documents: list[VectorDocument],
) -> None:
    directory = tmp_path / "persistent-chroma"
    first_client = PersistentChromaStore(directory)
    first_client.upsert_documents(property_documents)

    restarted_client = PersistentChromaStore(directory)
    stored = restarted_client.get_document(
        property_documents[1].id,
        "dataset-test",
    )

    assert stored is not None
    assert stored["document"] == property_documents[1].document
    assert stored["metadata"]["address"] == "Bromley"


def test_operations_report_a_missing_collection(tmp_path: Path) -> None:
    store = PersistentChromaStore(tmp_path / "empty-chroma")

    with pytest.raises(CollectionNotFoundError):
        store.get_document("dataset-test:P-1", "dataset-test")
