from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints import chat as chat_endpoint
from app.api.v1.endpoints import properties as properties_endpoint
from app.core.config import settings
from app.llm.client import LLMRateLimitError
from app.main import app
from app.vectorstore.chroma_client import (
    VectorDocument,
    VectorStoreError,
    add_documents,
    get_document,
)


@pytest.fixture
def api_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    monkeypatch.setattr(settings, "data_directory", tmp_path / "data")
    monkeypatch.setattr(settings, "chroma_persist_directory", tmp_path / "chroma")
    monkeypatch.setattr(settings, "rental_required_columns", "type,price,address")
    monkeypatch.setattr(settings, "property_id_column", "")
    with TestClient(app) as client:
        yield client


def upload_csv(client: TestClient, rows: bytes) -> dict[str, Any]:
    response = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("rentals.csv", rows, "text/csv")},
    )
    assert response.status_code == 200
    return response.json()


def test_health_endpoint_returns_json_status(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    paths = api_client.get("/openapi.json").json()["paths"]
    assert {
        "/api/v1/health",
        "/api/v1/ingestion/upload",
        "/api/v1/datasets",
        "/api/v1/datasets/{dataset_id}",
        "/api/v1/chat/query",
        "/api/v1/properties",
        "/api/v1/properties/filter-options",
        "/api/v1/properties/{property_id}",
    }.issubset(paths)


def test_dataset_property_endpoints_and_pagination(
    api_client: TestClient,
    tmp_path: Path,
) -> None:
    ingestion = upload_csv(
        api_client,
        b"type,bedrooms,bathrooms,price,is_new_home,laua,crime_score_weight,address\n"
        b"Apartment,2,2,2500,FALSE,E07000209,1,Guildford\n"
        b"Terraced,3,2,3000,TRUE,E09000006,9,Bromley\n",
    )
    dataset_id = ingestion["dataset_id"]

    datasets = api_client.get(
        "/api/v1/datasets",
        params={"page": 1, "page_size": 1},
    )
    assert datasets.status_code == 200
    assert datasets.json()["total"] == 1
    assert datasets.json()["datasets"][0]["dataset_id"] == dataset_id

    details = api_client.get(f"/api/v1/datasets/{dataset_id}")
    assert details.status_code == 200
    assert details.json()["valid_records"] == 2
    assert details.json()["vector_records"] == 2

    properties = api_client.get(
        "/api/v1/properties",
        params={
            "type": "apartment",
            "laua": "e07000209",
            "min_bedrooms": 2,
            "max_price": 2600,
            "page": 1,
            "page_size": 1,
        },
    )
    assert properties.status_code == 200
    assert properties.json()["total"] == 1
    property_record = properties.json()["properties"][0]
    assert property_record["metadata"]["type"] == "Apartment"
    assert property_record["metadata"]["laua"] == "E07000209"
    assert property_record["metadata"]["address"] == "Guildford"
    assert property_record["property_id"].startswith("rec_")

    second_page = api_client.get(
        "/api/v1/properties",
        params={"page": 2, "page_size": 1},
    )
    assert second_page.status_code == 200
    assert second_page.json()["total"] == 2
    assert len(second_page.json()["properties"]) == 1

    property_detail = api_client.get(
        f"/api/v1/properties/{property_record['property_id']}",
        params={"dataset_id": dataset_id},
    )
    assert property_detail.status_code == 200
    assert property_detail.json()["content"].startswith("Property Type: Apartment")
    assert property_detail.json()["document_id"] == (
        f"{dataset_id}:{property_record['property_id']}"
    )

    missing_property = api_client.get(
        "/api/v1/properties/not-present",
        params={"dataset_id": dataset_id},
    )
    assert missing_property.status_code == 404
    assert missing_property.json()["detail"]["code"] == "not_found"

    deleted = api_client.delete(f"/api/v1/datasets/{dataset_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert deleted.json()["vector_records_deleted"] == 2
    assert not (
        tmp_path
        / "data"
        / "uploads"
        / dataset_id
        / "rentals.csv"
    ).exists()
    assert not (
        tmp_path
        / "data"
        / "processed"
        / f"{dataset_id}.dataset.json"
    ).exists()

    missing_dataset = api_client.get(f"/api/v1/datasets/{dataset_id}")
    assert missing_dataset.status_code == 404


def test_property_filter_options_and_multi_value_filters(
    api_client: TestClient,
) -> None:
    first_dataset = upload_csv(
        api_client,
        b"type,bedrooms,bathrooms,price,crime_score_weight,address\n"
        b"Apartment,2,1,1000,1,Guildford\n"
        b"Terraced,3,2,2500,5,Bromley\n"
        b"Detached,4,3,3000,9,Leeds\n",
    )
    second_dataset = upload_csv(
        api_client,
        b"type,bedrooms,bathrooms,price,crime_score_weight,address\n"
        b"Flat,1,1,500,0,Glasgow\n",
    )

    options = api_client.get(
        "/api/v1/properties/filter-options",
    )
    assert options.status_code == 200
    assert options.json() == {
        "types": ["Apartment", "Detached", "Flat", "Terraced"],
        "areas": ["Bromley", "Glasgow", "Guildford", "Leeds"],
        "price": {"minimum": 500.0, "maximum": 3000.0},
        "crime_score": {"minimum": 0.0, "maximum": 9.0},
    }

    all_properties = api_client.get(
        "/api/v1/properties",
        params={"page_size": 100},
    )
    assert all_properties.status_code == 200
    assert all_properties.json()["total"] == 4
    assert {
        record["dataset_id"]
        for record in all_properties.json()["properties"]
    } == {first_dataset["dataset_id"], second_dataset["dataset_id"]}

    properties = api_client.get(
        "/api/v1/properties",
        params=[
            ("type", "Apartment"),
            ("type", "Terraced"),
            ("address", "Guildford"),
            ("address", "Bromley"),
            ("min_bedrooms", "2"),
            ("min_bathrooms", "1"),
        ],
    )
    assert properties.status_code == 200
    assert properties.json()["total"] == 2
    assert {
        property_record["address"]
        for property_record in properties.json()["properties"]
    } == {"Guildford", "Bromley"}


def test_property_search_ignores_unregistered_vector_records(
    api_client: TestClient,
) -> None:
    ingestion = upload_csv(
        api_client,
        b"type,price,address\nApartment,2500,Guildford\n",
    )
    dataset_id = ingestion["dataset_id"]
    property_record = api_client.get("/api/v1/properties").json()["properties"][0]
    stored_record = get_document(property_record["document_id"], dataset_id)
    assert stored_record is not None

    orphan_dataset_id = str(uuid4())
    add_documents(
        [
            VectorDocument(
                id=f"{orphan_dataset_id}:P301",
                document="Property price: 8500000",
                embedding=stored_record["embedding"],
                metadata={
                    "dataset_id": orphan_dataset_id,
                    "property_id": "P301",
                    "price": 8500000,
                    "location": "Unknown",
                },
            )
        ]
    )

    properties = api_client.get("/api/v1/properties")
    options = api_client.get("/api/v1/properties/filter-options")

    assert properties.status_code == 200
    assert properties.json()["total"] == 1
    assert properties.json()["properties"][0]["property_id"] == (
        property_record["property_id"]
    )
    assert options.status_code == 200
    assert options.json()["price"] == {"minimum": 2500.0, "maximum": 2500.0}
    assert options.json()["types"] == ["Apartment"]


def test_property_id_ambiguity_requires_dataset_id(api_client: TestClient) -> None:
    first = upload_csv(
        api_client,
        b"property_id,type,price,address\nP101,Apartment,2500,Guildford\n",
    )
    second = upload_csv(
        api_client,
        b"property_id,type,price,address\nP101,Flat,1800,Bromley\n",
    )

    ambiguous = api_client.get("/api/v1/properties/P101")
    assert ambiguous.status_code == 409
    assert ambiguous.json()["detail"]["code"] == "ambiguous_property"

    scoped = api_client.get(
        "/api/v1/properties/P101",
        params={"dataset_id": second["dataset_id"]},
    )
    assert scoped.status_code == 200
    assert scoped.json()["dataset_id"] == second["dataset_id"]

    assert api_client.delete(f"/api/v1/datasets/{first['dataset_id']}").status_code == 200
    assert api_client.delete(f"/api/v1/datasets/{second['dataset_id']}").status_code == 200


def test_chat_endpoint_returns_formatted_rag_response(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = {
        "answer": "Apartment details [P101].",
        "sources": [],
        "retrieved_count": 0,
        "status": "insufficient_information",
    }
    calls: dict[str, Any] = {}

    def fake_query_chat(**kwargs: Any) -> dict[str, Any]:
        calls.update(kwargs)
        return expected

    monkeypatch.setattr(chat_endpoint, "query_chat", fake_query_chat)
    response = api_client.post(
        "/api/v1/chat/query",
        json={
            "question": "Tell me about this apartment",
            "top_k": 3,
            "filters": {"type": "Apartment"},
        },
    )

    assert response.status_code == 200
    assert response.json() == expected
    assert "dataset_id" not in calls
    assert calls["top_k"] == 3


def test_chat_endpoint_maps_llm_rate_limit_to_429(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def rate_limited(**kwargs: Any) -> dict[str, Any]:
        raise LLMRateLimitError("rate limited")

    monkeypatch.setattr(chat_endpoint, "query_chat", rate_limited)
    response = api_client.post(
        "/api/v1/chat/query",
        json={
            "question": "Find a rental listing",
        },
    )

    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "llm_rate_limited"


def test_invalid_chat_request_returns_consistent_validation_error(
    api_client: TestClient,
) -> None:
    response = api_client.post(
        "/api/v1/chat/query",
        json={
            "question": "  ",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "validation_error"


def test_chat_query_without_indexed_records_returns_404(
    api_client: TestClient,
) -> None:
    response = api_client.post(
        "/api/v1/chat/query",
        json={
            "question": "Find a rental listing",
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "not_found"


def test_property_search_without_datasets_returns_empty_results(
    api_client: TestClient,
) -> None:
    response = api_client.get("/api/v1/properties")
    options = api_client.get("/api/v1/properties/filter-options")

    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["properties"] == []
    assert options.status_code == 200
    assert options.json()["types"] == []
    assert options.json()["areas"] == []


def test_storage_errors_do_not_expose_internal_paths(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upload_csv(
        api_client,
        b"type,price,address\nApartment,2500,Guildford\n",
    )

    def fail_listing(**kwargs: Any) -> Any:
        del kwargs
        raise VectorStoreError(
            "Unable to open C:\\private\\chroma\\database.sqlite"
        )

    monkeypatch.setattr(properties_endpoint, "list_properties", fail_listing)
    response = api_client.get("/api/v1/properties")

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "backend_unavailable"
    assert "private" not in response.text
    assert "database.sqlite" not in response.text
    assert "Traceback" not in response.text
