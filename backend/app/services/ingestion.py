"""CSV ingestion, UK rental-listing validation, and local dataset storage."""

from __future__ import annotations

import csv
import json
import logging
import re
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any
from uuid import UUID

import pandas as pd
from pandas.errors import EmptyDataError, ParserError

from app.core.config import settings
from app.embeddings.model import generate_embeddings
from app.ingestion.document_builder import build_property_document
from app.ingestion.record_identity import make_stable_property_id
from app.schemas.ingestion import IngestionResponse, ValidationIssue
from app.vectorstore.chroma_client import VectorDocument, upsert_documents

logger = logging.getLogger(__name__)

INTEGER_COLUMNS = {"bedrooms", "bathrooms"}
NUMERIC_COLUMNS = {"price", "crime_score_weight"}
DATETIME_COLUMNS = {"listing_update_date"}
BOOLEAN_COLUMNS = {"is_new_home"}
MISSING_VALUES = {
    "",
    "n/a",
    "na",
    "nan",
    "nil",
    "none",
    "null",
    "not available",
}
ALLOWED_CONTENT_TYPES = {
    "application/csv",
    "application/octet-stream",
    "application/vnd.ms-excel",
    "text/csv",
    "text/plain",
}
INTERNAL_RECORD_ID_COLUMN = "rag_record_id"


class IngestionInputError(Exception):
    """Raised when an uploaded file cannot be accepted as CSV input."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        status_code: int,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def safe_filename(filename: str | None) -> str:
    """Return a safe basename while supporting Windows and POSIX separators."""
    basename = (filename or "").replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    basename = basename.replace("\x00", "").strip()
    if not basename or basename in {".", ".."}:
        raise IngestionInputError(
            "A filename is required.",
            code="missing_filename",
            status_code=400,
        )
    return basename


def normalize_column_name(value: str) -> str:
    """Standardize source headers without renaming actual dataset fields."""
    name = unicodedata.normalize("NFKC", value).strip()
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_").lower()


def configured_required_columns() -> list[str]:
    """Return configured required source columns."""
    return list(
        dict.fromkeys(
            normalize_column_name(column)
            for column in settings.rental_required_columns.split(",")
            if column.strip()
        )
    )


def _is_missing(value: Any) -> bool:
    if value is None or value.__class__.__name__ in {"NAType", "NaTType"}:
        return True
    if isinstance(value, str):
        return value.strip().casefold() in MISSING_VALUES
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _normalize_text(value: Any) -> str | None:
    if _is_missing(value):
        return None
    normalized = re.sub(r"\s+", " ", str(value)).strip()
    if normalized.casefold() in MISSING_VALUES:
        return None
    return normalized or None


def _parse_number(value: str, column: str) -> int | float:
    text = value.strip()
    numeric_pattern = (
        r"[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d*)?|\.\d+)"
    )
    if not re.fullmatch(numeric_pattern, text):
        raise InvalidOperation
    number = Decimal(text.replace(",", ""))
    if not number.is_finite():
        raise InvalidOperation
    if column in INTEGER_COLUMNS:
        if number != number.to_integral_value() or number < 0:
            raise InvalidOperation
        return int(number)
    if column == "price" and number < 0:
        raise InvalidOperation
    if number == number.to_integral_value():
        return int(number)
    return float(number)


def _parse_boolean(value: str) -> bool:
    normalized = value.strip().casefold()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    raise ValueError("Boolean values must be true or false.")


def _parse_datetime(value: str) -> pd.Timestamp:
    parsed = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(parsed):
        raise ValueError("Datetime could not be parsed.")
    return pd.Timestamp(parsed)


def _read_csv(content: bytes) -> pd.DataFrame:
    if not content:
        raise IngestionInputError(
            "The uploaded CSV is empty.",
            code="empty_file",
            status_code=422,
        )

    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise IngestionInputError(
            "CSV content must be UTF-8 encoded.",
            code="invalid_encoding",
            status_code=415,
        ) from error

    if "\x00" in decoded:
        raise IngestionInputError(
            "The uploaded content is not a valid text CSV file.",
            code="invalid_content",
            status_code=415,
        )

    try:
        raw_headers = next(csv.reader(StringIO(decoded, newline="")))
    except StopIteration as error:
        raise IngestionInputError(
            "The uploaded CSV does not contain a header row.",
            code="empty_csv",
            status_code=422,
        ) from error
    except csv.Error as error:
        raise IngestionInputError(
            f"The uploaded CSV header could not be parsed: {error}",
            code="malformed_csv",
            status_code=422,
        ) from error

    normalized_headers = [
        normalize_column_name(str(column)) for column in raw_headers
    ]
    if not normalized_headers or any(not column for column in normalized_headers):
        raise IngestionInputError(
            "CSV columns must have non-empty names.",
            code="invalid_header",
            status_code=422,
        )
    if len(set(normalized_headers)) != len(normalized_headers):
        raise IngestionInputError(
            "Column names must be unique after standardization.",
            code="duplicate_columns",
            status_code=422,
        )

    try:
        dataframe = pd.read_csv(
            BytesIO(content),
            dtype=str,
            keep_default_na=False,
            encoding="utf-8-sig",
        )
    except EmptyDataError as error:
        raise IngestionInputError(
            "The uploaded CSV does not contain a header row.",
            code="empty_csv",
            status_code=422,
        ) from error
    except ParserError as error:
        raise IngestionInputError(
            f"The uploaded CSV could not be parsed: {error}",
            code="malformed_csv",
            status_code=422,
        ) from error

    dataframe.columns = normalized_headers
    return dataframe.astype(object)


def rejected_response(
    dataset_id: UUID,
    filename: str,
    issue: ValidationIssue,
) -> IngestionResponse:
    return IngestionResponse(
        dataset_id=str(dataset_id),
        filename=filename,
        total_records=0,
        valid_records=0,
        invalid_records=0,
        duplicate_records=0,
        validation_errors=[issue],
        ingestion_status="rejected",
    )


def _append_issue(
    issues: list[ValidationIssue],
    row_errors: list[list[str]],
    row_index: int,
    *,
    code: str,
    message: str,
    column: str | None,
) -> None:
    row_errors[row_index].append(message)
    issues.append(
        ValidationIssue(
            code=code,
            message=message,
            row=row_index + 2,
            column=column,
        )
    )


def ingest_csv(
    *,
    dataset_id: UUID,
    filename: str,
    content_type: str | None,
    content: bytes,
) -> tuple[IngestionResponse, int]:
    """Validate, normalize, and save one property-rental CSV dataset."""
    safe_name = safe_filename(filename)
    if Path(safe_name).suffix.casefold() != ".csv":
        issue = ValidationIssue(
            code="unsupported_extension",
            message="Only files with the .csv extension are supported.",
        )
        return rejected_response(dataset_id, safe_name, issue), 415

    media_type = (content_type or "").split(";", maxsplit=1)[0].strip().casefold()
    if media_type and media_type not in ALLOWED_CONTENT_TYPES:
        issue = ValidationIssue(
            code="unsupported_content_type",
            message=f"Content type '{media_type}' is not supported for CSV uploads.",
        )
        return rejected_response(dataset_id, safe_name, issue), 415

    try:
        dataframe = _read_csv(content)
    except IngestionInputError as error:
        issue = ValidationIssue(code=error.code, message=str(error))
        return rejected_response(dataset_id, safe_name, issue), error.status_code

    total_records = len(dataframe.index)
    if total_records == 0:
        issue = ValidationIssue(
            code="no_records",
            message="The CSV contains a header but no property records.",
        )
        return rejected_response(dataset_id, safe_name, issue), 422

    source_columns = list(dataframe.columns)
    required_columns = configured_required_columns()
    configured_id_column = settings.property_id_column.strip()
    if configured_id_column:
        id_column = normalize_column_name(configured_id_column)
    elif "property_id" in dataframe.columns:
        id_column = "property_id"
    else:
        id_column = None
    if id_column is not None and id_column not in required_columns:
        required_columns.append(id_column)

    missing_columns = [
        column for column in required_columns if column not in dataframe.columns
    ]
    validation_errors = [
        ValidationIssue(
            code="missing_required_column",
            message=f"Required property column '{column}' is missing.",
            column=column,
        )
        for column in missing_columns
    ]
    row_errors: list[list[str]] = [[] for _ in range(total_records)]

    for column in source_columns:
        normalized_values: list[str | None] = []
        for value in dataframe[column].tolist():
            normalized = _normalize_text(value)
            if normalized is not None and column in {"type", "flood_risk", "address"}:
                normalized = normalized.title()
            elif normalized is not None and column == "laua":
                normalized = normalized.upper()
            normalized_values.append(normalized)
        dataframe[column] = pd.Series(
            normalized_values,
            index=dataframe.index,
            dtype=object,
        )

    for row_index in range(total_records):
        row = dataframe.iloc[row_index]
        for column in missing_columns:
            row_errors[row_index].append(f"Missing required column '{column}'.")

        for column in required_columns:
            if column not in dataframe.columns:
                continue
            if _is_missing(row[column]):
                _append_issue(
                    validation_errors,
                    row_errors,
                    row_index,
                    code="missing_required_value",
                    message=f"Required value for '{column}' is missing.",
                    column=column,
                )
                dataframe.iat[
                    row_index, dataframe.columns.get_loc(column)
                ] = None

        for column in (INTEGER_COLUMNS | NUMERIC_COLUMNS).intersection(source_columns):
            value = row[column]
            if _is_missing(value):
                dataframe.iat[row_index, dataframe.columns.get_loc(column)] = None
                continue
            try:
                parsed_number = _parse_number(str(value), column)
            except InvalidOperation:
                _append_issue(
                    validation_errors,
                    row_errors,
                    row_index,
                    code="invalid_numeric_value",
                    message=f"'{value}' is not a valid {column} value.",
                    column=column,
                )
                continue
            dataframe.iat[row_index, dataframe.columns.get_loc(column)] = parsed_number

        for column in BOOLEAN_COLUMNS.intersection(source_columns):
            value = row[column]
            if _is_missing(value):
                dataframe.iat[row_index, dataframe.columns.get_loc(column)] = None
                continue
            try:
                parsed_boolean = _parse_boolean(str(value))
            except ValueError:
                _append_issue(
                    validation_errors,
                    row_errors,
                    row_index,
                    code="invalid_boolean_value",
                    message=f"'{value}' is not a valid {column} value.",
                    column=column,
                )
                continue
            dataframe.iat[row_index, dataframe.columns.get_loc(column)] = parsed_boolean

        for column in DATETIME_COLUMNS.intersection(source_columns):
            value = row[column]
            if _is_missing(value):
                dataframe.iat[row_index, dataframe.columns.get_loc(column)] = None
                continue
            try:
                parsed_datetime = _parse_datetime(str(value))
            except ValueError:
                _append_issue(
                    validation_errors,
                    row_errors,
                    row_index,
                    code="invalid_datetime_value",
                    message=f"'{value}' is not a valid {column} value.",
                    column=column,
                )
                continue
            dataframe.iat[row_index, dataframe.columns.get_loc(column)] = parsed_datetime

    source_records = dataframe[source_columns].to_dict(orient="records")
    record_ids: list[str] = []
    for record in source_records:
        if id_column is not None and not _is_missing(record.get(id_column)):
            record_id = _normalize_text(record[id_column])
            if record_id is None:
                record_id = make_stable_property_id(record)
        else:
            record_id = make_stable_property_id(record)
        record_ids.append(record_id)

    identifier_counts = pd.Series(record_ids, dtype=object).value_counts()
    duplicate_indexes = [
        index
        for index, record_id in enumerate(record_ids)
        if identifier_counts[record_id] > 1
    ]
    for row_index in duplicate_indexes:
        record_id = record_ids[row_index]
        generated_id = id_column is None or _is_missing(
            source_records[row_index].get(id_column)
        )
        issue_column = INTERNAL_RECORD_ID_COLUMN if generated_id else id_column
        issue_code = "duplicate_record" if generated_id else "duplicate_property_id"
        _append_issue(
            validation_errors,
            row_errors,
            row_index,
            code=issue_code,
            message=f"Record identifier '{record_id}' is duplicated.",
            column=issue_column,
        )

    invalid_mask = [bool(errors) for errors in row_errors]
    invalid_records = sum(invalid_mask)
    valid_records = total_records - invalid_records
    duplicate_records = len(duplicate_indexes)

    if missing_columns:
        ingestion_status = "rejected"
        http_status = 422
    elif invalid_records:
        ingestion_status = "completed_with_errors"
        http_status = 200
    else:
        ingestion_status = "completed"
        http_status = 200

    dataframe[INTERNAL_RECORD_ID_COLUMN] = record_ids
    dataframe["ingestion_record_status"] = [
        "invalid" if errors else "valid" for errors in row_errors
    ]
    dataframe["ingestion_validation_errors"] = [
        "; ".join(errors) for errors in row_errors
    ]

    dataset_id_text = str(dataset_id)
    upload_directory = settings.data_directory / "uploads" / dataset_id_text
    processed_directory = settings.data_directory / "processed"
    upload_directory.mkdir(parents=True, exist_ok=True)
    processed_directory.mkdir(parents=True, exist_ok=True)

    original_path = upload_directory / safe_name
    processed_path = processed_directory / f"{dataset_id_text}.csv"
    documents_path = processed_directory / f"{dataset_id_text}.documents.jsonl"
    embeddings_path = processed_directory / f"{dataset_id_text}.embeddings.jsonl"
    manifest_path = processed_directory / f"{dataset_id_text}.dataset.json"
    temporary_documents_path = documents_path.with_suffix(".jsonl.tmp")
    temporary_embeddings_path = embeddings_path.with_suffix(".jsonl.tmp")
    temporary_manifest_path = manifest_path.with_suffix(".json.tmp")
    original_path.write_bytes(content)
    dataframe.to_csv(processed_path, index=False, encoding="utf-8")
    document_batch: list[
        tuple[str, str, dict[str, str | int | float | bool]]
    ] = []

    def write_document_batch(
        documents_file: Any,
        embeddings_file: Any,
    ) -> None:
        if not document_batch:
            return
        vectors = generate_embeddings(
            [document for _, document, _ in document_batch],
            batch_size=settings.embedding_batch_size,
        )
        upsert_documents(
            [
                VectorDocument(
                    id=vector_id,
                    document=document,
                    embedding=vector,
                    metadata=metadata,
                )
                for (vector_id, document, metadata), vector in zip(
                    document_batch,
                    vectors,
                    strict=True,
                )
            ],
            batch_size=settings.chroma_batch_size,
        )
        for (vector_id, document, metadata), vector in zip(
            document_batch,
            vectors,
            strict=True,
        ):
            json.dump(
                {"id": vector_id, "document": document, "metadata": metadata},
                documents_file,
                ensure_ascii=False,
                allow_nan=False,
            )
            documents_file.write("\n")
            json.dump(
                {
                    "id": vector_id,
                    "document": document,
                    "metadata": metadata,
                    "embedding": vector,
                    "embedding_model": settings.embedding_model_name,
                    "embedding_dimension": len(vector),
                },
                embeddings_file,
                ensure_ascii=False,
                allow_nan=False,
            )
            embeddings_file.write("\n")
        document_batch.clear()

    try:
        with (
            temporary_documents_path.open("w", encoding="utf-8") as documents_file,
            temporary_embeddings_path.open("w", encoding="utf-8") as embeddings_file,
        ):
            for record, record_id, is_invalid in zip(
                source_records,
                record_ids,
                invalid_mask,
                strict=True,
            ):
                if is_invalid:
                    continue
                property_document = build_property_document(
                    record,
                    dataset_id=dataset_id_text,
                    property_id=record_id,
                )
                document_id = f"{dataset_id_text}:{record_id}"
                document_batch.append(
                    (
                        document_id,
                        property_document.document,
                        property_document.metadata,
                    )
                )
                if len(document_batch) >= settings.embedding_batch_size:
                    write_document_batch(documents_file, embeddings_file)
            write_document_batch(documents_file, embeddings_file)

        temporary_documents_path.replace(documents_path)
        temporary_embeddings_path.replace(embeddings_path)
        with temporary_manifest_path.open("w", encoding="utf-8") as manifest_file:
            json.dump(
                {
                    "dataset_id": dataset_id_text,
                    "filename": safe_name,
                    "total_records": total_records,
                    "valid_records": valid_records,
                    "invalid_records": invalid_records,
                    "duplicate_records": duplicate_records,
                    "vector_records": valid_records,
                    "ingestion_status": ingestion_status,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                },
                manifest_file,
                ensure_ascii=False,
                allow_nan=False,
            )
        temporary_manifest_path.replace(manifest_path)
    except Exception:
        temporary_documents_path.unlink(missing_ok=True)
        temporary_embeddings_path.unlink(missing_ok=True)
        temporary_manifest_path.unlink(missing_ok=True)
        raise

    logger.info(
        "Processed dataset_id=%s filename=%s total=%d valid=%d invalid=%d duplicates=%d",
        dataset_id_text,
        safe_name,
        total_records,
        valid_records,
        invalid_records,
        duplicate_records,
    )

    return (
        IngestionResponse(
            dataset_id=dataset_id_text,
            filename=safe_name,
            total_records=total_records,
            valid_records=valid_records,
            invalid_records=invalid_records,
            duplicate_records=duplicate_records,
            validation_errors=validation_errors,
            ingestion_status=ingestion_status,
        ),
        http_status,
    )
