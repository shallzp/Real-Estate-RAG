import { ApiError, apiRequest } from './client';
import { isIngestionResponse, requireContract } from './contracts';
import type { IngestionResponse } from './types';

export async function uploadDataset(file: File): Promise<IngestionResponse> {
  const formData = new FormData();
  formData.append('file', file);

  try {
    const response = await apiRequest<unknown>('/ingestion/upload', {
      method: 'POST',
      body: formData,
    });
    return requireContract(response, isIngestionResponse, 'ingestion');
  } catch (error) {
    if (
      error instanceof ApiError &&
      [400, 413, 415, 422].includes(error.status) &&
      isIngestionResponse(error.payload)
    ) {
      return error.payload;
    }
    throw error;
  }
}
