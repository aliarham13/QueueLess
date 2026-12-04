
const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ??
  "http://localhost:8000/api/v1";

export interface Customer {
  id: string;
  name: string;
  email: string;
  created_at: string;
}

export interface CustomerAuthResponse {
  access_token: string;
  expires_in: number;
  token_type: string;
  customer: Customer;
}

export interface CustomerMessageResponse {
  message: string;
}

export interface CustomerToken {
  id: string;
  session_queue_id: string;
  token_number: number;
  customer_name: string;
  customer_phone: string | null;
  status:
    | "waiting"
    | "serving"
    | "completed"
    | "skipped"
    | "cancelled";
  called_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CustomerTokenTracking {
  token_number: number;
  status: CustomerToken["status"];
  people_ahead: number;
  currently_serving_token: number | null;
  waiting_count: number;
  estimated_wait_minutes: number | null;
}

export interface PublicQueue {
  business_name: string;
  queue_name: string;
  description: string | null;
  status:
    | "scheduled"
    | "active"
    | "paused"
    | "completed"
    | "ended"
    | "cancelled"
    | "unavailable";
  session_date: string | null;
  starts_at: string | null;
  ends_at: string | null;
  currently_serving_token: number | null;
  waiting_count: number;
  is_accepting_customers: boolean;
}

export class CustomerApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "CustomerApiError";
    this.status = status;
  }
}

let customerAccessToken: string | null = null;

let customerRefreshPromise:
  | Promise<CustomerAuthResponse>
  | null = null;

export function setCustomerAccessToken(
  token: string | null,
): void {
  customerAccessToken = token;
}

export function getCustomerAccessToken(): string | null {
  return customerAccessToken;
}

async function parseCustomerResponse<T>(
  response: Response,
): Promise<T> {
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
        .map(
          (item: { msg?: string }) =>
            item.msg ?? "Invalid input",
        )
        .join(", ");
    } else if (typeof payload?.message === "string") {
      message = payload.message;
    }

    throw new CustomerApiError(message, response.status);
  }

  return payload as T;
}

export async function refreshCustomerSession(): Promise<CustomerAuthResponse> {
  if (!customerRefreshPromise) {
    customerRefreshPromise = (async () => {
      const response = await fetch(
        `${API_BASE_URL}/customers/auth/refresh`,
        {
          method: "POST",
          credentials: "include",
          headers: {
            Accept: "application/json",
            "X-Requested-With": "XMLHttpRequest",
          },
        },
      );

      const result =
        await parseCustomerResponse<CustomerAuthResponse>(
          response,
        );

      setCustomerAccessToken(result.access_token);

      return result;
    })().finally(() => {
      customerRefreshPromise = null;
    });
  }

  return customerRefreshPromise;
}

interface CustomerRequestOptions extends RequestInit {
  authenticated?: boolean;
  retryOnUnauthorized?: boolean;
}

export async function customerApiRequest<T>(
  path: string,
  options: CustomerRequestOptions = {},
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
    if (authenticated && customerAccessToken) {
      requestHeaders.set(
        "Authorization",
        `Bearer ${customerAccessToken}`,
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
    path !== "/customers/auth/refresh"
  ) {
    try {
      await refreshCustomerSession();
      response = await sendRequest();
    } catch {
      setCustomerAccessToken(null);
    }
  }

  return parseCustomerResponse<T>(response);
}

export function getCustomerWebSocketUrl(
  path: string,
): string {
  const websocketBase = API_BASE_URL
    .replace(/^https:/, "wss:")
    .replace(/^http:/, "ws:")
    .replace(/\/$/, "");

  return `${websocketBase}${path}`;
}
