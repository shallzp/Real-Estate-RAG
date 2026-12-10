"""Dataset listing, detail, and deletion endpoints."""

from uuid import UUID

from fastapi import APIRouter, Query
from starlette.concurrency import run_in_threadpool

from app.schemas.datasets import (
    DatasetDeleteResponse,
    DatasetDetails,
    DatasetListResponse,
)
from app.services.datasets import (
    delete_dataset,
    get_dataset,
    list_datasets,
)

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.get("", response_model=DatasetListResponse)
async def read_datasets(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> DatasetListResponse:
    """List saved datasets with processing counts."""
    return await run_in_threadpool(
        list_datasets,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{dataset_id}",
    response_model=DatasetDetails,
    responses={404: {"description": "Dataset not found"}},
)
async def read_dataset(dataset_id: UUID) -> DatasetDetails:
    """Return one dataset's processing and vector statistics."""
    return await run_in_threadpool(get_dataset, dataset_id)


@router.delete(
    "/{dataset_id}",
    response_model=DatasetDeleteResponse,
    responses={404: {"description": "Dataset not found"}},
)
async def remove_dataset(dataset_id: UUID) -> DatasetDeleteResponse:
    """Delete one dataset's ChromaDB records and managed files."""
    return await run_in_threadpool(delete_dataset, dataset_id)
