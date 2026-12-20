import type { ApiError } from "@/lib/contracts";

/** Fired when the server no longer accepts the stored session. */
export const SESSION_EXPIRED_EVENT = "tickreply:session-expired";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

interface RequestOptions extends RequestInit {
  data?: unknown;
}

export class ApiRequestError extends Error {
  readonly code: string;
  readonly fields?: unknown;
  readonly status: number;

  constructor(error: ApiError, status: number) {
    super(error.detail);
    this.name = "ApiRequestError";
    this.code = error.code;
    this.fields = error.fields;
    this.status = status;
  }
}

/**
 * Low-level authenticated request helper.
 *
 * Returns the raw `Response` so callers can read non-JSON payloads (for example the
 * HTML invoice receipt) while still going through the shared token/error handling.
 */
export async function apiClientRaw(endpoint: string, options: RequestOptions = {}): Promise<Response> {
  const token = localStorage.getItem("revora_token") || sessionStorage.getItem("revora_token");
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const config: RequestInit = {
    ...options,
    headers,
  };

  if (options.data) {
    config.body = JSON.stringify(options.data);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${endpoint}`, config);
  } catch (err: any) {
    throw new ApiRequestError(
      {
        detail: "Unable to connect to TickReply backend API server. Please verify the backend is running.",
        code: "NETWORK_UNREACHABLE",
      },
      0
    );
  }

  // Only if this very token is still in use: a late answer must not end a newer session.
  const currentToken = localStorage.getItem("revora_token") || sessionStorage.getItem("revora_token");
  if (response.status === 401 && token && token === currentToken) {
    window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
  }

  if (!response.ok) {
    const errorData: ApiError = await response.json().catch(() => ({
      detail: `Request failed with status ${response.status}`,
      code: "REQUEST_ERROR",
    }));
    throw new ApiRequestError(
      {
        detail: errorData.detail || `Request failed with status ${response.status}`,
        code: errorData.code || "REQUEST_ERROR",
        fields: errorData.fields,
      },
      response.status
    );
  }

  return response;
}

export async function apiClient<T>(endpoint: string, options: RequestOptions = {}): Promise<T> {
  const response = await apiClientRaw(endpoint, options);

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}
