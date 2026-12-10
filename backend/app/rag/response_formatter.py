"""Trusted source formatting and citation validation for RAG responses."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from numbers import Real
from typing import Any

INSUFFICIENT_INFORMATION_ANSWER = (
    "I couldn't find matching properties in the supplied dataset to answer this "
    "question. Please try a different query or dataset."
)
INSUFFICIENT_CONTEXT_ANSWER = (
    "I found matching records, but couldn't verify a fully cited answer from "
    "their context."
)
INVALID_CITATIONS_ANSWER = (
    "I couldn't verify the citations in the generated answer. Please try again."
)

_NUMERIC_CITATION_PATTERN = re.compile(r"\[(\d+)\]")
_BRACKETED_TEXT_PATTERN = re.compile(r"\[([^\]]+)\]")
_PROPERTY_ID_LIKE_PATTERN = re.compile(
    r"\b[A-Za-z]{1,8}[-_]?\d+[A-Za-z0-9_-]*\b"
)


def _source_context_without_ids(
    retrieved_documents: Sequence[Mapping[str, Any]],
) -> str:
    parts: list[str] = []
    for document in retrieved_documents:
        content = document.get("document")
        metadata = document.get("metadata")
        property_id = metadata.get("property_id") if isinstance(metadata, Mapping) else None
        if isinstance(content, str) and isinstance(property_id, str):
            prefix = f"Property ID: {property_id}."
            if content.strip().startswith(prefix):
                content = content.strip()[len(prefix) :]
        if isinstance(content, str):
            parts.append(content)
        if isinstance(metadata, Mapping):
            parts.extend(
                str(value)
                for key, value in metadata.items()
                if key not in {"property_id", "dataset_id"}
            )
    return " ".join(parts).casefold()


def _trusted_source(
    retrieved_document: Mapping[str, Any],
) -> tuple[dict[str, Any], bool]:
    raw_metadata = retrieved_document.get("metadata")
    metadata = dict(raw_metadata) if isinstance(raw_metadata, Mapping) else None
    property_id = metadata.get("property_id") if metadata is not None else None
    dataset_id = metadata.get("dataset_id") if metadata is not None else None
    content = retrieved_document.get("document")
    raw_distance = retrieved_document.get("distance")
    distance: float | None = None
    if (
        isinstance(raw_distance, Real)
        and not isinstance(raw_distance, bool)
        and math.isfinite(float(raw_distance))
    ):
        distance = float(raw_distance)

    record_id = retrieved_document.get("document_id")
    if not isinstance(record_id, str) or not record_id.strip():
        if isinstance(dataset_id, str) and isinstance(property_id, str):
            record_id = f"{dataset_id}:{property_id}"
        else:
            record_id = None
    expected_record_id = (
        f"{dataset_id}:{property_id}"
        if isinstance(dataset_id, str) and isinstance(property_id, str)
        else None
    )

    source = {
        "property_id": property_id if isinstance(property_id, str) else None,
        "dataset_id": dataset_id if isinstance(dataset_id, str) else None,
        "type": metadata.get("type") if metadata is not None else None,
        "bedrooms": metadata.get("bedrooms") if metadata is not None else None,
        "bathrooms": metadata.get("bathrooms") if metadata is not None else None,
        "price": metadata.get("price") if metadata is not None else None,
        "listing_update_date": (
            metadata.get("listing_update_date") if metadata is not None else None
        ),
        "property_type_full_description": (
            metadata.get("property_type_full_description")
            if metadata is not None
            else None
        ),
        "flood_risk": metadata.get("flood_risk") if metadata is not None else None,
        "is_new_home": metadata.get("is_new_home") if metadata is not None else None,
        "laua": metadata.get("laua") if metadata is not None else None,
        "crime_score_weight": (
            metadata.get("crime_score_weight") if metadata is not None else None
        ),
        "address": metadata.get("address") if metadata is not None else None,
        "content": content if isinstance(content, str) else None,
        "distance": distance,
        "record_id": record_id,
        "metadata": metadata,
    }
    valid_source = (
        isinstance(source["property_id"], str)
        and bool(source["property_id"].strip())
        and isinstance(source["dataset_id"], str)
        and bool(source["dataset_id"].strip())
        and isinstance(source["content"], str)
        and bool(source["content"].strip())
        and isinstance(record_id, str)
        and record_id == expected_record_id
    )
    return source, valid_source


def _format_failure(
    sources: list[dict[str, Any]],
    retrieved_count: int,
    status: str,
) -> dict[str, Any]:
    fallback = {
        "insufficient_context": INSUFFICIENT_CONTEXT_ANSWER,
        "invalid_citations": INVALID_CITATIONS_ANSWER,
    }[status]
    return {
        "answer": fallback,
        "sources": sources,
        "retrieved_count": retrieved_count,
        "status": status,
    }


def format_rag_response(
    answer: str,
    retrieved_documents: Sequence[Mapping[str, Any]],
    citation_indices: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Validate generated source positions and format a trusted API response.

    Citation indices are one-based positions in ``retrieved_documents``. The
    formatter is the only layer that renders them as property IDs.
    """
    if isinstance(retrieved_documents, (str, bytes)):
        raise TypeError("Retrieved documents must be a sequence of records.")
    if not isinstance(answer, str):
        raise TypeError("Answer must be a string.")

    records = list(retrieved_documents)
    formatted_sources: list[dict[str, Any]] = []
    valid_source_flags: list[bool] = []
    for record in records:
        if not isinstance(record, Mapping):
            formatted_sources.append(
                {
                    "property_id": None,
                    "dataset_id": None,
                    "type": None,
                    "bedrooms": None,
                    "bathrooms": None,
                    "price": None,
                    "listing_update_date": None,
                    "property_type_full_description": None,
                    "flood_risk": None,
                    "is_new_home": None,
                    "laua": None,
                    "crime_score_weight": None,
                    "address": None,
                    "content": None,
                    "distance": None,
                    "record_id": None,
                    "metadata": None,
                }
            )
            valid_source_flags.append(False)
            continue
        source, valid = _trusted_source(record)
        formatted_sources.append(source)
        valid_source_flags.append(valid)

    retrieved_count = len(records)
    if not records:
        return {
            "answer": INSUFFICIENT_INFORMATION_ANSWER,
            "sources": [],
            "retrieved_count": 0,
            "status": "insufficient_information",
        }

    if not answer.strip():
        return _format_failure(
            formatted_sources,
            retrieved_count,
            "insufficient_context",
        )

    bracketed_values = _BRACKETED_TEXT_PATTERN.findall(answer)
    numeric_markers = [
        int(value)
        for value in _NUMERIC_CITATION_PATTERN.findall(answer)
    ]
    answer_without_citations = _BRACKETED_TEXT_PATTERN.sub("", answer)
    source_context = _source_context_without_ids(
        [record for record in records if isinstance(record, Mapping)]
    )
    if any(
        match.group(0).casefold() not in source_context
        for match in _PROPERTY_ID_LIKE_PATTERN.finditer(answer_without_citations)
    ):
        return _format_failure(
            formatted_sources,
            retrieved_count,
            "invalid_citations",
        )

    if any(not value.isdigit() for value in bracketed_values):
        if citation_indices is not None:
            return _format_failure(
                formatted_sources,
                retrieved_count,
                "invalid_citations",
            )
        valid_property_ids = {
            source["property_id"]
            for source, valid in zip(
                formatted_sources,
                valid_source_flags,
                strict=True,
            )
            if valid
        }
        if not bracketed_values:
            return _format_failure(
                formatted_sources,
                retrieved_count,
                "insufficient_context",
            )
        if any(value not in valid_property_ids for value in bracketed_values):
            status = (
                "insufficient_context"
                if not valid_property_ids and not all(valid_source_flags)
                else "invalid_citations"
            )
            return _format_failure(formatted_sources, retrieved_count, status)
        sentences = [
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", answer.strip())
            if sentence.strip()
        ]
        if any(not _BRACKETED_TEXT_PATTERN.search(sentence) for sentence in sentences):
            return _format_failure(
                formatted_sources,
                retrieved_count,
                "insufficient_context",
            )
        return {
            "answer": answer.strip(),
            "sources": formatted_sources,
            "retrieved_count": retrieved_count,
            "status": "success",
        }

    if citation_indices is not None and (
        isinstance(citation_indices, (str, bytes))
        or not isinstance(citation_indices, Sequence)
    ):
        return _format_failure(
            formatted_sources,
            retrieved_count,
            "invalid_citations",
        )
    indices = [] if citation_indices is None else list(citation_indices)
    if any(
        isinstance(index, bool) or not isinstance(index, int)
        for index in indices
    ):
        return _format_failure(
            formatted_sources,
            retrieved_count,
            "invalid_citations",
        )
    if len(indices) != len(set(indices)):
        return _format_failure(
            formatted_sources,
            retrieved_count,
            "invalid_citations",
        )
    if set(numeric_markers) != set(indices):
        return _format_failure(
            formatted_sources,
            retrieved_count,
            "insufficient_context" if not indices and not numeric_markers else "invalid_citations",
        )
    if any(index < 1 or index > retrieved_count for index in indices):
        return _format_failure(
            formatted_sources,
            retrieved_count,
            "invalid_citations",
        )
    if any(not valid_source_flags[index - 1] for index in indices):
        return _format_failure(
            formatted_sources,
            retrieved_count,
            "insufficient_context",
        )

    if not indices:
        return _format_failure(
            formatted_sources,
            retrieved_count,
            "insufficient_context",
        )

    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", answer.strip())
        if sentence.strip()
    ]
    if any(not _NUMERIC_CITATION_PATTERN.search(sentence) for sentence in sentences):
        return _format_failure(
            formatted_sources,
            retrieved_count,
            "insufficient_context",
        )

    property_ids = {
        index: formatted_sources[index - 1]["property_id"]
        for index in indices
    }
    formatted_answer = _NUMERIC_CITATION_PATTERN.sub(
        lambda match: f"[{property_ids[int(match.group(1))]}]",
        answer.strip(),
    )
    return {
        "answer": formatted_answer,
        "sources": formatted_sources,
        "retrieved_count": retrieved_count,
        "status": "success",
    }
