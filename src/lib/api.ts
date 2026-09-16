import type { ApiError } from "@/lib/contracts";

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

export async function apiClient<T>(endpoint: string, options: RequestOptions = {}): Promise<T> {
  const token = localStorage.getItem("revora_token");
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

  const response = await fetch(`${API_BASE_URL}${endpoint}`, config);

  if (!response.ok) {
    const errorData: ApiError = await response.json().catch(() => ({
      detail: "An unexpected error occurred",
      code: "NETWORK_ERROR",
    }));
    throw new ApiRequestError({
      detail: errorData.detail || `Request failed with status ${response.status}`,
      code: errorData.code || "REQUEST_ERROR",
      fields: errorData.fields,
    }, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}
