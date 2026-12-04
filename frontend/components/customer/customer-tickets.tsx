
"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

import {
  customerApiRequest,
  getCustomerAccessToken,
  getCustomerWebSocketUrl,
  type CustomerToken,
  type CustomerTokenTracking,
} from "@/lib/api/customer-client";

import { useCustomerAuth } from "@/components/customer/customer-auth-provider";

function Icon({
  children,
  className = "",
}: {
  children: string;
  className?: string;
}) {
  return (
    <span
      className={`material-symbols-outlined ${className}`}
      aria-hidden="true"
    >
      {children}
    </span>
  );
}

function formatTokenNumber(value: number): string {
  return `#${value}`;
}

function formatDate(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "—";
  }

  return new Intl.DateTimeFormat("en-PK", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function getStatusLabel(status: CustomerToken["status"]): string {
  const labels: Record<CustomerToken["status"], string> = {
    waiting: "Waiting",
    serving: "Being served",
    completed: "Completed",
    skipped: "Skipped",
    cancelled: "Cancelled",
  };

  return labels[status];
}

function getStatusClass(status: CustomerToken["status"]): string {
  const classes: Record<CustomerToken["status"], string> = {
    waiting: "bg-warning/10 text-warning",
    serving: "bg-success/10 text-success",
    completed: "bg-primary/10 text-primary",
    skipped: "bg-surface-muted text-muted",
    cancelled: "bg-danger/10 text-danger",
  };

  return classes[status];
}

function LoadingState() {
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div className="flex items-center gap-3 text-sm text-muted">
        <span className="size-5 animate-spin rounded-full border-2 border-border border-t-primary" />
        Loading your tickets...
      </div>
    </main>
  );
}

function CustomerRequiredState() {
  return (
    <main className="flex min-h-screen items-center justify-center p-5">
      <section className="ql-card w-full max-w-md p-7 text-center">
        <Icon className="text-4xl text-primary">
          lock
        </Icon>

        <h1 className="mt-4 font-headline text-xl font-bold">
          Customer verification required
        </h1>

        <p className="mt-2 text-sm leading-6 text-muted">
          Verify your email through a public queue link to access
          your customer tickets.
        </p>

        <Link
          href="/"
          className="ql-button ql-button-primary mt-6 w-full"
        >
          Go to QueueLess
        </Link>
      </section>
    </main>
  );
}

function CustomerHeader({
  customerName,
  onLogout,
}: {
  customerName: string;
  onLogout: () => Promise<void>;
}) {
  const [loggingOut, setLoggingOut] = useState(false);

  async function handleLogout() {
    setLoggingOut(true);

    try {
      await onLogout();
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <header className="mb-8 flex flex-wrap items-center justify-between gap-4">
      <Link href="/" className="flex items-center gap-2">
        <span className="flex size-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
          <Icon className="text-xl">confirmation_number</Icon>
        </span>

        <span className="font-headline text-lg font-bold">
          QueueLess
        </span>
      </Link>

      <div className="flex items-center gap-3">
        <div className="hidden text-right sm:block">
          <p className="text-xs text-muted">Signed in as</p>
          <p className="text-sm font-semibold">
            {customerName}
          </p>
        </div>

        <button
          type="button"
          onClick={() => void handleLogout()}
          disabled={loggingOut}
          className="ql-button ql-button-secondary min-h-9 px-3 py-2 text-xs"
        >
          <Icon className="text-base">logout</Icon>
          {loggingOut ? "Signing out..." : "Sign out"}
        </button>
      </div>
    </header>
  );
}

/* =========================================================
   CUSTOMER TICKET LIST
========================================================= */

export function CustomerTicketsPage() {
  const {
    customer,
    status: authStatus,
    logout,
  } = useCustomerAuth();

  const [tokens, setTokens] = useState<CustomerToken[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadTickets = useCallback(async () => {
    try {
      const result = await customerApiRequest<CustomerToken[]>(
        "/queues/customer/tokens?limit=100&offset=0",
        {
          method: "GET",
        },
      );

      setTokens(result);
      setError("");
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : "Unable to load your tickets.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (authStatus === "authenticated") {
      void loadTickets();
    } else if (authStatus === "unauthenticated") {
      setLoading(false);
    }
  }, [authStatus, loadTickets]);

  if (authStatus === "loading" || loading) {
    return <LoadingState />;
  }

  if (authStatus !== "authenticated" || !customer) {
    return <CustomerRequiredState />;
  }

  const activeTokens = tokens.filter(
    (token) =>
      token.status === "waiting" ||
      token.status === "serving",
  );

  const previousTokens = tokens.filter(
    (token) =>
      token.status !== "waiting" &&
      token.status !== "serving",
  );

  return (
    <main className="min-h-screen px-4 py-8 sm:px-6 sm:py-12">
      <div className="mx-auto max-w-4xl">
        <CustomerHeader
          customerName={customer.name}
          onLogout={logout}
        />

        <div className="mb-7">
          <p className="text-xs font-semibold uppercase tracking-wider text-muted">
            Customer workspace
          </p>

          <h1 className="mt-2 font-headline text-3xl font-bold tracking-tight">
            My tickets
          </h1>

          <p className="mt-2 text-sm leading-6 text-muted">
            View your queue tickets and follow your position
            while you wait.
          </p>
        </div>

        {error ? (
          <div
            role="alert"
            className="mb-5 flex items-center justify-between gap-3 rounded-lg border border-danger/20 bg-danger/10 p-4 text-sm text-danger"
          >
            <span>{error}</span>

            <button
              type="button"
              onClick={() => void loadTickets()}
              className="font-semibold underline"
            >
              Retry
            </button>
          </div>
        ) : null}

        <section className="mb-7">
          <div className="mb-4 flex items-center justify-between gap-3">
            <h2 className="font-headline text-lg font-bold">
              Active tickets
            </h2>

            <span className="rounded-full bg-success/10 px-3 py-1 text-xs font-semibold text-success">
              {activeTokens.length}
            </span>
          </div>

          {activeTokens.length === 0 ? (
            <div className="ql-card">
              <div className="flex flex-col items-center px-5 py-10 text-center">
                <span className="flex size-12 items-center justify-center rounded-full bg-surface-muted text-muted">
                  <Icon className="text-2xl">
                    confirmation_number
                  </Icon>
                </span>

                <h3 className="mt-4 font-semibold">
                  No active tickets
                </h3>

                <p className="mt-1 max-w-sm text-sm leading-6 text-muted">
                  When you join a QueueLess queue, your ticket
                  will appear here.
                </p>

                <Link
                  href="/"
                  className="ql-button ql-button-primary mt-5"
                >
                  Explore QueueLess
                </Link>
              </div>
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {activeTokens.map((token) => (
                <Link
                  key={token.id}
                  href={`/customer/tickets/${token.id}`}
                  className="ql-card block p-5 transition-all hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="text-xs text-muted">
                        Your token
                      </p>

                      <p className="mt-1 font-headline text-3xl font-bold tabular-nums">
                        {formatTokenNumber(token.token_number)}
                      </p>
                    </div>

                    <span
                      className={`rounded-full px-3 py-1 text-[11px] font-semibold ${getStatusClass(
                        token.status,
                      )}`}
                    >
                      {getStatusLabel(token.status)}
                    </span>
                  </div>

                  <div className="mt-5 border-t border-border pt-4">
                    <p className="text-xs text-muted">
                      Issued
                    </p>

                    <p className="mt-1 text-sm font-medium">
                      {formatDate(token.created_at)}
                    </p>
                  </div>

                  <div className="mt-4 flex items-center justify-between text-xs font-semibold text-primary">
                    View live tracking
                    <Icon className="text-base">
                      arrow_forward
                    </Icon>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </section>

        <section>
          <div className="mb-4 flex items-center justify-between gap-3">
            <h2 className="font-headline text-lg font-bold">
              Previous tickets
            </h2>

            <span className="rounded-full bg-surface-muted px-3 py-1 text-xs font-semibold text-muted">
              {previousTokens.length}
            </span>
          </div>

          {previousTokens.length === 0 ? (
            <div className="ql-card p-6 text-center text-sm text-muted">
              Your completed and cancelled tickets will appear
              here.
            </div>
          ) : (
            <div className="ql-card divide-y divide-border">
              {previousTokens.map((token) => (
                <Link
                  key={token.id}
                  href={`/customer/tickets/${token.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 p-4 transition-colors hover:bg-surface-muted/40"
                >
                  <div>
                    <p className="font-headline text-lg font-bold tabular-nums">
                      {formatTokenNumber(token.token_number)}
                    </p>

                    <p className="mt-1 text-xs text-muted">
                      {formatDate(token.created_at)}
                    </p>
                  </div>

                  <span
                    className={`rounded-full px-3 py-1 text-[11px] font-semibold ${getStatusClass(
                      token.status,
                    )}`}
                  >
                    {getStatusLabel(token.status)}
                  </span>
                </Link>
              ))}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}

/* =========================================================
   INDIVIDUAL TICKET TRACKING
========================================================= */

export function CustomerTicketTrackingPage({
  tokenId,
}: {
  tokenId: string;
}) {
  const {
    customer,
    status: authStatus,
    logout,
  } = useCustomerAuth();

  const [token, setToken] = useState<CustomerToken | null>(
    null,
  );

  const [tracking, setTracking] =
    useState<CustomerTokenTracking | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionLoading, setActionLoading] = useState(false);

  const [connected, setConnected] = useState(false);

  const websocketRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);

  const loadTicket = useCallback(async () => {
    try {
      const [loadedToken, loadedTracking] =
        await Promise.all([
          customerApiRequest<CustomerToken>(
            `/queues/customer/tokens/${tokenId}`,
            { method: "GET" },
          ),

          customerApiRequest<CustomerTokenTracking>(
            `/queues/customer/tokens/${tokenId}/tracking`,
            { method: "GET" },
          ),
        ]);

      setToken(loadedToken);
      setTracking(loadedTracking);
      setError("");
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : "Unable to load this ticket.",
      );
    } finally {
      setLoading(false);
    }
  }, [tokenId]);

  useEffect(() => {
    if (authStatus === "authenticated") {
      void loadTicket();
    } else if (authStatus === "unauthenticated") {
      setLoading(false);
    }
  }, [authStatus, loadTicket]);

  useEffect(() => {
    if (
      authStatus !== "authenticated" ||
      !token
    ) {
      return;
    }

    let active = true;
    let reconnectDelay = 2000;

    function connect() {
      if (!active) {
        return;
      }

      const accessToken = getCustomerAccessToken();

      if (!accessToken) {
        reconnectTimerRef.current = window.setTimeout(
          connect,
          reconnectDelay,
        );

        return;
      }

      const websocket = new WebSocket(
        getCustomerWebSocketUrl(
          `/ws/customer/tokens/${tokenId}`,
        ),
      );

      websocketRef.current = websocket;

      websocket.onopen = () => {
        if (!active) {
          websocket.close();
          return;
        }

        websocket.send(
          JSON.stringify({
            type: "authenticate",
            token: accessToken,
          }),
        );
      };

      websocket.onmessage = (event) => {
        if (!active) {
          return;
        }

        try {
          const message = JSON.parse(event.data) as {
            type?: string;
          };

          if (message.type === "connected") {
            setConnected(true);
            reconnectDelay = 2000;
            return;
          }

          if (
            message.type === "token.updated" ||
            message.type === "queue.updated"
          ) {
            void loadTicket();
          }
        } catch {
          // Ignore malformed WebSocket messages.
        }
      };

      websocket.onerror = () => {
        if (active) {
          setConnected(false);
        }
      };

      websocket.onclose = () => {
        if (!active) {
          return;
        }

        setConnected(false);

        reconnectTimerRef.current = window.setTimeout(
          connect,
          reconnectDelay,
        );

        reconnectDelay = Math.min(
          reconnectDelay * 2,
          15000,
        );
      };
    }

    connect();

    return () => {
      active = false;

      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
      }

      websocketRef.current?.close();
      websocketRef.current = null;
      setConnected(false);
    };
  }, [authStatus, token?.id, tokenId, loadTicket]);

  useEffect(() => {
    if (authStatus !== "authenticated") {
      return;
    }

    const interval = window.setInterval(() => {
      void loadTicket();
    }, 15000);

    return () => {
      window.clearInterval(interval);
    };
  }, [authStatus, loadTicket]);

  async function cancelTicket() {
    if (!token || token.status !== "waiting") {
      return;
    }

    setActionLoading(true);
    setError("");

    try {
      const updatedToken =
        await customerApiRequest<CustomerToken>(
          `/queues/customer/tokens/${token.id}/cancel`,
          {
            method: "POST",
          },
        );

      setToken(updatedToken);
      await loadTicket();
    } catch (cancelError) {
      setError(
        cancelError instanceof Error
          ? cancelError.message
          : "Unable to cancel this ticket.",
      );
    } finally {
      setActionLoading(false);
    }
  }

  if (authStatus === "loading" || loading) {
    return <LoadingState />;
  }

  if (authStatus !== "authenticated" || !customer) {
    return <CustomerRequiredState />;
  }

  if (!token || !tracking) {
    return (
      <main className="flex min-h-screen items-center justify-center p-5">
        <section className="ql-card w-full max-w-md p-7 text-center">
          <Icon className="text-4xl text-danger">
            error_outline
          </Icon>

          <h1 className="mt-4 font-headline text-xl font-bold">
            Ticket unavailable
          </h1>

          <p className="mt-2 text-sm leading-6 text-muted">
            {error || "This ticket could not be found."}
          </p>

          <Link
            href="/customer/tickets"
            className="ql-button ql-button-primary mt-6 w-full"
          >
            Back to my tickets
          </Link>
        </section>
      </main>
    );
  }

  return (
    <main className="min-h-screen px-4 py-8 sm:px-6 sm:py-12">
      <div className="mx-auto max-w-2xl">
        <CustomerHeader
          customerName={customer.name}
          onLogout={logout}
        />

        <Link
          href="/customer/tickets"
          className="mb-5 inline-flex items-center gap-1 text-xs font-semibold text-muted transition-colors hover:text-foreground"
        >
          <Icon className="text-base">arrow_back</Icon>
          All tickets
        </Link>

        <section className="ql-card overflow-hidden">
          <div className="border-b border-border p-6 text-center sm:p-8">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted">
              Your queue ticket
            </span>

            <h1 className="mt-3 font-headline text-5xl font-bold tracking-tight tabular-nums">
              {formatTokenNumber(token.token_number)}
            </h1>

            <span
              className={`mt-4 inline-flex rounded-full px-3 py-1.5 text-xs font-semibold ${getStatusClass(
                token.status,
              )}`}
            >
              {getStatusLabel(token.status)}
            </span>

            <div className="mt-4 flex items-center justify-center gap-2 text-xs text-muted">
              <span
                className={`size-2 rounded-full ${
                  connected ? "bg-success" : "bg-warning"
                }`}
              />

              {connected
                ? "Live tracking connected"
                : "Automatic refresh enabled"}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-px bg-border sm:grid-cols-3">
            <div className="bg-surface p-5">
              <p className="text-xs text-muted">
                People ahead
              </p>

              <p className="mt-2 font-headline text-2xl font-bold tabular-nums">
                {tracking.people_ahead}
              </p>
            </div>

            <div className="bg-surface p-5">
              <p className="text-xs text-muted">
                Currently serving
              </p>

              <p className="mt-2 font-headline text-2xl font-bold tabular-nums">
                {tracking.currently_serving_token !== null
                  ? formatTokenNumber(
                      tracking.currently_serving_token,
                    )
                  : "—"}
              </p>
            </div>

            <div className="col-span-2 bg-surface p-5 sm:col-span-1">
              <p className="text-xs text-muted">
                Waiting in queue
              </p>

              <p className="mt-2 font-headline text-2xl font-bold tabular-nums">
                {tracking.waiting_count}
              </p>
            </div>
          </div>

          <div className="p-6 sm:p-8">
            <div className="rounded-xl bg-surface-muted p-5 text-center">
              <p className="text-xs font-semibold uppercase tracking-wider text-muted">
                Estimated waiting time
              </p>

              <p className="mt-3 font-headline text-3xl font-bold tabular-nums">
                {tracking.estimated_wait_minutes === null
                  ? "Calculating"
                  : tracking.estimated_wait_minutes === 0
                    ? "Your turn"
                    : `${tracking.estimated_wait_minutes} min`}
              </p>

              <p className="mt-2 text-xs leading-5 text-muted">
                {tracking.estimated_wait_minutes === null
                  ? "An estimate will appear when enough completed service history is available."
                  : "This is an estimate based on recent queue activity."}
              </p>
            </div>

            {error ? (
              <div
                role="alert"
                className="mt-5 rounded-lg border border-danger/20 bg-danger/10 p-3 text-sm text-danger"
              >
                {error}
              </div>
            ) : null}

            {token.status === "waiting" ? (
              <button
                type="button"
                onClick={() => void cancelTicket()}
                disabled={actionLoading}
                className="ql-button ql-button-danger mt-5 w-full"
              >
                {actionLoading
                  ? "Cancelling..."
                  : "Cancel my ticket"}
              </button>
            ) : null}

            {token.status === "serving" ? (
              <div className="mt-5 rounded-lg border border-success/20 bg-success/10 p-4 text-center text-sm font-semibold text-success">
                It is your turn. Please proceed to the service
                counter.
              </div>
            ) : null}

            {token.status === "completed" ? (
              <div className="mt-5 rounded-lg border border-primary/20 bg-primary/10 p-4 text-center text-sm font-semibold text-primary">
                Your service has been completed. Thank you!
              </div>
            ) : null}

            {token.status === "skipped" ? (
              <div className="mt-5 rounded-lg border border-border bg-surface-muted p-4 text-center text-sm text-muted">
                This ticket was marked as skipped by the business.
              </div>
            ) : null}

            {token.status === "cancelled" ? (
              <div className="mt-5 rounded-lg border border-danger/20 bg-danger/10 p-4 text-center text-sm text-danger">
                This ticket has been cancelled.
              </div>
            ) : null}

            <p className="mt-5 text-center text-xs text-muted">
              Ticket issued {formatDate(token.created_at)}
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
