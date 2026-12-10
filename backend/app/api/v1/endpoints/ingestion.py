"""Dataset ingestion endpoints."""

from hashlib import sha256
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import APIRouter, File, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.schemas.ingestion import IngestionResponse, ValidationIssue
from app.services.ingestion import (
    IngestionInputError,
    ingest_csv,
    rejected_response,
    safe_filename,
)

router = APIRouter(prefix="/ingestion", tags=["ingestion"])


@router.post("/upload", response_model=IngestionResponse)
async def upload_property_csv(
    response: Response,
    file: UploadFile = File(...),
) -> IngestionResponse:
    """Accept, validate, normalize, and save a property CSV dataset."""
    dataset_id = uuid4()

    try:
        filename = safe_filename(file.filename)
    except IngestionInputError as error:
        response.status_code = error.status_code
        return rejected_response(
            dataset_id,
            file.filename or "",
            ValidationIssue(code=error.code, message=str(error)),
        )

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        response.status_code = 413
        return rejected_response(
            dataset_id,
            filename,
            ValidationIssue(
                code="file_too_large",
                message=f"File exceeds the {settings.max_upload_size_mb} MB upload limit.",
            ),
        )

    identity = "\0".join(
        (
            filename,
            sha256(content).hexdigest(),
            settings.rental_required_columns,
            settings.property_id_column,
        )
    )
    dataset_id = uuid5(NAMESPACE_URL, identity)
    result, status_code = await run_in_threadpool(
        ingest_csv,
        dataset_id=dataset_id,
        filename=filename,
        content_type=file.content_type,
        content=content,
    )
    response.status_code = status_code
    return result
