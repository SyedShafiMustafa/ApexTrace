/**
 * Error raised for any failed API call.
 *
 * `status` is 0 for network failures and timeouts, so callers can distinguish
 * "backend unreachable" from "backend rejected the request" without inspecting
 * the message.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;

  constructor(message: string, status: number, code: string | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

/**
 * Base URL of the ApexTrace API.
 *
 * `VITE_API_BASE_URL` is authoritative. When it is unset the client uses a
 * same-origin `/api/v1` path, which the Vite dev server proxies to the local
 * backend (see vite.config.ts) and which a same-origin deployment serves
 * directly. No production host is hardcoded.
 */
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '/api/v1').replace(/\/+$/, '');

const DEFAULT_TIMEOUT_MS = 20_000;

type QueryValue = string | number | boolean | undefined | null;

function buildUrl(path: string, params?: Record<string, QueryValue>): string {
  const url = `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`;
  if (!params) return url;
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value));
    }
  }
  const query = search.toString();
  return query ? `${url}?${query}` : url;
}

function errorPayload(body: unknown): { code: string | null; message: string | null } {
  if (typeof body !== 'object' || body === null || !('error' in body)) {
    return { code: null, message: null };
  }
  const error = (body as { error?: { code?: unknown; message?: unknown } }).error;
  return {
    code: typeof error?.code === 'string' ? error.code : null,
    message: typeof error?.message === 'string' ? error.message : null,
  };
}

/**
 * Perform a typed GET request with a timeout, abort support and envelope-aware
 * error handling. Non-JSON responses are reported as protocol errors rather
 * than being parsed into a misleading value.
 */
export async function apiGet<T>(
  path: string,
  params?: Record<string, QueryValue>,
  options: { signal?: AbortSignal; timeoutMs?: number } = {},
): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(
    () => controller.abort(new DOMException('Request timed out', 'TimeoutError')),
    options.timeoutMs ?? DEFAULT_TIMEOUT_MS,
  );

  const forwardAbort = () => controller.abort(options.signal?.reason);
  if (options.signal) {
    if (options.signal.aborted) forwardAbort();
    else options.signal.addEventListener('abort', forwardAbort, { once: true });
  }

  let response: Response;
  try {
    response = await fetch(buildUrl(path, params), {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });
  } catch (error) {
    const aborted = controller.signal.aborted;
    const timedOut = error instanceof DOMException && error.name === 'TimeoutError';
    if (aborted && !timedOut && options.signal?.aborted) {
      throw new ApiError('Request cancelled', 0, 'CANCELLED');
    }
    throw new ApiError(
      timedOut
        ? `The API did not respond within ${(options.timeoutMs ?? DEFAULT_TIMEOUT_MS) / 1000}s.`
        : `Cannot reach the ApexTrace API at ${API_BASE_URL}.`,
      0,
      timedOut ? 'TIMEOUT' : 'NETWORK_ERROR',
    );
  } finally {
    window.clearTimeout(timeout);
    options.signal?.removeEventListener('abort', forwardAbort);
  }

  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      throw new ApiError(
        `The API returned a non-JSON response (HTTP ${response.status}).`,
        response.status,
        'INVALID_RESPONSE',
      );
    }
  }

  if (!response.ok) {
    const payload = errorPayload(body);
    throw new ApiError(
      payload.message ?? `Request failed with HTTP ${response.status}.`,
      response.status,
      payload.code,
    );
  }

  if (body === null) {
    throw new ApiError('The API returned an empty response.', response.status, 'INVALID_RESPONSE');
  }
  return body as T;
}
