
const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ??
  "http://localhost:8000/api/v1";

export interface AuthUser {
  id: string;
  full_name: string;
  email: string;
  is_email_verified: boolean;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

export interface ApiMessage {
  message: string;
}

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

let accessToken: string | null = null;
let refreshPromise: Promise<AuthResponse> | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (response.status === 204) {
    return undefined as T;
  }

  const payload = await response.json().catch(() => null);

  if (!response.ok) {
    let message = "Something went wrong. Please try again.";

    if (typeof payload?.detail === "string") {
      message = payload.detail;
    } else if (Array.isArray(payload?.detail)) {
      message = payload.detail
        .map((item: { msg?: string }) => item.msg ?? "Invalid input")
        .join(", ");
    } else if (typeof payload?.message === "string") {
      message = payload.message;
    }

    throw new ApiError(message, response.status);
  }

  return payload as T;
}

async function refreshAccessToken(): Promise<AuthResponse> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: {
          Accept: "application/json",
          "X-Requested-With": "XMLHttpRequest",
        },
      });

      const result = await parseResponse<AuthResponse>(response);

      setAccessToken(result.access_token);

      return result;
    })().finally(() => {
      refreshPromise = null;
    });
  }

  return refreshPromise;
}

export async function restoreSession(): Promise<AuthResponse> {
  return refreshAccessToken();
}

interface ApiRequestOptions extends RequestInit {
  authenticated?: boolean;
  retryOnUnauthorized?: boolean;
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const {
    authenticated = true,
    retryOnUnauthorized = true,
    headers,
    ...requestOptions
  } = options;

  const requestHeaders = new Headers(headers);

  requestHeaders.set("Accept", "application/json");
  requestHeaders.set("X-Requested-With", "XMLHttpRequest");

  if (
    requestOptions.body &&
    !(requestOptions.body instanceof FormData)
  ) {
    requestHeaders.set("Content-Type", "application/json");
  }

  const sendRequest = async (): Promise<Response> => {
    if (authenticated && accessToken) {
      requestHeaders.set(
        "Authorization",
        `Bearer ${accessToken}`,
      );
    } else {
      requestHeaders.delete("Authorization");
    }

    return fetch(`${API_BASE_URL}${path}`, {
      ...requestOptions,
      headers: requestHeaders,
      credentials: "include",
    });
  };

  let response = await sendRequest();

  if (
    response.status === 401 &&
    authenticated &&
    retryOnUnauthorized &&
    path !== "/auth/refresh"
  ) {
    try {
      await refreshAccessToken();
      response = await sendRequest();
    } catch {
      setAccessToken(null);
    }
  }

  return parseResponse<T>(response);
}
