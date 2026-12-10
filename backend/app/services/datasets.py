"""Dataset manifest listing, detail retrieval, and managed deletion."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from app.core.config import settings
from app.schemas.datasets import (
    DatasetDeleteResponse,
    DatasetDetails,
    DatasetListResponse,
    DatasetManifest,
    DatasetSummary,
)
from app.services.ingestion import IngestionInputError, safe_filename
from app.vectorstore.chroma_client import (
    CollectionNotFoundError,
    VectorStoreError,
    delete_dataset as delete_vector_dataset,
    get_collection_stats,
)

logger = logging.getLogger(__name__)


class DatasetNotFoundError(LookupError):
    """Raised when the requested dataset has no persisted manifest."""


class DatasetStorageError(RuntimeError):
    """Raised when dataset files cannot be read or safely managed."""


def _manifest_path(dataset_id: UUID) -> Path:
    return (
        settings.data_directory
        / "processed"
        / f"{dataset_id}.dataset.json"
    )


def _validate_managed_paths(paths: list[Path], data_root: Path) -> None:
    resolved_root = data_root.resolve()
    for path in paths:
        if path.is_symlink():
            raise DatasetStorageError(
                "A managed dataset path is a symbolic link; deletion was stopped."
            )
        try:
            path.resolve().relative_to(resolved_root)
        except ValueError as error:
            raise DatasetStorageError(
                "A managed dataset path escaped the data directory."
            ) from error


def _read_manifest(path: Path) -> DatasetManifest:
    if not path.is_file():
        raise DatasetNotFoundError("Dataset was not found.")
    try:
        with path.open("r", encoding="utf-8") as manifest_file:
            data = json.load(manifest_file)
        manifest = DatasetManifest.model_validate(data)
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        logger.exception("Unable to read dataset manifest at %s.", path)
        raise DatasetStorageError("Dataset metadata could not be read.") from error
    if path.stem != f"{manifest.dataset_id}.dataset":
        raise DatasetStorageError("Dataset manifest ID does not match its filename.")
    return manifest


def _read_manifests() -> list[DatasetManifest]:
    manifest_directory = settings.data_directory / "processed"
    if not manifest_directory.exists():
        return []
    return [
        _read_manifest(path)
        for path in manifest_directory.glob("*.dataset.json")
        if path.is_file()
    ]


def get_registered_dataset_ids() -> list[str]:
    """Return IDs for datasets with persisted manifests."""
    return [str(manifest.dataset_id) for manifest in _read_manifests()]


def list_datasets(page: int = 1, page_size: int = 20) -> DatasetListResponse:
    """Return saved dataset summaries in reverse creation order."""
    manifests = _read_manifests()
    if not manifests:
        return DatasetListResponse(
            datasets=[],
            total=0,
            page=page,
            page_size=page_size,
        )

    manifests.sort(key=lambda item: item.created_at, reverse=True)
    start = (page - 1) * page_size
    return DatasetListResponse(
        datasets=[
            DatasetSummary.model_validate(item.model_dump())
            for item in manifests[start : start + page_size]
        ],
        total=len(manifests),
        page=page,
        page_size=page_size,
    )


def get_dataset(dataset_id: UUID) -> DatasetDetails:
    """Return processing counts and current vector-store statistics."""
    manifest = _read_manifest(_manifest_path(dataset_id))
    try:
        vector_records = get_collection_stats(str(dataset_id))["document_count"]
    except CollectionNotFoundError:
        vector_records = 0
    except VectorStoreError:
        logger.exception("Unable to load vector statistics for dataset %s.", dataset_id)
        raise
    return DatasetDetails.model_validate(
        {
            **manifest.model_dump(),
            "vector_records": vector_records,
        }
    )


def delete_dataset(dataset_id: UUID) -> DatasetDeleteResponse:
    """Delete one dataset's vectors and only its managed local artifacts."""
    manifest = _read_manifest(_manifest_path(dataset_id))
    try:
        filename = safe_filename(manifest.filename)
    except IngestionInputError as error:
        raise DatasetStorageError(
            "Stored dataset filename is invalid; local files were not removed."
        ) from error
    if filename != manifest.filename:
        raise DatasetStorageError(
            "Stored dataset filename is invalid; local files were not removed."
        )

    data_root = settings.data_directory
    upload_root = data_root / "uploads"
    upload_directory = upload_root / str(dataset_id)
    original_file = upload_directory / filename
    processed_directory = data_root / "processed"
    generated_files = [
        processed_directory / f"{dataset_id}.csv",
        processed_directory / f"{dataset_id}.documents.jsonl",
        processed_directory / f"{dataset_id}.embeddings.jsonl",
        _manifest_path(dataset_id),
    ]
    _validate_managed_paths(
        [
            upload_root,
            upload_directory,
            original_file,
            processed_directory,
            *generated_files,
        ],
        data_root,
    )

    try:
        vector_records_deleted = delete_vector_dataset(str(dataset_id))
    except CollectionNotFoundError:
        vector_records_deleted = 0
    except VectorStoreError:
        logger.exception("Unable to delete vector records for dataset %s.", dataset_id)
        raise

    if original_file.exists():
        try:
            original_file.unlink()
        except OSError as error:
            raise DatasetStorageError(
                "The uploaded source file could not be deleted."
            ) from error
    if upload_directory.is_dir():
        try:
            if not any(upload_directory.iterdir()):
                upload_directory.rmdir()
        except OSError as error:
            raise DatasetStorageError(
                "The uploaded source directory could not be cleaned up."
            ) from error

    try:
        for path in generated_files:
            path.unlink(missing_ok=True)
    except OSError as error:
        raise DatasetStorageError(
            "Processed dataset files could not be deleted."
        ) from error

    return DatasetDeleteResponse(
        dataset_id=dataset_id,
        deleted=True,
        vector_records_deleted=vector_records_deleted,
    )
