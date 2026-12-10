"""Schemas for property dataset ingestion."""

from typing import Literal

from pydantic import BaseModel


class ValidationIssue(BaseModel):
    """A dataset-level or row-level validation issue."""

    code: str
    message: str
    row: int | None = None
    column: str | None = None


class IngestionResponse(BaseModel):
    """Summary of a CSV upload and its record validation results."""

    dataset_id: str
    filename: str
    total_records: int
    valid_records: int
    invalid_records: int
    duplicate_records: int
    validation_errors: list[ValidationIssue]
    ingestion_status: Literal["completed", "completed_with_errors", "rejected"]
