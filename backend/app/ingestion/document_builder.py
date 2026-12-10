"""Build searchable rental-listing text and Chroma-compatible metadata."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from numbers import Integral, Real
from typing import Any, Mapping

import pandas as pd

from app.ingestion.record_identity import make_stable_property_id

PROPERTY_FIELDS = (
    "type",
    "bedrooms",
    "bathrooms",
    "price",
    "listing_update_date",
    "property_type_full_description",
    "flood_risk",
    "is_new_home",
    "laua",
    "crime_score_weight",
    "address",
)
INTEGER_FIELDS = {"bedrooms", "bathrooms"}
NUMERIC_FIELDS = {"price", "crime_score_weight"}
MISSING_TEXT_VALUES = {
    "",
    "n/a",
    "na",
    "nan",
    "nil",
    "none",
    "null",
    "not available",
}


@dataclass(frozen=True)
class PropertyDocument:
    """One complete property record ready for embedding and vector storage."""

    document: str
    metadata: dict[str, str | int | float | bool]


def _is_missing(value: Any) -> bool:
    if value is None or value.__class__.__name__ in {"NAType", "NaTType"}:
        return True
    if isinstance(value, str):
        return value.strip().casefold() in MISSING_TEXT_VALUES
    if isinstance(value, Decimal):
        return not value.is_finite()
    if isinstance(value, Real) and not isinstance(value, bool):
        return not math.isfinite(float(value))
    return False


def _display_value(value: Any) -> str | None:
    if _is_missing(value):
        return None
    if isinstance(value, datetime):
        timestamp = _utc_timestamp(value)
        formatted = timestamp.strftime("%Y-%m-%d %H:%M:%S")
        if timestamp.microsecond:
            formatted += f".{timestamp.microsecond:06d}".rstrip("0")
        return f"{formatted} UTC"
    if isinstance(value, str):
        normalized = re.sub(r"\s+", " ", value).strip()
        return normalized or None
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def _utc_timestamp(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _metadata_value(value: Any) -> str | int | float | bool | None:
    if _is_missing(value):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, datetime):
        return _utc_timestamp(value).isoformat()
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value).strip() or None
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        number = float(value)
        if not math.isfinite(number):
            return None
        return int(number) if number.is_integer() else number
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        return int(value) if value == value.to_integral_value() else float(value)
    return None


def _number(value: Any, field: str) -> int | float | None:
    if _is_missing(value) or isinstance(value, bool):
        return None
    if isinstance(value, Integral):
        number = Decimal(int(value))
    elif isinstance(value, Real):
        number = Decimal(str(value))
    else:
        text = _display_value(value)
        if text is None:
            return None
        normalized = text.replace(",", "")
        if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", normalized):
            return None
        try:
            number = Decimal(normalized)
        except InvalidOperation:
            return None

    if not number.is_finite():
        return None
    if field in INTEGER_FIELDS:
        if number != number.to_integral_value() or number < 0:
            return None
        return int(number)
    if field == "price" and number < 0:
        return None
    return int(number) if number == number.to_integral_value() else float(number)


def _property_type(value: Any) -> str | None:
    displayed = _display_value(value)
    return displayed.title() if displayed else None


def _line(label: str, value: str | None) -> str:
    return f"{label}: {value or 'Not available'}"


def build_property_document(
    property_record: Mapping[str, Any],
    dataset_id: str | None = None,
    property_id: str | None = None,
) -> PropertyDocument:
    """Build one human-readable document and separate scalar metadata.

    If ``property_id`` is not supplied and the record has no source-issued
    ``property_id``, a deterministic content hash is used as an internal
    citation reference.
    """
    resolved_property_id = property_id
    if resolved_property_id is None:
        source_id = property_record.get("property_id")
        resolved_property_id = (
            _display_value(source_id)
            if not _is_missing(source_id)
            else make_stable_property_id(property_record)
        )
    if not resolved_property_id:
        raise ValueError("A property document requires a stable record reference.")

    bedrooms = _number(property_record.get("bedrooms"), "bedrooms")
    bathrooms = _number(property_record.get("bathrooms"), "bathrooms")
    price = _number(property_record.get("price"), "price")
    crime_score = _number(property_record.get("crime_score_weight"), "crime_score_weight")

    listing_date = property_record.get("listing_update_date")
    if isinstance(listing_date, str) and not _is_missing(listing_date):
        parsed_date = pd.to_datetime(listing_date, utc=True, errors="coerce")
        listing_date = None if pd.isna(parsed_date) else parsed_date.to_pydatetime()

    new_home = property_record.get("is_new_home")
    if isinstance(new_home, str):
        normalized_boolean = new_home.strip().casefold()
        if normalized_boolean in {"true", "1", "yes"}:
            new_home = True
        elif normalized_boolean in {"false", "0", "no"}:
            new_home = False
        else:
            new_home = None
    if not isinstance(new_home, bool):
        new_home = None

    fields = [
        _line("Property Type", _property_type(property_record.get("type"))),
        _line("Bedrooms", _display_value(bedrooms)),
        _line("Bathrooms", _display_value(bathrooms)),
        _line("Rental Price", _display_value(price)),
        _line("Last Listing Update", _display_value(listing_date)),
        _line(
            "Property Description",
            _display_value(property_record.get("property_type_full_description")),
        ),
        _line("Flood Risk", _display_value(property_record.get("flood_risk"))),
        _line("New Home", "Yes" if new_home is True else "No" if new_home is False else None),
        _line("Local Authority Code", _display_value(property_record.get("laua"))),
        _line("Crime Score Weight", _display_value(crime_score)),
        _line("Location", _display_value(property_record.get("address"))),
    ]

    for key, value in property_record.items():
        if key in PROPERTY_FIELDS or key in {
            "property_id",
            "dataset_id",
            "internal_property_id",
            "ingestion_record_status",
            "ingestion_validation_errors",
        }:
            continue
        displayed = _display_value(value)
        if displayed:
            label = re.sub(r"[_\s]+", " ", str(key)).strip().title()
            fields.append(_line(label, displayed))

    source: dict[str, Any] = dict(property_record)
    source["property_id"] = resolved_property_id
    if dataset_id is not None:
        source["dataset_id"] = dataset_id

    normalized_fields: dict[str, Any] = {
        "type": _property_type(source.get("type")),
        "bedrooms": bedrooms,
        "bathrooms": bathrooms,
        "price": price,
        "listing_update_date": listing_date,
        "property_type_full_description": _display_value(
            source.get("property_type_full_description")
        ),
        "flood_risk": _display_value(source.get("flood_risk")),
        "is_new_home": new_home,
        "laua": _display_value(source.get("laua")),
        "crime_score_weight": crime_score,
        "address": _display_value(source.get("address")),
    }
    metadata: dict[str, str | int | float | bool] = {
        "property_id": resolved_property_id,
    }
    if dataset_id is not None:
        metadata["dataset_id"] = dataset_id
    for field, value in normalized_fields.items():
        metadata_value = _metadata_value(value)
        if metadata_value is not None:
            metadata[field] = metadata_value

    for key, value in source.items():
        if key in PROPERTY_FIELDS or key in {
            "property_id",
            "dataset_id",
            "internal_property_id",
            "ingestion_record_status",
            "ingestion_validation_errors",
        }:
            continue
        metadata_value = _metadata_value(value)
        if metadata_value is not None:
            metadata[str(key)] = metadata_value

    return PropertyDocument(document="\n".join(fields), metadata=metadata)
