export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;
  readonly payload: unknown;

  constructor(
    message: string,
    status: number,
    code: string | null = null,
    payload: unknown = null,
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.payload = payload;
  }
}

const pendingGetRequests = new Map<string, Promise<unknown>>();

function getApiBaseUrl(): string {
  const configuredUrl = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (!configuredUrl) {
    throw new ApiError(
      'Set NEXT_PUBLIC_API_BASE_URL in the frontend environment.',
      0,
      'missing_api_url',
    );
  }
  return configuredUrl.replace(/\/+$/, '');
}

function describeError(payload: unknown, status: number): {
  message: string;
  code: string | null;
} {
  if (payload && typeof payload === 'object' && 'detail' in payload) {
    const detail = payload.detail;
    if (detail && typeof detail === 'object') {
      const code =
        'code' in detail && typeof detail.code === 'string'
          ? detail.code
          : null;
      const message =
        'message' in detail && typeof detail.message === 'string'
          ? detail.message
          : null;
      if ('errors' in detail && Array.isArray(detail.errors)) {
        const messages = detail.errors
          .map((item: unknown) =>
            item && typeof item === 'object' && 'message' in item &&
            typeof item.message === 'string'
              ? item.message
              : null,
          )
          .filter((item: string | null): item is string => item !== null);
        if (messages.length) {
          return {
            message: message
              ? `${message} ${messages.join(' ')}`
              : messages.join(' '),
            code,
          };
        }
      }
      if (message) return { message, code };
    }
  }
  return {
    message: `The backend request failed (HTTP ${status}).`,
    code: null,
  };
}

async function performRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const baseUrl = getApiBaseUrl();
  const requestHeaders = new Headers(init.headers);
  requestHeaders.set('Accept', 'application/json');

  if (
    init.body !== undefined &&
    !(typeof FormData !== 'undefined' && init.body instanceof FormData)
  ) {
    requestHeaders.set('Content-Type', 'application/json');
  }

  let response: Response;
  try {
    response = await fetch(
      `${baseUrl}${path.startsWith('/') ? path : `/${path}`}`,
      {
        ...init,
        headers: requestHeaders,
        cache: 'no-store',
      },
    );
  } catch {
    throw new ApiError(
      'Could not reach the backend. Check that it is running and try again.',
      0,
      'network_error',
    );
  }

  const contentType = response.headers.get('content-type') ?? '';
  let payload: unknown = null;
  if (contentType.includes('application/json')) {
    try {
      payload = await response.json();
    } catch {
      throw new ApiError(
        'The backend returned an unreadable JSON response.',
        response.status,
        'invalid_response',
      );
    }
  }

  if (!response.ok) {
    const error = describeError(payload, response.status);
    throw new ApiError(
      error.message,
      response.status,
      error.code,
      payload,
    );
  }

  if (payload === null) {
    throw new ApiError(
      'The backend returned an empty response.',
      response.status,
      'empty_response',
    );
  }
  return payload as T;
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const method = (init.method ?? 'GET').toUpperCase();
  const url = `${getApiBaseUrl()}${path.startsWith('/') ? path : `/${path}`}`;
  if (method !== 'GET') return performRequest<T>(path, init);

  const pending = pendingGetRequests.get(url);
  if (pending) return pending as Promise<T>;

  const request = performRequest<T>(path, init);
  pendingGetRequests.set(url, request);
  try {
    return await request;
  } finally {
    if (pendingGetRequests.get(url) === request) {
      pendingGetRequests.delete(url);
    }
  }
}

export function getApiErrorMessage(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : 'An unexpected error occurred. Please try again.';
}
