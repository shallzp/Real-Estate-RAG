from pathlib import Path

import pytest

from app.embeddings.model import generate_embeddings
from app.retrieval import retriever
from app.retrieval.filters import FilterValidationError
from app.retrieval.retriever import (
    NoIndexedPropertiesError,
    RetrievalInputError,
    retrieve_properties,
)
from app.vectorstore.chroma_client import PersistentChromaStore, VectorDocument


@pytest.fixture(scope="module")
def indexed_documents() -> list[VectorDocument]:
    records = [
        (
            "dataset-a",
            "LIST-101",
            "Property Type: Apartment. Bedrooms: 2. Bathrooms: 2. "
            "Rental Price: 2500. Location: Guildford.",
            {
                "type": "Apartment",
                "bedrooms": 2,
                "bathrooms": 2,
                "price": 2500,
                "address": "Guildford",
                "laua": "E07000209",
                "is_new_home": False,
                "crime_score_weight": 1,
            },
        ),
        (
            "dataset-a",
            "LIST-102",
            "Property Type: Terraced. Bedrooms: 2. Bathrooms: 1. "
            "Rental Price: 3000. Location: Bromley. Flood Risk: Low.",
            {
                "type": "Terraced",
                "bedrooms": 2,
                "bathrooms": 1,
                "price": 3000,
                "address": "Bromley",
                "laua": "E09000006",
                "is_new_home": True,
                "flood_risk": "Low",
                "crime_score_weight": 9,
            },
        ),
        (
            "dataset-a",
            "LIST-103",
            "Property Type: Detached. Bedrooms: 4. Bathrooms: 4. "
            "Rental Price: 6500. Location: Surrey Heath.",
            {
                "type": "Detached",
                "bedrooms": 4,
                "bathrooms": 4,
                "price": 6500,
                "address": "Surrey Heath",
                "laua": "E07000214",
                "is_new_home": False,
                "crime_score_weight": 10,
            },
        ),
        (
            "dataset-b",
            "LIST-201",
            "Property Type: Flat. Bedrooms: 1. Bathrooms: 1. "
            "Rental Price: 850. Location: Cheltenham.",
            {
                "type": "Flat",
                "bedrooms": 1,
                "bathrooms": 1,
                "price": 850,
                "address": "Cheltenham",
                "laua": "E07000078",
                "is_new_home": False,
                "flood_risk": "Low",
                "crime_score_weight": 1,
            },
        ),
    ]
    embeddings = generate_embeddings([record[2] for record in records], batch_size=4)
    return [
        VectorDocument(
            id=f"{dataset_id}:{property_id}",
            document=text,
            embedding=embedding,
            metadata={
                "dataset_id": dataset_id,
                "property_id": property_id,
                **metadata,
            },
        )
        for (dataset_id, property_id, text, metadata), embedding in zip(
            records,
            embeddings,
            strict=True,
        )
    ]


@pytest.fixture
def indexed_store(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    indexed_documents: list[VectorDocument],
) -> PersistentChromaStore:
    store = PersistentChromaStore(tmp_path / "retrieval-chroma")
    store.upsert_documents(indexed_documents)
    monkeypatch.setattr(retriever, "has_documents", store.has_documents)
    monkeypatch.setattr(retriever, "query_documents", store.query_documents)
    return store


def test_semantic_query_returns_ranked_source_records(
    indexed_store: PersistentChromaStore,
) -> None:
    results = retrieve_properties(
        "A comfortable place for a family that needs two bedrooms",
        "dataset-a",
        top_k=5,
    )

    assert len(results) == 3
    assert all(result["dataset_id"] == "dataset-a" for result in results)
    assert all(result["property_id"] for result in results)
    assert all(isinstance(result["document"], str) for result in results)
    assert all(isinstance(result["distance"], float) for result in results)
    assert results[0]["metadata"]["property_id"] == results[0]["property_id"]


def test_exact_type_address_and_bedroom_range_filters(
    indexed_store: PersistentChromaStore,
) -> None:
    guildford_apartments = retrieve_properties(
        "apartment",
        "dataset-a",
        filters={"type": "apartment", "address": "guildford"},
    )
    two_bedroom_records = retrieve_properties(
        "family home",
        "dataset-a",
        filters={"min_bedrooms": 2, "max_bedrooms": 2},
    )

    assert [record["property_id"] for record in guildford_apartments] == ["LIST-101"]
    assert {record["property_id"] for record in two_bedroom_records} == {
        "LIST-101",
        "LIST-102",
    }


def test_price_bathroom_and_combined_filters(
    indexed_store: PersistentChromaStore,
) -> None:
    price_results = retrieve_properties(
        "rental listing",
        "dataset-a",
        filters={"min_price": 2500, "max_price": 3000},
    )
    combined_results = retrieve_properties(
        "two bedroom apartment",
        "dataset-a",
        filters={
            "type": "apartment",
            "address": "guildford",
            "min_bedrooms": 2,
            "min_bathrooms": 2,
            "max_price": 2500,
            "laua": "e07000209",
            "max_crime_score_weight": 3,
            "is_new_home": False,
        },
    )

    assert {record["property_id"] for record in price_results} == {
        "LIST-101",
        "LIST-102",
    }
    assert [record["property_id"] for record in combined_results] == ["LIST-101"]


def test_risk_filters_do_not_match_records_with_missing_metadata(
    indexed_store: PersistentChromaStore,
) -> None:
    low_flood_risk = retrieve_properties(
        "property",
        "dataset-a",
        filters={"flood_risk": "low"},
    )
    low_crime_score = retrieve_properties(
        "property",
        "dataset-a",
        filters={"max_crime_score_weight": 3},
    )

    assert [record["property_id"] for record in low_flood_risk] == ["LIST-102"]
    assert [record["property_id"] for record in low_crime_score] == ["LIST-101"]
    assert "flood_risk" not in low_crime_score[0]["metadata"]


def test_dataset_isolation_and_top_k_larger_than_dataset(
    indexed_store: PersistentChromaStore,
) -> None:
    results = retrieve_properties(
        "property with bedrooms",
        "dataset-a",
        top_k=20,
    )

    assert len(results) == 3
    assert all(result["dataset_id"] == "dataset-a" for result in results)
    other_dataset = retrieve_properties(
        "property with bedrooms",
        "dataset-b",
        top_k=20,
    )
    assert [record["property_id"] for record in other_dataset] == ["LIST-201"]


def test_unscoped_retrieval_includes_records_from_all_datasets(
    indexed_store: PersistentChromaStore,
) -> None:
    results = retrieve_properties(
        "property with bedrooms",
        top_k=20,
    )
    filtered_results = retrieve_properties(
        "apartment",
        top_k=20,
        filters={"type": ["Apartment", "Flat"]},
    )

    assert len(results) == 4
    assert {record["dataset_id"] for record in results} == {"dataset-a", "dataset-b"}
    assert {
        (record["dataset_id"], record["property_id"])
        for record in filtered_results
    } == {
        ("dataset-a", "LIST-101"),
        ("dataset-b", "LIST-201"),
    }


def test_no_filter_matches_returns_empty_list(
    indexed_store: PersistentChromaStore,
) -> None:
    assert retrieve_properties(
        "property",
        "dataset-a",
        filters={"address": "Pune"},
    ) == []


def test_missing_dataset_and_invalid_inputs_are_explicit(
    indexed_store: PersistentChromaStore,
) -> None:
    with pytest.raises(NoIndexedPropertiesError):
        retrieve_properties("apartment", "unknown-dataset")
    with pytest.raises(RetrievalInputError):
        retrieve_properties("  ", "dataset-a")
    with pytest.raises(FilterValidationError):
        retrieve_properties("apartment", "dataset-a", filters={"city": "Bangalore"})
    with pytest.raises(FilterValidationError):
        retrieve_properties(
            "apartment",
            "dataset-a",
            filters={"min_price": 4000, "max_price": 1000},
        )
