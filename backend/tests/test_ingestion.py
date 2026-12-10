from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from httpx import Response as HttpxResponse

from app.core.config import settings
from app.main import app
from app.services import ingestion
from app.services.ingestion import safe_filename
from app.vectorstore import chroma_client

ACTUAL_SAMPLE = (
    "type,bedrooms,bathrooms,price,listing_update_date,"
    "property_type_full_description,flood_risk,is_new_home,laua,"
    "crime_score_weight,address\n"
    "Apartment,2,2,\"2,500\",2025-09-04 12:51:36+00,"
    "2 bedroom apartment,,FALSE,E07000209,1,Guildford\n"
    "terraced,2,2,3000,2025-09-05 14:44:13.54321+00,"
    "NULL,None,FALSE,E09000006,9,Bromley\n"
    "Flat,1,1,850,2025-08-18 15:01:07+00,"
    "1 bedroom flat,None,FALSE,E07000078,1,Cheltenham\n"
    "Terraced,2,1,725,2025-08-20 12:01:04+00,"
    "2 bedroom terraced house,None,FALSE,E08000033,1,Calderdale\n"
    "Detached,4,4,6500,2025-09-05 09:45:16+00,"
    "4 bedroom detached house,None,FALSE,E07000214,10,Surrey Heath\n"
).encode()


@pytest.fixture
def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    monkeypatch.setattr(settings, "data_directory", tmp_path)
    monkeypatch.setattr(settings, "chroma_persist_directory", tmp_path / "chroma")
    monkeypatch.setattr(settings, "rental_required_columns", "type,price,address")
    monkeypatch.setattr(settings, "property_id_column", "")
    with TestClient(app) as test_client:
        yield test_client


def upload(
    client: TestClient,
    filename: str,
    content: bytes,
    content_type: str = "text/csv",
) -> HttpxResponse:
    return client.post(
        "/api/v1/ingestion/upload",
        files={"file": (filename, content, content_type)},
    )


def test_actual_sample_is_normalized_and_nulls_are_preserved(
    client: TestClient,
    tmp_path: Path,
) -> None:
    response = upload(client, "rental-listings.csv", ACTUAL_SAMPLE)

    assert response.status_code == 200
    result = response.json()
    assert result["total_records"] == 5
    assert result["valid_records"] == 5
    assert result["invalid_records"] == 0
    assert result["ingestion_status"] == "completed"

    dataset_id = result["dataset_id"]
    original_path = tmp_path / "uploads" / dataset_id / "rental-listings.csv"
    report_path = tmp_path / "processed" / f"{dataset_id}.csv"
    assert original_path.read_bytes() == ACTUAL_SAMPLE
    normalized = pd.read_csv(report_path, dtype=str, keep_default_na=False)

    assert list(normalized["type"]) == [
        "Apartment",
        "Terraced",
        "Flat",
        "Terraced",
        "Detached",
    ]
    assert normalized.loc[0, "bedrooms"] == "2"
    assert normalized.loc[0, "bathrooms"] == "2"
    assert normalized.loc[0, "price"] == "2500"
    assert normalized.loc[0, "is_new_home"] == "False"
    assert normalized.loc[0, "laua"] == "E07000209"
    assert normalized.loc[0, "address"] == "Guildford"
    assert normalized.loc[0, "flood_risk"] == ""
    assert normalized.loc[1, "property_type_full_description"] == ""
    parsed_date = pd.to_datetime(normalized.loc[1, "listing_update_date"], utc=True)
    assert parsed_date.isoformat() == "2025-09-05T14:44:13.543210+00:00"
    assert normalized["rag_record_id"].str.startswith("rec_").all()
    assert normalized["ingestion_record_status"].eq("valid").all()


def test_valid_records_store_actual_fields_and_omit_null_metadata(
    client: TestClient,
) -> None:
    response = upload(
        client,
        "rental.csv",
        (
            "type,bedrooms,bathrooms,price,flood_risk,is_new_home,laua,"
            "crime_score_weight,address\n"
            "apartment,2,2,2500,NULL,FALSE,E07000209,1,Guildford\n"
        ).encode(),
    )

    assert response.status_code == 200
    dataset_id = response.json()["dataset_id"]
    document_records = chroma_client.get_documents(
        {"dataset_id": dataset_id},
        limit=10,
    )
    assert len(document_records) == 1
    stored = document_records[0]
    metadata = stored["metadata"]
    assert metadata["dataset_id"] == dataset_id
    assert metadata["type"] == "Apartment"
    assert metadata["bedrooms"] == 2
    assert metadata["bathrooms"] == 2
    assert metadata["price"] == 2500
    assert metadata["is_new_home"] is False
    assert metadata["laua"] == "E07000209"
    assert metadata["address"] == "Guildford"
    assert "flood_risk" not in metadata
    assert "city" not in metadata
    assert "area_sqft" not in metadata
    assert "Rental Price: 2500" in stored["document"]
    assert "Flood Risk: Not available" in stored["document"]
    assert "INR" not in stored["document"]


def test_missing_required_source_column_returns_report(client: TestClient) -> None:
    response = upload(
        client,
        "missing-address.csv",
        b"type,price\nApartment,2500\n",
    )

    assert response.status_code == 422
    result = response.json()
    assert result["total_records"] == 1
    assert result["valid_records"] == 0
    assert result["invalid_records"] == 1
    assert any(
        issue["code"] == "missing_required_column"
        and issue["column"] == "address"
        for issue in result["validation_errors"]
    )


def test_required_columns_are_configurable_and_other_fields_optional(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "rental_required_columns", "address")
    response = upload(
        client,
        "optional-fields.csv",
        b"address,type,price,bedrooms\nGuildford,NULL,,\n",
    )

    assert response.status_code == 200
    assert response.json()["valid_records"] == 1
    assert response.json()["invalid_records"] == 0


@pytest.mark.parametrize(
    ("content", "expected_code"),
    [
        (b"", "empty_file"),
        (b"type,price,address\n", "no_records"),
    ],
)
def test_empty_csv_is_rejected(
    client: TestClient,
    content: bytes,
    expected_code: str,
) -> None:
    response = upload(client, "empty.csv", content)

    assert response.status_code == 422
    assert response.json()["validation_errors"][0]["code"] == expected_code


def test_duplicate_content_rows_are_rejected_and_reported(client: TestClient) -> None:
    response = upload(
        client,
        "duplicates.csv",
        b"type,price,address\nApartment,2500,Guildford\nApartment,2500,Guildford\n",
    )

    assert response.status_code == 200
    result = response.json()
    assert result["valid_records"] == 0
    assert result["invalid_records"] == 2
    assert result["duplicate_records"] == 2
    assert all(
        issue["code"] == "duplicate_record"
        for issue in result["validation_errors"]
    )


def test_duplicate_source_identifiers_are_rejected(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "property_id_column", "listing_ref")
    response = upload(
        client,
        "duplicate-ids.csv",
        b"listing_ref,type,price,address\nL-1,Apartment,2500,Guildford\n"
        b"L-1,Flat,1800,Bromley\n",
    )

    result = response.json()
    assert result["duplicate_records"] == 2
    assert result["invalid_records"] == 2
    assert all(
        issue["code"] == "duplicate_property_id"
        for issue in result["validation_errors"]
    )


def test_source_identifier_is_used_only_when_present_or_configured(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response = upload(
        client,
        "with-id.csv",
        b"property_id,type,price,address\nLIST-001,Apartment,2500,Guildford\n",
    )

    assert response.status_code == 200
    dataset_id = response.json()["dataset_id"]
    stored = chroma_client.get_document(f"{dataset_id}:LIST-001", dataset_id)
    assert stored is not None
    assert stored["metadata"]["property_id"] == "LIST-001"

    monkeypatch.setattr(settings, "property_id_column", "listing_ref")
    configured = upload(
        client,
        "custom-id.csv",
        b"listing_ref,type,price,address\nLIST-002,Flat,1800,Bromley\n",
    )
    configured_dataset = configured.json()["dataset_id"]
    configured_stored = chroma_client.get_document(
        f"{configured_dataset}:LIST-002",
        configured_dataset,
    )
    assert configured_stored is not None
    assert configured_stored["metadata"]["property_id"] == "LIST-002"
    assert "listing_ref" in configured_stored["metadata"]


@pytest.mark.parametrize(
    ("column", "value", "issue_code"),
    [
        ("price", "not-a-price", "invalid_numeric_value"),
        ("bedrooms", "2.5", "invalid_numeric_value"),
        ("crime_score_weight", "unknown", "invalid_numeric_value"),
        ("is_new_home", "maybe", "invalid_boolean_value"),
        ("listing_update_date", "not-a-date", "invalid_datetime_value"),
    ],
)
def test_invalid_values_are_reported_per_record(
    client: TestClient,
    column: str,
    value: str,
    issue_code: str,
) -> None:
    if column == "price":
        content = f"type,price,address\nApartment,{value},Guildford\n".encode()
    else:
        content = (
            f"type,price,address,{column}\n"
            f"Apartment,2500,Guildford,{value}\n"
        ).encode()
    response = upload(
        client,
        "invalid-values.csv",
        content,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["valid_records"] == 0
    assert result["invalid_records"] == 1
    assert any(
        issue["code"] == issue_code and issue["column"] == column
        for issue in result["validation_errors"]
    )


def test_reuploading_identical_file_is_idempotent(client: TestClient) -> None:
    content = b"type,price,address\nApartment,2500,Guildford\n"
    first = upload(client, "same.csv", content)
    second = upload(client, "same.csv", content)

    assert first.json()["dataset_id"] == second.json()["dataset_id"]
    dataset_id = first.json()["dataset_id"]
    assert chroma_client.get_collection_stats(dataset_id)["document_count"] == 1


def test_unsupported_file_extension_is_rejected(client: TestClient) -> None:
    response = upload(
        client,
        "properties.json",
        b'{"type":"Apartment"}',
        "application/json",
    )

    assert response.status_code == 415
    assert response.json()["validation_errors"][0]["code"] == "unsupported_extension"


def test_upload_filename_is_reduced_to_a_safe_basename(
    client: TestClient,
    tmp_path: Path,
) -> None:
    response = upload(
        client,
        r"..\..\outside.csv",
        b"type,price,address\nApartment,2500,Guildford\n",
    )

    assert response.status_code == 200
    result = response.json()
    assert result["filename"] == "outside.csv"
    assert (
        tmp_path
        / "uploads"
        / result["dataset_id"]
        / "outside.csv"
    ).is_file()
    assert not (tmp_path.parent / "outside.csv").exists()
    assert safe_filename(r"..\..\outside.csv") == "outside.csv"


def test_non_csv_content_type_is_rejected(client: TestClient) -> None:
    response = upload(client, "properties.csv", b"%PDF-1.7", "application/pdf")

    assert response.status_code == 415
    assert response.json()["validation_errors"][0]["code"] == "unsupported_content_type"


def test_binary_content_is_rejected_even_with_csv_extension(client: TestClient) -> None:
    response = upload(
        client,
        "properties.csv",
        b"type,price,address\nApartment,\x00,Guildford",
    )

    assert response.status_code == 415
    assert response.json()["validation_errors"][0]["code"] == "invalid_content"


def test_upload_size_limit_is_enforced(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "max_upload_size_mb", 1)
    response = upload(client, "large.csv", b"x" * (1024 * 1024 + 1))

    assert response.status_code == 413
    assert response.json()["validation_errors"][0]["code"] == "file_too_large"
