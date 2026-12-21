import type { ApiError } from "@/lib/contracts";

/** Fired when the server no longer accepts the stored session. */
export const SESSION_EXPIRED_EVENT = "tickreply:session-expired";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

/**
 * The session is in an HttpOnly cookie, which this code cannot read and a script injected into
 * the page cannot steal. Here we only count the sessions of this page, to recognise late answers.
 */
let currentSession = 0;
let sessionCount = 0;

/** Called when the user is signed in, signed out, or got a new session. */
export function markSession(active: boolean): void {
  currentSession = active ? ++sessionCount : 0;
}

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
 * HTML invoice receipt) while still going through the shared session/error handling.
 */
export async function apiClientRaw(endpoint: string, options: RequestOptions = {}): Promise<Response> {
  const session = currentSession;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    // The server requires this for changes. Other websites cannot send it.
    "X-Requested-With": "TickReply",
    ...(options.headers as Record<string, string>),
  };

  const config: RequestInit = {
    ...options,
    credentials: "include",
    headers,
  };

  if (options.data) {
    config.body = JSON.stringify(options.data);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${endpoint}`, config);
  } catch {
    throw new ApiRequestError(
      {
        detail: "Unable to connect to TickReply backend API server. Please verify the backend is running.",
        code: "NETWORK_UNREACHABLE",
      },
      0
    );
  }

  // Only if that very session is still in use: a late answer must not end a newer one.
  if (response.status === 401 && session !== 0 && session === currentSession) {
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
