"""Stable internal references for source records that have no identifier."""

from __future__ import annotations

import hashlib
import json
import math
import unicodedata
from collections.abc import Mapping
from datetime import date, datetime, timezone
from decimal import Decimal
from numbers import Integral, Real
from typing import Any


def _canonical_value(value: Any) -> Any:
    if value is None or value.__class__.__name__ in {"NAType", "NaTType"}:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, datetime):
        timestamp = value
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        else:
            timestamp = timestamp.astimezone(timezone.utc)
        return timestamp.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        return format(value.normalize(), "f")
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        number = float(value)
        if not math.isfinite(number):
            return None
        return int(number) if number.is_integer() else number
    if isinstance(value, str):
        normalized = unicodedata.normalize("NFKC", value)
        return " ".join(normalized.split())
    if hasattr(value, "item"):
        return _canonical_value(value.item())
    return str(value)


def make_stable_property_id(record: Mapping[str, Any]) -> str:
    """Hash normalized record content; this is not a source-issued identifier."""
    canonical_record = {
        str(key): _canonical_value(value)
        for key, value in sorted(record.items(), key=lambda item: str(item[0]))
        if not str(key).startswith("ingestion_")
        and key != "internal_property_id"
    }
    encoded = json.dumps(
        canonical_record,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    return f"rec_{digest}"
