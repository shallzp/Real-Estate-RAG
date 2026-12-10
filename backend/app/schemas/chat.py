"""Request and response models for RAG chat queries."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ChatQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    dataset_id: UUID
    top_k: int | None = Field(default=None, ge=1)
    filters: dict[str, Any] | None = None

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question must not be blank.")
        return value


class ChatSourceResponse(BaseModel):
    property_id: str | None = None
    dataset_id: str | None = None
    type: str | None = None
    bedrooms: int | None = None
    bathrooms: int | None = None
    price: int | float | None = None
    listing_update_date: str | None = None
    property_type_full_description: str | None = None
    flood_risk: str | None = None
    is_new_home: bool | None = None
    laua: str | None = None
    crime_score_weight: int | float | None = None
    address: str | None = None
    content: str | None = None
    distance: float | None = None
    record_id: str | None = None
    metadata: dict[str, str | int | float | bool] | None = None


class ChatQueryResponse(BaseModel):
    answer: str
    sources: list[ChatSourceResponse]
    retrieved_count: int
    status: Literal[
        "success",
        "insufficient_information",
        "insufficient_context",
        "invalid_citations",
    ]
