import { ApiError } from './client';
import type {
  ChatResponse,
  ChatSource,
  DatasetDeleteResponse,
  DatasetDetails,
  DatasetListResponse,
  DatasetSummary,
  IngestionResponse,
  PropertyFilterOptions,
  PropertyListResponse,
  PropertyRecord,
  ValidationIssue,
} from './types';

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value));
}

function isString(value: unknown): value is string {
  return typeof value === 'string';
}

function isNullableString(value: unknown): value is string | null {
  return value === null || isString(value);
}

function isNullableNumber(value: unknown): value is number | null {
  return value === null || (typeof value === 'number' && Number.isFinite(value));
}

function isNullableBoolean(value: unknown): value is boolean | null {
  return value === null || typeof value === 'boolean';
}

function isNullableMetadata(value: unknown): value is Record<
  string,
  string | number | boolean
> | null {
  return value === null || (
    isRecord(value) &&
    Object.values(value).every(
      (item) =>
        typeof item === 'string' ||
        typeof item === 'boolean' ||
        (typeof item === 'number' && Number.isFinite(item)),
    )
  );
}

function isStatus(value: unknown): value is DatasetSummary['ingestion_status'] {
  return (
    value === 'completed' ||
    value === 'completed_with_errors' ||
    value === 'rejected'
  );
}

export function isValidationIssue(value: unknown): value is ValidationIssue {
  return (
    isRecord(value) &&
    isString(value.code) &&
    isString(value.message) &&
    (value.row === null || Number.isInteger(value.row)) &&
    isNullableString(value.column)
  );
}

export function isIngestionResponse(value: unknown): value is IngestionResponse {
  return (
    isRecord(value) &&
    isString(value.dataset_id) &&
    isString(value.filename) &&
    Number.isInteger(value.total_records) &&
    Number.isInteger(value.valid_records) &&
    Number.isInteger(value.invalid_records) &&
    Number.isInteger(value.duplicate_records) &&
    Array.isArray(value.validation_errors) &&
    value.validation_errors.every(isValidationIssue) &&
    isStatus(value.ingestion_status)
  );
}

export function isDatasetSummary(value: unknown): value is DatasetSummary {
  return (
    isRecord(value) &&
    isString(value.dataset_id) &&
    isString(value.filename) &&
    Number.isInteger(value.total_records) &&
    Number.isInteger(value.valid_records) &&
    Number.isInteger(value.invalid_records) &&
    Number.isInteger(value.duplicate_records) &&
    Number.isInteger(value.vector_records) &&
    isStatus(value.ingestion_status) &&
    isString(value.created_at)
  );
}

export function isDatasetDetails(value: unknown): value is DatasetDetails {
  return isDatasetSummary(value);
}

export function isDatasetListResponse(value: unknown): value is DatasetListResponse {
  return (
    isRecord(value) &&
    Array.isArray(value.datasets) &&
    value.datasets.every(isDatasetSummary) &&
    Number.isInteger(value.total) &&
    Number.isInteger(value.page) &&
    Number.isInteger(value.page_size) &&
    Number(value.page_size) > 0
  );
}

export function isDatasetDeleteResponse(
  value: unknown,
): value is DatasetDeleteResponse {
  return (
    isRecord(value) &&
    isString(value.dataset_id) &&
    typeof value.deleted === 'boolean' &&
    Number.isInteger(value.vector_records_deleted)
  );
}

export function isPropertyRecord(value: unknown): value is PropertyRecord {
  return (
    isRecord(value) &&
    isString(value.document_id) &&
    isString(value.property_id) &&
    isString(value.dataset_id) &&
    isNullableString(value.type) &&
    (value.bedrooms === null || Number.isInteger(value.bedrooms)) &&
    (value.bathrooms === null || Number.isInteger(value.bathrooms)) &&
    isNullableNumber(value.price) &&
    isNullableString(value.listing_update_date) &&
    isNullableString(value.property_type_full_description) &&
    isNullableString(value.flood_risk) &&
    isNullableBoolean(value.is_new_home) &&
    isNullableString(value.laua) &&
    isNullableNumber(value.crime_score_weight) &&
    isNullableString(value.address) &&
    isString(value.content) &&
    isNullableNumber(value.distance) &&
    isNullableMetadata(value.metadata)
  );
}

export function isPropertyListResponse(
  value: unknown,
): value is PropertyListResponse {
  return (
    isRecord(value) &&
    Array.isArray(value.properties) &&
    value.properties.every(isPropertyRecord) &&
    Number.isInteger(value.total) &&
    Number.isInteger(value.page) &&
    Number.isInteger(value.page_size) &&
    Number(value.page_size) > 0
  );
}

export function isPropertyFilterOptions(
  value: unknown,
): value is PropertyFilterOptions {
  const isNumericRange = (range: unknown) =>
    isRecord(range) &&
    isNullableNumber(range.minimum) &&
    isNullableNumber(range.maximum);

  return (
    isRecord(value) &&
    Array.isArray(value.types) &&
    value.types.every(isString) &&
    Array.isArray(value.areas) &&
    value.areas.every(isString) &&
    isNumericRange(value.price) &&
    isNumericRange(value.crime_score)
  );
}

export function isChatSource(value: unknown): value is ChatSource {
  return (
    isRecord(value) &&
    isNullableString(value.property_id) &&
    isNullableString(value.dataset_id) &&
    isNullableString(value.type) &&
    (value.bedrooms === null || Number.isInteger(value.bedrooms)) &&
    (value.bathrooms === null || Number.isInteger(value.bathrooms)) &&
    isNullableNumber(value.price) &&
    isNullableString(value.listing_update_date) &&
    isNullableString(value.property_type_full_description) &&
    isNullableString(value.flood_risk) &&
    isNullableBoolean(value.is_new_home) &&
    isNullableString(value.laua) &&
    isNullableNumber(value.crime_score_weight) &&
    isNullableString(value.address) &&
    isNullableString(value.content) &&
    isNullableNumber(value.distance) &&
    isNullableString(value.record_id) &&
    isNullableMetadata(value.metadata)
  );
}

export function isChatResponse(value: unknown): value is ChatResponse {
  return (
    isRecord(value) &&
    isString(value.answer) &&
    Array.isArray(value.sources) &&
    value.sources.every(isChatSource) &&
    Number.isInteger(value.retrieved_count) &&
    (
      value.status === 'success' ||
      value.status === 'insufficient_information' ||
      value.status === 'insufficient_context' ||
      value.status === 'invalid_citations'
    )
  );
}

export function requireContract<T>(
  value: unknown,
  guard: (candidate: unknown) => candidate is T,
  name: string,
): T {
  if (!guard(value)) {
    throw new ApiError(
      `The backend returned an unexpected ${name} response.`,
      502,
      'invalid_response',
      value,
    );
  }
  return value;
}
