
"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { useRouter } from "next/navigation";

import {
  customerApiRequest,
  getCustomerWebSocketUrl,
  type CustomerMessageResponse,
  type CustomerToken,
  type PublicQueue,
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

function formatDateTime(value: string | null): string {
  if (!value) {
    return "Not scheduled";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Not scheduled";
  }

  return new Intl.DateTimeFormat("en-PK", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function getStatusLabel(status: PublicQueue["status"]): string {
  const labels: Record<PublicQueue["status"], string> = {
    scheduled: "Scheduled",
    active: "Accepting customers",
    paused: "Temporarily paused",
    completed: "Completed",
    ended: "Ended",
    cancelled: "Cancelled",
    unavailable: "Unavailable",
  };

  return labels[status];
}

function getStatusClass(status: PublicQueue["status"]): string {
  if (status === "active") {
    return "bg-success/10 text-success";
  }

  if (status === "paused") {
    return "bg-warning/10 text-warning";
  }

  if (
    status === "ended" ||
    status === "cancelled" ||
    status === "unavailable"
  ) {
    return "bg-danger/10 text-danger";
  }

  return "bg-primary/10 text-primary";
}

function getWebSocketStatus(
  connected: boolean,
  connecting: boolean,
): string {
  if (connected) {
    return "Live updates connected";
  }

  if (connecting) {
    return "Connecting to live updates";
  }

  return "Automatic refresh enabled";
}

export function PublicQueue({
  templateId,
}: {
  templateId: string;
}) {
  const router = useRouter();

  const {
    customer,
    status: authStatus,
    isAuthenticated,
  } = useCustomerAuth();

  const [queue, setQueue] = useState<PublicQueue | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [connected, setConnected] = useState(false);
  const [connecting, setConnecting] = useState(false);

  const [showVerificationForm, setShowVerificationForm] =
    useState(false);

  const [customerName, setCustomerName] = useState("");
  const [customerEmail, setCustomerEmail] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [joining, setJoining] = useState(false);

  const [notice, setNotice] = useState("");

  const websocketRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);

  const loadQueue = useCallback(async () => {
    try {
      const result = await customerApiRequest<PublicQueue>(
        `/queues/public/${templateId}`,
        {
          method: "GET",
          authenticated: false,
          retryOnUnauthorized: false,
        },
      );

      setQueue(result);
      setError("");
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : "Unable to load this queue.",
      );
    } finally {
      setLoading(false);
    }
  }, [templateId]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    let active = true;
    let reconnectDelay = 2000;

    function connect() {
      if (!active) {
        return;
      }

      setConnecting(true);

      const websocket = new WebSocket(
        getCustomerWebSocketUrl(
          `/ws/public/queues/${templateId}`,
        ),
      );

      websocketRef.current = websocket;

      websocket.onopen = () => {
        if (!active) {
          websocket.close();
          return;
        }

        setConnected(false);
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
            setConnecting(false);
            reconnectDelay = 2000;
            return;
          }

          if (message.type === "queue.updated") {
            void loadQueue();
          }
        } catch {
          // Ignore malformed WebSocket messages.
        }
      };

      websocket.onerror = () => {
        if (active) {
          setConnected(false);
          setConnecting(false);
        }
      };

      websocket.onclose = () => {
        if (!active) {
          return;
        }

        setConnected(false);
        setConnecting(false);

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
    };
  }, [templateId, loadQueue]);

  useEffect(() => {
    const interval = window.setInterval(() => {
      void loadQueue();
    }, 15000);

    return () => {
      window.clearInterval(interval);
    };
  }, [loadQueue]);

  async function joinQueue() {
    setJoining(true);
    setError("");
    setNotice("");

    try {
      const token = await customerApiRequest<CustomerToken>(
        `/queues/public/${templateId}/join`,
        {
          method: "POST",
        },
      );

      router.push(`/customer/tickets/${token.id}`);
    } catch (joinError) {
      setError(
        joinError instanceof Error
          ? joinError.message
          : "Unable to join this queue.",
      );

      await loadQueue();
    } finally {
      setJoining(false);
    }
  }

  async function requestVerification(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    setSubmitting(true);
    setError("");
    setNotice("");

    try {
      await customerApiRequest<CustomerMessageResponse>(
        "/customers/auth/email/request",
        {
          method: "POST",
          authenticated: false,
          retryOnUnauthorized: false,
          body: JSON.stringify({
            name: customerName.trim(),
            email: customerEmail.trim().toLowerCase(),
          }),
        },
      );

      sessionStorage.setItem(
        "queueless_pending_template_id",
        templateId,
      );

      router.push(
        `/customer/verification-sent?email=${encodeURIComponent(
          customerEmail.trim().toLowerCase(),
        )}&templateId=${encodeURIComponent(templateId)}`,
      );
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to request verification.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  function handleJoinClick() {
    setError("");
    setNotice("");

    if (authStatus === "loading") {
      setNotice("Checking your customer session. Please wait.");
      return;
    }

    if (isAuthenticated) {
      void joinQueue();
      return;
    }

    setShowVerificationForm(true);
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center p-6">
        <div className="flex items-center gap-3 text-sm text-muted">
          <span className="size-5 animate-spin rounded-full border-2 border-border border-t-primary" />
          Loading queue information...
        </div>
      </main>
    );
  }

  if (error && !queue) {
    return (
      <main className="flex min-h-screen items-center justify-center p-5">
        <section className="ql-card w-full max-w-md p-7 text-center">
          <Icon className="text-4xl text-danger">
            error_outline
          </Icon>

          <h1 className="mt-4 font-headline text-xl font-bold">
            Queue unavailable
          </h1>

          <p className="mt-2 text-sm leading-6 text-muted">
            {error}
          </p>

          <Link
            href="/"
            className="ql-button ql-button-primary mt-6"
          >
            Go to QueueLess
          </Link>
        </section>
      </main>
    );
  }

  if (!queue) {
    return null;
  }

  return (
    <main className="min-h-screen px-4 py-8 sm:px-6 sm:py-12">
      <div className="mx-auto max-w-2xl">
        <header className="mb-8 flex items-center justify-between gap-3">
          <Link href="/" className="flex items-center gap-2">
            <span className="flex size-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Icon className="text-xl">
                confirmation_number
              </Icon>
            </span>

            <span className="font-headline text-lg font-bold">
              QueueLess
            </span>
          </Link>

          {isAuthenticated ? (
            <Link
              href="/customer/tickets"
              className="ql-button ql-button-secondary min-h-9 px-3 py-2 text-xs"
            >
              My tickets
            </Link>
          ) : null}
        </header>

        <section className="ql-card overflow-hidden">
          <div className="border-b border-border p-6 sm:p-8">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="text-xs font-semibold uppercase tracking-wider text-muted">
                Public queue
              </span>

              <span
                className={`inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold ${getStatusClass(
                  queue.status,
                )}`}
              >
                <span className="size-1.5 rounded-full bg-current" />
                {getStatusLabel(queue.status)}
              </span>
            </div>

            <p className="mt-6 text-sm font-medium text-muted">
              {queue.business_name}
            </p>

            <h1 className="mt-2 font-headline text-3xl font-bold tracking-tight sm:text-4xl">
              {queue.queue_name}
            </h1>

            {queue.description ? (
              <p className="mt-3 max-w-xl text-sm leading-7 text-muted">
                {queue.description}
              </p>
            ) : null}

            <div className="mt-5 flex items-center gap-2 text-xs text-muted">
              <span
                className={`size-2 rounded-full ${
                  connected ? "bg-success" : "bg-warning"
                }`}
              />

              {getWebSocketStatus(connected, connecting)}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-px bg-border sm:grid-cols-3">
            <div className="bg-surface p-5">
              <p className="text-xs text-muted">
                Currently serving
              </p>

              <p className="mt-2 font-headline text-2xl font-bold tabular-nums">
                {queue.currently_serving_token !== null
                  ? `#${queue.currently_serving_token}`
                  : "—"}
              </p>
            </div>

            <div className="bg-surface p-5">
              <p className="text-xs text-muted">
                People waiting
              </p>

              <p className="mt-2 font-headline text-2xl font-bold tabular-nums">
                {queue.waiting_count}
              </p>
            </div>

            <div className="col-span-2 bg-surface p-5 sm:col-span-1">
              <p className="text-xs text-muted">
                Session date
              </p>

              <p className="mt-2 text-sm font-semibold">
                {queue.session_date
                  ? new Intl.DateTimeFormat("en-PK", {
                      dateStyle: "medium",
                    }).format(
                      new Date(
                        `${queue.session_date}T12:00:00`,
                      ),
                    )
                  : "Not scheduled"}
              </p>
            </div>
          </div>

          <div className="p-6 sm:p-8">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-lg bg-surface-muted p-4">
                <p className="text-xs text-muted">
                  Queue starts
                </p>

                <p className="mt-2 text-sm font-semibold">
                  {formatDateTime(queue.starts_at)}
                </p>
              </div>

              <div className="rounded-lg bg-surface-muted p-4">
                <p className="text-xs text-muted">
                  Queue ends
                </p>

                <p className="mt-2 text-sm font-semibold">
                  {formatDateTime(queue.ends_at)}
                </p>
              </div>
            </div>

            {queue.status === "paused" ? (
              <div className="mt-5 rounded-lg border border-warning/20 bg-warning/10 p-4 text-sm leading-6 text-warning">
                This queue is temporarily paused. Your existing
                ticket records remain safe, but new customers
                cannot join right now.
              </div>
            ) : null}

            {!queue.is_accepting_customers &&
            queue.status !== "paused" ? (
              <div className="mt-5 rounded-lg border border-border bg-surface-muted p-4 text-sm leading-6 text-muted">
                This queue is not accepting customers at the
                moment. Please check again when the queue becomes
                available.
              </div>
            ) : null}

            {error ? (
              <div
                role="alert"
                className="mt-5 rounded-lg border border-danger/20 bg-danger/10 p-3 text-sm text-danger"
              >
                {error}
              </div>
            ) : null}

            {notice ? (
              <p className="mt-4 text-sm text-muted">{notice}</p>
            ) : null}

            {queue.is_accepting_customers ? (
              <div className="mt-6">
                <button
                  type="button"
                  onClick={handleJoinClick}
                  disabled={
                    joining ||
                    submitting ||
                    authStatus === "loading"
                  }
                  className="ql-button ql-button-primary min-h-12 w-full text-sm"
                >
                  {joining ? (
                    <>
                      <span className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
                      Joining queue...
                    </>
                  ) : (
                    <>
                      <Icon className="text-lg">
                        confirmation_number
                      </Icon>
                      Join this queue
                    </>
                  )}
                </button>

                {showVerificationForm &&
                !isAuthenticated ? (
                  <form
                    onSubmit={requestVerification}
                    className="mt-5 space-y-4 rounded-xl border border-border bg-surface-muted/40 p-5"
                  >
                    <div>
                      <h2 className="font-headline text-lg font-bold">
                        Verify your email
                      </h2>

                      <p className="mt-1 text-sm leading-6 text-muted">
                        Enter your details. We'll send you a
                        secure verification link. You do not
                        need a password.
                      </p>
                    </div>

                    <div>
                      <label
                        htmlFor="customer-name"
                        className="mb-2 block text-xs font-semibold"
                      >
                        Your name
                      </label>

                      <input
                        id="customer-name"
                        required
                        maxLength={150}
                        autoComplete="name"
                        value={customerName}
                        onChange={(event) =>
                          setCustomerName(event.target.value)
                        }
                        placeholder="Enter your name"
                        className="ql-input"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="customer-email"
                        className="mb-2 block text-xs font-semibold"
                      >
                        Email address
                      </label>

                      <input
                        id="customer-email"
                        type="email"
                        required
                        maxLength={254}
                        autoComplete="email"
                        value={customerEmail}
                        onChange={(event) =>
                          setCustomerEmail(event.target.value)
                        }
                        placeholder="you@example.com"
                        className="ql-input"
                      />
                    </div>

                    <button
                      type="submit"
                      disabled={submitting}
                      className="ql-button ql-button-primary w-full"
                    >
                      {submitting
                        ? "Sending verification..."
                        : "Send verification link"}
                    </button>
                  </form>
                ) : null}
              </div>
            ) : null}

            <p className="mt-5 text-center text-xs leading-5 text-muted">
              Powered by QueueLess. No app installation or
              password required.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
