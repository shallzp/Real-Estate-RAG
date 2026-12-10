from typing import Any

from app.rag.response_formatter import (
    INSUFFICIENT_CONTEXT_ANSWER,
    INSUFFICIENT_INFORMATION_ANSWER,
    INVALID_CITATIONS_ANSWER,
    format_rag_response,
)


def source(
    property_id: str,
    *,
    dataset_id: str = "dataset-001",
    address: str = "Guildford",
) -> dict[str, Any]:
    metadata = {
        "property_id": property_id,
        "dataset_id": dataset_id,
        "type": "Apartment",
        "bedrooms": 2,
        "bathrooms": 2,
        "price": 2500,
        "listing_update_date": "2025-09-04T12:51:36+00:00",
        "property_type_full_description": "2 bedroom apartment",
        "is_new_home": False,
        "laua": "E07000209",
        "crime_score_weight": 1,
        "address": address,
    }
    return {
        "document_id": f"{dataset_id}:{property_id}",
        "property_id": property_id,
        "dataset_id": dataset_id,
        "document": (
            f"Property Type: Apartment. Bedrooms: 2. "
            f"Rental Price: 2500. Location: {address}."
        ),
        "metadata": metadata,
        "distance": 0.21,
    }


def test_valid_citation_preserves_actual_metadata_and_record_reference() -> None:
    record = source("LIST-101")

    response = format_rag_response(
        "This two-bedroom apartment is listed in Guildford [1].",
        [record],
        [1],
    )

    assert response["status"] == "success"
    assert response["answer"].endswith("[LIST-101].")
    assert response["retrieved_count"] == 1
    assert response["sources"][0] == {
        "property_id": "LIST-101",
        "dataset_id": "dataset-001",
        "type": "Apartment",
        "bedrooms": 2,
        "bathrooms": 2,
        "price": 2500,
        "listing_update_date": "2025-09-04T12:51:36+00:00",
        "property_type_full_description": "2 bedroom apartment",
        "flood_risk": None,
        "is_new_home": False,
        "laua": "E07000209",
        "crime_score_weight": 1,
        "address": "Guildford",
        "content": record["document"],
        "distance": 0.21,
        "record_id": "dataset-001:LIST-101",
        "metadata": record["metadata"],
    }


def test_actual_property_id_citation_is_validated_against_sources() -> None:
    response = format_rag_response(
        "This apartment is listed in Guildford [LIST-101].",
        [source("LIST-101")],
    )

    assert response["status"] == "success"
    assert response["answer"].endswith("[LIST-101].")


def test_missing_citations_use_insufficient_context_response() -> None:
    response = format_rag_response(
        "This apartment has a rental price of 2500.",
        [source("LIST-101")],
        [],
    )

    assert response["status"] == "insufficient_context"
    assert response["answer"] == INSUFFICIENT_CONTEXT_ANSWER


def test_fabricated_property_id_is_not_returned_as_a_citation() -> None:
    response = format_rag_response(
        "This apartment is available [LIST-999].",
        [source("LIST-101")],
    )

    assert response["status"] == "invalid_citations"
    assert response["answer"] == INVALID_CITATIONS_ANSWER
    assert response["sources"][0]["property_id"] == "LIST-101"


def test_multiple_source_indices_map_to_retrieved_property_ids() -> None:
    response = format_rag_response(
        "The first apartment is in Guildford [1]. "
        "The second apartment is in Bromley [2].",
        [source("LIST-101"), source("LIST-202", address="Bromley")],
        [1, 2],
    )

    assert response["status"] == "success"
    assert "[LIST-101]" in response["answer"]
    assert "[LIST-202]" in response["answer"]
    assert response["retrieved_count"] == 2
    assert [item["property_id"] for item in response["sources"]] == [
        "LIST-101",
        "LIST-202",
    ]


def test_empty_retrieval_returns_insufficient_information() -> None:
    response = format_rag_response("ignored answer", [])

    assert response == {
        "answer": INSUFFICIENT_INFORMATION_ANSWER,
        "sources": [],
        "retrieved_count": 0,
        "status": "insufficient_information",
    }


def test_missing_metadata_cannot_be_used_as_a_citation() -> None:
    incomplete = {
        "document_id": "dataset-001:LIST-101",
        "document": "Property details.",
        "metadata": None,
        "distance": 0.2,
    }

    response = format_rag_response(
        "The property has these details [1].",
        [incomplete],
        [1],
    )

    assert response["status"] == "insufficient_context"
    assert response["sources"][0]["metadata"] is None


def test_uncited_sentence_is_rejected_as_unsupported() -> None:
    response = format_rag_response(
        "The apartment is in Guildford [1]. It has a swimming pool.",
        [source("LIST-101")],
        [1],
    )

    assert response["status"] == "insufficient_context"
    assert response["answer"] == INSUFFICIENT_CONTEXT_ANSWER
