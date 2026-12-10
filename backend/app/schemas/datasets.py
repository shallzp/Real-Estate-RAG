"""Request and response models for dataset management."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class DatasetManifest(BaseModel):
    """Persisted processing summary for an ingested dataset."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: UUID
    filename: str
    total_records: int
    valid_records: int
    invalid_records: int
    duplicate_records: int
    vector_records: int
    ingestion_status: Literal["completed", "completed_with_errors", "rejected"]
    created_at: datetime


class DatasetSummary(DatasetManifest):
    """Dataset listing entry."""


class DatasetDetails(DatasetManifest):
    """Dataset entry with current vector-store statistics."""


class DatasetListResponse(BaseModel):
    datasets: list[DatasetSummary]
    total: int
    page: int
    page_size: int


class DatasetDeleteResponse(BaseModel):
    dataset_id: UUID
    deleted: bool
    vector_records_deleted: int
