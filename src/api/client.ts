export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim();
  if (configured) {
    return configured.replace(/\/+$/, '');
  }
  return 'http://127.0.0.1:8000';
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const baseUrl = getApiBaseUrl();
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const url = `${baseUrl}${normalizedPath}`;

  const baseHeaders: Record<string, string> = {};
  if (!(init.body instanceof FormData)) {
    baseHeaders['Content-Type'] = 'application/json';
  }

  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        ...baseHeaders,
        ...(init.headers || {}),
      },
    });
  } catch (err) {
    if ((err instanceof DOMException && err.name === 'AbortError') || init.signal?.aborted) {
      throw err;
    }
    throw new ApiError(
      0,
      'Unable to reach the Finora backend API. Ensure FastAPI is running and accessible.'
    );
  }

  if (!response.ok) {
    let detail = `Request failed with HTTP ${response.status}.`;
    try {
      const errorBody = await response.json();
      if (typeof errorBody?.detail === 'string') {
        detail = errorBody.detail;
      }
    } catch {
      // Preserve fallback HTTP message when body is not JSON
    }
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}
