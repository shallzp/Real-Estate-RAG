"""Request and response models for property endpoints."""

from pydantic import BaseModel


class PropertyRecordResponse(BaseModel):
    document_id: str
    property_id: str
    dataset_id: str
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
    content: str
    distance: float | None = None
    metadata: dict[str, str | int | float | bool] | None = None


class PropertyListResponse(BaseModel):
    properties: list[PropertyRecordResponse]
    total: int
    page: int
    page_size: int


class PropertyNumericRange(BaseModel):
    minimum: float | None = None
    maximum: float | None = None


class PropertyFilterOptionsResponse(BaseModel):
    types: list[str]
    areas: list[str]
    price: PropertyNumericRange
    crime_score: PropertyNumericRange
