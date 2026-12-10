"""Property metadata search and source-record retrieval."""

from __future__ import annotations

import logging
import math
from collections import Counter
from typing import Any
from uuid import UUID

from app.retrieval.filters import build_metadata_filter
from app.schemas.properties import (
    PropertyFilterOptionsResponse,
    PropertyListResponse,
    PropertyNumericRange,
    PropertyRecordResponse,
)
from app.services.datasets import get_dataset, get_registered_dataset_ids
from app.vectorstore.chroma_client import (
    CollectionNotFoundError,
    VectorStoreError,
    count_documents,
    get_document_metadata,
    get_documents,
)

logger = logging.getLogger(__name__)


def _registered_dataset_filter(
    dataset_ids: list[str],
    property_filter: dict[str, Any] | None = None,
) -> dict[str, Any]:
    dataset_filter = {"dataset_id": {"$in": dataset_ids}}
    if property_filter is None:
        return dataset_filter
    return {"$and": [dataset_filter, property_filter]}


class PropertyNotFoundError(LookupError):
    """Raised when a property ID has no matching indexed record."""


class AmbiguousPropertyError(LookupError):
    """Raised when an ID exists in multiple datasets and no dataset was given."""


def _property_record(record: dict[str, Any]) -> PropertyRecordResponse:
    metadata = record.get("metadata")
    if not isinstance(metadata, dict):
        raise VectorStoreError("Stored property has no metadata.")
    property_id = metadata.get("property_id")
    dataset_id = metadata.get("dataset_id")
    document = record.get("document")
    if (
        not isinstance(property_id, str)
        or not isinstance(dataset_id, str)
        or not isinstance(document, str)
    ):
        raise VectorStoreError("Stored property has invalid source information.")
    return PropertyRecordResponse(
        document_id=record["document_id"],
        property_id=property_id,
        dataset_id=dataset_id,
        type=metadata.get("type"),
        bedrooms=metadata.get("bedrooms"),
        bathrooms=metadata.get("bathrooms"),
        price=metadata.get("price"),
        listing_update_date=metadata.get("listing_update_date"),
        property_type_full_description=metadata.get(
            "property_type_full_description"
        ),
        flood_risk=metadata.get("flood_risk"),
        is_new_home=metadata.get("is_new_home"),
        laua=metadata.get("laua"),
        crime_score_weight=metadata.get("crime_score_weight"),
        address=metadata.get("address"),
        content=document,
        metadata=metadata,
    )


def list_properties(
    *,
    page: int = 1,
    page_size: int = 20,
    type: str | list[str] | None = None,
    min_bedrooms: int | None = None,
    max_bedrooms: int | None = None,
    min_bathrooms: int | None = None,
    max_bathrooms: int | None = None,
    min_price: int | float | None = None,
    max_price: int | float | None = None,
    flood_risk: str | None = None,
    is_new_home: bool | None = None,
    laua: str | None = None,
    min_crime_score_weight: int | float | None = None,
    max_crime_score_weight: int | float | None = None,
    address: str | list[str] | None = None,
) -> PropertyListResponse:
    """Return one page from registered indexed datasets using exact filters."""
    filters = {
        key: value
        for key, value in {
            "type": type,
            "min_bedrooms": min_bedrooms,
            "max_bedrooms": max_bedrooms,
            "min_bathrooms": min_bathrooms,
            "max_bathrooms": max_bathrooms,
            "min_price": min_price,
            "max_price": max_price,
            "flood_risk": flood_risk,
            "is_new_home": is_new_home,
            "laua": laua,
            "min_crime_score_weight": min_crime_score_weight,
            "max_crime_score_weight": max_crime_score_weight,
            "address": address,
        }.items()
        if value is not None
    }
    property_filter = build_metadata_filter(filters=filters)
    dataset_ids = get_registered_dataset_ids()
    if not dataset_ids:
        return PropertyListResponse(
            properties=[],
            total=0,
            page=page,
            page_size=page_size,
        )
    where = _registered_dataset_filter(dataset_ids, property_filter)
    try:
        total = count_documents(where)
        if total == 0:
            records: list[dict[str, Any]] = []
        else:
            records = get_documents(
                where,
                limit=page_size,
                offset=(page - 1) * page_size,
            )
    except CollectionNotFoundError:
        total = 0
        records = []
    except VectorStoreError:
        logger.exception("Property listing failed across indexed datasets.")
        raise
    return PropertyListResponse(
        properties=[_property_record(record) for record in records],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_property_filter_options() -> PropertyFilterOptionsResponse:
    """Return filters and slider bounds across registered indexed datasets."""
    empty_options = PropertyFilterOptionsResponse(
        types=[],
        areas=[],
        price=PropertyNumericRange(),
        crime_score=PropertyNumericRange(),
    )
    property_type_counts: Counter[str] = Counter()
    areas: set[str] = set()
    prices: list[int | float] = []
    crime_scores: list[int | float] = []
    page_size = 1000
    dataset_ids = get_registered_dataset_ids()
    if not dataset_ids:
        return empty_options
    where = _registered_dataset_filter(dataset_ids)

    try:
        record_count = count_documents(where)
        if record_count == 0:
            return empty_options

        for offset in range(0, record_count, page_size):
            records = get_document_metadata(
                where,
                limit=min(page_size, record_count - offset),
                offset=offset,
            )
            for metadata in records:
                property_type = metadata.get("type")
                if isinstance(property_type, str) and property_type.strip():
                    property_type_counts[property_type.strip()] += 1
                address = metadata.get("address")
                if isinstance(address, str) and address.strip():
                    areas.add(address.strip())
                price = metadata.get("price")
                if (
                    isinstance(price, (int, float))
                    and not isinstance(price, bool)
                    and math.isfinite(price)
                ):
                    prices.append(price)
                crime_score = metadata.get("crime_score_weight")
                if (
                    isinstance(crime_score, (int, float))
                    and not isinstance(crime_score, bool)
                    and math.isfinite(crime_score)
                ):
                    crime_scores.append(crime_score)
    except CollectionNotFoundError:
        return empty_options
    except VectorStoreError:
        logger.exception("Property filter option lookup failed across datasets.")
        raise

    return PropertyFilterOptionsResponse(
        types=sorted(
            property_type_counts,
            key=lambda property_type: (
                -property_type_counts[property_type],
                property_type.casefold(),
            ),
        ),
        areas=sorted(areas, key=str.casefold),
        price=PropertyNumericRange(
            minimum=min(prices) if prices else None,
            maximum=max(prices) if prices else None,
        ),
        crime_score=PropertyNumericRange(
            minimum=min(crime_scores) if crime_scores else None,
            maximum=max(crime_scores) if crime_scores else None,
        ),
    )


def get_property(
    property_id: str,
    dataset_id: UUID | None = None,
) -> PropertyRecordResponse:
    """Find a property, rejecting IDs that are ambiguous across datasets."""
    if dataset_id is not None:
        get_dataset(dataset_id)
    clauses: list[dict[str, Any]] = [{"property_id": {"$eq": property_id}}]
    if dataset_id is not None:
        clauses.append({"dataset_id": {"$eq": str(dataset_id)}})
    where = clauses[0] if len(clauses) == 1 else {"$and": clauses}

    try:
        count = count_documents(where)
        if count == 0:
            raise PropertyNotFoundError(
                f"Property '{property_id}' was not found."
            )
        if dataset_id is None and count > 1:
            raise AmbiguousPropertyError(
                f"Property ID '{property_id}' exists in multiple datasets; "
                "specify dataset_id."
            )
        records = get_documents(where, limit=1, offset=0)
    except CollectionNotFoundError as error:
        raise PropertyNotFoundError(
            f"Property '{property_id}' was not found."
        ) from error
    except VectorStoreError:
        logger.exception("Property lookup failed for ID %s.", property_id)
        raise

    if not records:
        raise PropertyNotFoundError(f"Property '{property_id}' was not found.")
    return _property_record(records[0])
