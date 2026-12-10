import json
import math
from pathlib import Path

import pytest

from app.ingestion.document_builder import PropertyDocument, build_property_document


PROPERTY_RECORD = {
    "type": "apartment",
    "bedrooms": 2,
    "bathrooms": 2,
    "price": 2500,
    "listing_update_date": "2025-09-04 12:51:36+00",
    "property_type_full_description": "2 bedroom apartment",
    "flood_risk": None,
    "is_new_home": False,
    "laua": "E07000209",
    "crime_score_weight": 1,
    "address": "Guildford",
}


def test_builds_structured_rental_listing_document() -> None:
    result = build_property_document(
        PROPERTY_RECORD,
        dataset_id="dataset-1",
        property_id="rec-test",
    )

    assert isinstance(result, PropertyDocument)
    assert result.document == "\n".join(
        [
            "Property Type: Apartment",
            "Bedrooms: 2",
            "Bathrooms: 2",
            "Rental Price: 2500",
            "Last Listing Update: 2025-09-04 12:51:36 UTC",
            "Property Description: 2 bedroom apartment",
            "Flood Risk: Not available",
            "New Home: No",
            "Local Authority Code: E07000209",
            "Crime Score Weight: 1",
            "Location: Guildford",
        ]
    )
    assert result.metadata == {
        "property_id": "rec-test",
        "dataset_id": "dataset-1",
        "type": "Apartment",
        "bedrooms": 2,
        "bathrooms": 2,
        "price": 2500,
        "listing_update_date": "2025-09-04T12:51:36+00:00",
        "property_type_full_description": "2 bedroom apartment",
        "is_new_home": False,
        "laua": "E07000209",
        "crime_score_weight": 1,
        "address": "Guildford",
    }


def test_missing_values_are_spelled_out_in_text_and_omitted_from_metadata() -> None:
    result = build_property_document(
        {
            "type": "NULL",
            "bedrooms": None,
            "bathrooms": "NaN",
            "price": 1800,
            "listing_update_date": None,
            "property_type_full_description": "None",
            "flood_risk": "",
            "is_new_home": None,
            "laua": "E07000078",
            "crime_score_weight": None,
            "address": "Cheltenham",
        },
        property_id="rec-missing",
    )

    assert result.document.splitlines() == [
        "Property Type: Not available",
        "Bedrooms: Not available",
        "Bathrooms: Not available",
        "Rental Price: 1800",
        "Last Listing Update: Not available",
        "Property Description: Not available",
        "Flood Risk: Not available",
        "New Home: Not available",
        "Local Authority Code: E07000078",
        "Crime Score Weight: Not available",
        "Location: Cheltenham",
    ]
    assert result.metadata == {
        "property_id": "rec-missing",
        "price": 1800,
        "laua": "E07000078",
        "address": "Cheltenham",
    }


def test_generated_record_reference_is_deterministic_but_content_sensitive() -> None:
    first = build_property_document(PROPERTY_RECORD)
    repeated = build_property_document(dict(PROPERTY_RECORD))
    changed = build_property_document(
        {**PROPERTY_RECORD, "price": 2600},
    )

    assert first.metadata["property_id"] == repeated.metadata["property_id"]
    assert first.metadata["property_id"].startswith("rec_")
    assert first.metadata["property_id"] != changed.metadata["property_id"]
    assert "property_id" not in first.document.casefold()


def test_extra_source_columns_are_preserved() -> None:
    result = build_property_document(
        {**PROPERTY_RECORD, "parking_notes": "  Permit   parking  "},
        property_id="rec-extra",
    )

    assert "Parking Notes: Permit parking" in result.document
    assert result.metadata["parking_notes"] == "Permit parking"


def test_multiple_records_create_individual_documents_and_ids() -> None:
    first = build_property_document(PROPERTY_RECORD, dataset_id="dataset-multi")
    second = build_property_document(
        {**PROPERTY_RECORD, "address": "Bromley"},
        dataset_id="dataset-multi",
    )

    assert first.metadata["dataset_id"] == second.metadata["dataset_id"]
    assert first.metadata["property_id"] != second.metadata["property_id"]
    assert first.document != second.document


def test_metadata_is_json_serializable_and_chroma_compatible() -> None:
    result = build_property_document(PROPERTY_RECORD, dataset_id="dataset-json")

    assert json.dumps(result.metadata, allow_nan=False)
    assert all(
        isinstance(value, (str, int, float, bool))
        and not (isinstance(value, float) and not math.isfinite(value))
        for value in result.metadata.values()
    )


def test_invalid_integer_fields_are_not_emitted_as_metadata() -> None:
    result = build_property_document(
        {
            **PROPERTY_RECORD,
            "bedrooms": 2.5,
            "bathrooms": -1,
        },
        property_id="rec-invalid",
    )

    assert "Bedrooms: Not available" in result.document
    assert "Bathrooms: Not available" in result.document
    assert "bedrooms" not in result.metadata
    assert "bathrooms" not in result.metadata


def test_ingestion_writes_only_valid_rental_listing_documents(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient

    from app.core.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "data_directory", tmp_path)
    monkeypatch.setattr(settings, "chroma_persist_directory", tmp_path / "chroma")
    content = (
        "type,bedrooms,bathrooms,price,address\n"
        "Apartment,2,2,2500,Guildford\n"
        "Terraced,2,1,invalid,Bromley\n"
    ).encode()

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/ingestion/upload",
            files={"file": ("rentals.csv", content, "text/csv")},
        )

    assert response.status_code == 200
    result = response.json()
    assert result["valid_records"] == 1
    assert result["invalid_records"] == 1

    document_path = (
        tmp_path / "processed" / f"{result['dataset_id']}.documents.jsonl"
    )
    saved_documents = [
        json.loads(line)
        for line in document_path.read_text(encoding="utf-8").splitlines()
    ]
    assert len(saved_documents) == 1
    assert saved_documents[0]["metadata"]["address"] == "Guildford"
    assert saved_documents[0]["metadata"]["dataset_id"] == result["dataset_id"]

    embedding_path = (
        tmp_path / "processed" / f"{result['dataset_id']}.embeddings.jsonl"
    )
    saved_embeddings = [
        json.loads(line)
        for line in embedding_path.read_text(encoding="utf-8").splitlines()
    ]
    assert len(saved_embeddings) == 1
    embedding_record = saved_embeddings[0]
    assert embedding_record["id"].startswith(f"{result['dataset_id']}:rec_")
    assert embedding_record["embedding_model"] == (
        "sentence-transformers/all-MiniLM-L6-v2"
    )
    assert embedding_record["embedding_dimension"] == 384
    assert len(embedding_record["embedding"]) == 384
    assert all(math.isfinite(value) for value in embedding_record["embedding"])
