import { apiRequest } from './client';
import { isChatResponse, requireContract } from './contracts';
import type { ChatResponse } from './types';

export type ChatQuery = {
  question: string;
  top_k?: number;
};

export function queryChat(query: ChatQuery): Promise<ChatResponse> {
  return apiRequest<unknown>('/chat/query', {
    method: 'POST',
    body: JSON.stringify(query),
  }).then((response) => requireContract(response, isChatResponse, 'chat'));
}
