"""Property search and detail endpoints."""

from uuid import UUID

from fastapi import APIRouter, Query
from starlette.concurrency import run_in_threadpool

from app.schemas.properties import PropertyListResponse, PropertyRecordResponse
from app.services.properties import get_property, list_properties

router = APIRouter(prefix="/properties", tags=["properties"])


@router.get(
    "",
    response_model=PropertyListResponse,
    responses={
        404: {"description": "Dataset not found"},
        422: {"description": "Invalid property filters"},
    },
)
async def search_properties(
    dataset_id: UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    type: str | None = Query(default=None, max_length=100),
    min_bedrooms: int | None = Query(default=None, ge=0),
    max_bedrooms: int | None = Query(default=None, ge=0),
    min_bathrooms: int | None = Query(default=None, ge=0),
    max_bathrooms: int | None = Query(default=None, ge=0),
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    flood_risk: str | None = Query(default=None, max_length=100),
    is_new_home: bool | None = Query(default=None),
    laua: str | None = Query(default=None, max_length=32),
    min_crime_score_weight: float | None = Query(default=None),
    max_crime_score_weight: float | None = Query(default=None),
    address: str | None = Query(default=None, max_length=300),
) -> PropertyListResponse:
    """Search one dataset using exact property metadata filters."""
    return await run_in_threadpool(
        list_properties,
        dataset_id=dataset_id,
        page=page,
        page_size=page_size,
        type=type,
        min_bedrooms=min_bedrooms,
        max_bedrooms=max_bedrooms,
        min_bathrooms=min_bathrooms,
        max_bathrooms=max_bathrooms,
        min_price=min_price,
        max_price=max_price,
        flood_risk=flood_risk,
        is_new_home=is_new_home,
        laua=laua,
        min_crime_score_weight=min_crime_score_weight,
        max_crime_score_weight=max_crime_score_weight,
        address=address,
    )


@router.get(
    "/{property_id}",
    response_model=PropertyRecordResponse,
    responses={
        404: {"description": "Property not found"},
        409: {"description": "Property ID is ambiguous across datasets"},
    },
)
async def read_property(
    property_id: str,
    dataset_id: UUID | None = Query(default=None),
) -> PropertyRecordResponse:
    """Return one property; pass dataset_id if its ID is not globally unique."""
    return await run_in_threadpool(
        get_property,
        property_id,
        dataset_id,
    )
