import { apiRequest } from './client';
import {
  isPropertyFilterOptions,
  isPropertyListResponse,
  isPropertyRecord,
  requireContract,
} from './contracts';
import type {
  PropertyFilters,
  PropertyFilterOptions,
  PropertyListResponse,
  PropertyRecord,
} from './types';

export type PropertySearch = {
  page?: number;
  page_size?: number;
  filters?: PropertyFilters;
};

export function listProperties(
  search: PropertySearch,
): Promise<PropertyListResponse> {
  const params = new URLSearchParams({
    page: String(search.page ?? 1),
    page_size: String(search.page_size ?? 20),
  });

  Object.entries(search.filters ?? {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      if (Array.isArray(value)) {
        value.forEach((item) => params.append(key, String(item)));
      } else {
        params.set(key, String(value));
      }
    }
  });
  return apiRequest<unknown>(`/properties?${params}`).then((response) =>
    requireContract(response, isPropertyListResponse, 'property list'),
  );
}

export function getPropertyFilterOptions(): Promise<PropertyFilterOptions> {
  return apiRequest<unknown>('/properties/filter-options').then(
    (response) =>
      requireContract(
        response,
        isPropertyFilterOptions,
        'property filter options',
      ),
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
