import { apiRequest } from './client';
import {
  isPropertyListResponse,
  isPropertyRecord,
  requireContract,
} from './contracts';
import type {
  PropertyFilters,
  PropertyListResponse,
  PropertyRecord,
} from './types';

export type PropertySearch = {
  dataset_id: string;
  page?: number;
  page_size?: number;
  filters?: PropertyFilters;
};

export function listProperties(
  search: PropertySearch,
): Promise<PropertyListResponse> {
  const params = new URLSearchParams({
    dataset_id: search.dataset_id,
    page: String(search.page ?? 1),
    page_size: String(search.page_size ?? 20),
  });

  Object.entries(search.filters ?? {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      params.set(key, String(value));
    }
  });
  return apiRequest<unknown>(`/properties?${params}`).then((response) =>
    requireContract(response, isPropertyListResponse, 'property list'),
  );
}

export function getProperty(
  propertyId: string,
  datasetId: string,
): Promise<PropertyRecord> {
  const params = new URLSearchParams({ dataset_id: datasetId });
  return apiRequest<unknown>(
    `/properties/${encodeURIComponent(propertyId)}?${params}`,
  ).then((response) =>
    requireContract(response, isPropertyRecord, 'property record'),
  );
}
