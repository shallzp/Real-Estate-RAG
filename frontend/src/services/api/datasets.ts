import { apiRequest } from './client';
import {
  isDatasetDeleteResponse,
  isDatasetDetails,
  isDatasetListResponse,
  requireContract,
} from './contracts';
import type {
  DatasetDeleteResponse,
  DatasetDetails,
  DatasetListResponse,
  DatasetSummary,
} from './types';

let pendingDatasetList: Promise<DatasetSummary[]> | null = null;

export async function listDatasets(
  page = 1,
  pageSize = 100,
): Promise<DatasetListResponse> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  const response = await apiRequest<unknown>(`/datasets?${params}`);
  return requireContract(response, isDatasetListResponse, 'dataset list');
}

export function listAllDatasets(): Promise<DatasetSummary[]> {
  if (pendingDatasetList) return pendingDatasetList;

  const pending = (async () => {
    const firstPage = await listDatasets();
    const datasets = [...firstPage.datasets];
    const pageCount = Math.ceil(firstPage.total / firstPage.page_size);

    for (let page = 2; page <= pageCount; page += 1) {
      const result = await listDatasets(page, firstPage.page_size);
      datasets.push(...result.datasets);
    }

    if (datasets.length !== firstPage.total) {
      throw new Error('The dataset list changed while it was being loaded.');
    }
    return datasets;
  })();
  pendingDatasetList = pending;

  return pending.finally(() => {
    if (pendingDatasetList === pending) pendingDatasetList = null;
  });
}

export function getDataset(datasetId: string): Promise<DatasetDetails> {
  return apiRequest<unknown>(`/datasets/${encodeURIComponent(datasetId)}`)
    .then((response) =>
      requireContract(response, isDatasetDetails, 'dataset details'),
    );
}

export function deleteDataset(
  datasetId: string,
): Promise<DatasetDeleteResponse> {
  return apiRequest<unknown>(
    `/datasets/${encodeURIComponent(datasetId)}`,
    { method: 'DELETE' },
  ).then((response) =>
    requireContract(response, isDatasetDeleteResponse, 'dataset deletion'),
  );
}
