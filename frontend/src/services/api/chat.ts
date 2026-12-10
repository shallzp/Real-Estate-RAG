import { apiRequest } from './client';
import { isChatResponse, requireContract } from './contracts';
import type { ChatResponse, PropertyFilters } from './types';

export type ChatQuery = {
  question: string;
  dataset_id: string;
  top_k?: number;
  filters?: PropertyFilters;
};

export function queryChat(query: ChatQuery): Promise<ChatResponse> {
  return apiRequest<unknown>('/chat/query', {
    method: 'POST',
    body: JSON.stringify(query),
  }).then((response) => requireContract(response, isChatResponse, 'chat'));
}
