"""Rental-listing metadata filters translated to ChromaDB clauses."""

from __future__ import annotations

import math
from collections.abc import Mapping
from numbers import Real
from typing import Any


class FilterValidationError(ValueError):
    """Raised when a requested metadata filter is invalid."""


_TEXT_FILTERS = {"type", "flood_risk", "laua", "address"}
_BOOLEAN_FILTERS = {"is_new_home"}
_NUMERIC_FILTERS = {
    "min_bedrooms": ("bedrooms", "$gte"),
    "max_bedrooms": ("bedrooms", "$lte"),
    "min_bathrooms": ("bathrooms", "$gte"),
    "max_bathrooms": ("bathrooms", "$lte"),
    "min_price": ("price", "$gte"),
    "max_price": ("price", "$lte"),
    "min_crime_score_weight": ("crime_score_weight", "$gte"),
    "max_crime_score_weight": ("crime_score_weight", "$lte"),
}
_SUPPORTED_FILTERS = _TEXT_FILTERS | _BOOLEAN_FILTERS | set(_NUMERIC_FILTERS)
_NUMERIC_RANGES = (
    ("min_bedrooms", "max_bedrooms"),
    ("min_bathrooms", "max_bathrooms"),
    ("min_price", "max_price"),
    ("min_crime_score_weight", "max_crime_score_weight"),
)
_INTEGER_FILTERS = {
    "min_bedrooms",
    "max_bedrooms",
    "min_bathrooms",
    "max_bathrooms",
}


def _validate_numeric_filter(name: str, value: Any) -> int | float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise FilterValidationError(f"Filter '{name}' must be a number.")
    try:
        numeric_value = float(value)
        is_finite = math.isfinite(numeric_value)
    except (OverflowError, TypeError, ValueError):
        numeric_value = 0.0
        is_finite = False
    if not is_finite:
        raise FilterValidationError(f"Filter '{name}' must be finite.")
    if name in _INTEGER_FILTERS and not numeric_value.is_integer():
        raise FilterValidationError(f"Filter '{name}' must be an integer.")
    if name not in {"min_crime_score_weight", "max_crime_score_weight"} and value < 0:
        raise FilterValidationError(f"Filter '{name}' cannot be negative.")
    if name in _INTEGER_FILTERS:
        return int(value)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def build_metadata_filter(
    dataset_id: str | None = None,
    filters: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Build optional dataset and property metadata clauses."""
    if dataset_id is not None and (
        not isinstance(dataset_id, str) or not dataset_id.strip()
    ):
        raise FilterValidationError("dataset_id must be a non-empty string.")
    if filters is None:
        filters = {}
    if not isinstance(filters, Mapping):
        raise FilterValidationError("filters must be a mapping of supported fields.")

    unknown_filters = set(filters) - _SUPPORTED_FILTERS
    if unknown_filters:
        invalid_names = ", ".join(sorted(str(name) for name in unknown_filters))
        raise FilterValidationError(f"Unsupported filter(s): {invalid_names}.")

    clauses: list[dict[str, Any]] = []
    if dataset_id is not None:
        clauses.append({"dataset_id": {"$eq": dataset_id.strip()}})
    for name in sorted(_TEXT_FILTERS.intersection(filters)):
        value = filters[name]
        if isinstance(value, list) and name in {"type", "address"}:
            normalized_values = []
            for item in value:
                if not isinstance(item, str) or not item.strip():
                    raise FilterValidationError(
                        f"Filter '{name}' must contain non-empty strings."
                    )
                normalized = " ".join(item.split())
                normalized_values.append(
                    normalized.title() if name in {"type", "address"} else normalized
                )
            unique_values = list(dict.fromkeys(normalized_values))
            if not unique_values:
                raise FilterValidationError(
                    f"Filter '{name}' must contain at least one value."
                )
            value_clauses = [
                {name: {"$eq": item}} for item in unique_values
            ]
            clauses.append(
                value_clauses[0]
                if len(value_clauses) == 1
                else {"$or": value_clauses}
            )
            continue
        if not isinstance(value, str) or not value.strip():
            raise FilterValidationError(f"Filter '{name}' must be a non-empty string.")
        normalized = " ".join(value.split())
        if name in {"type", "flood_risk", "address"}:
            normalized = normalized.title()
        elif name == "laua":
            normalized = normalized.upper()
        clauses.append({name: {"$eq": normalized}})

    for name in sorted(_BOOLEAN_FILTERS.intersection(filters)):
        value = filters[name]
        if not isinstance(value, bool):
            raise FilterValidationError(f"Filter '{name}' must be a boolean.")
        clauses.append({name: {"$eq": value}})

    for name in sorted(_NUMERIC_FILTERS.keys() & filters.keys()):
        value = _validate_numeric_filter(name, filters[name])
        field, operator = _NUMERIC_FILTERS[name]
        clauses.append({field: {operator: value}})

    for lower, upper in _NUMERIC_RANGES:
        if lower in filters and upper in filters:
            lower_value = _validate_numeric_filter(lower, filters[lower])
            upper_value = _validate_numeric_filter(upper, filters[upper])
            if lower_value > upper_value:
                raise FilterValidationError(
                    f"Filter '{lower}' cannot be greater than '{upper}'."
                )

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}
