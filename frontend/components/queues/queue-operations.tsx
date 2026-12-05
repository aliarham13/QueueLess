"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";

import {
  ApiError,
  apiRequest,
  getAccessToken,
} from "@/lib/api/client";

/* =========================================================
   TYPES
========================================================= */

type QueueStatus =
  | "scheduled"
  | "active"
  | "paused"
  | "completed"
  | "ended"
  | "cancelled";

type TokenStatus =
  | "waiting"
  | "serving"
  | "completed"
  | "skipped"
  | "cancelled";

interface QueueTemplate {
  id: string;
  business_id: string;
  schedule_id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  deactivated_at: string | null;
  revoked_at: string | null;
}

interface QueueSchedule {
  id: string;
  business_id: string;
  name: string;
  timezone: string;
  schedule_type: "recurring" | "one_time";
  is_active: boolean;
  revoked_at: string | null;
  one_time_starts_at: string | null;
}

interface QueueSession {
  id: string;
  business_id: string;
  schedule_id: string;
  session_date: string;
  starts_at: string;
  ends_at: string;
  status: QueueStatus;
  started_at: string | null;
  completed_at: string | null;
  ended_at: string | null;
  ended_reason: string | null;
}

interface SessionQueue {
  id: string;
  business_id: string;
  session_id: string;
  queue_template_id: string;
  name: string;
  description: string | null;
  starts_at: string;
  ends_at: string;
  status: QueueStatus;
  started_at: string | null;
  completed_at: string | null;
  ended_at: string | null;
  ended_reason: string | null;
}

interface QueueToken {
  id: string;
  session_queue_id: string;
  token_number: number;
  customer_name: string;
  customer_phone: string | null;
  status: TokenStatus;
  called_at: string | null;
  completed_at: string | null;
  created_at: string;
}

interface WalkInForm {
  customerName: string;
  customerPhone: string;
}

/* =========================================================
   CONSTANTS
========================================================= */

const inputClassName = "ql-input";

const terminalStatuses: QueueStatus[] = [
  "completed",
  "ended",
  "cancelled",
];

const tokenTerminalStatuses: TokenStatus[] = [
  "completed",
  "skipped",
  "cancelled",
];

/* =========================================================
   HELPERS
========================================================= */

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "Something went wrong. Please try again.";
}

function getDateInTimezone(timezone: string): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());

  const values = Object.fromEntries(
    parts.map((part) => [part.type, part.value]),
  );

  return `${values.year}-${values.month}-${values.day}`;
}

function formatDate(
  value: string,
  timezone: string,
): string {
  const date = new Date(`${value}T12:00:00`);

  return new Intl.DateTimeFormat("en-PK", {
    timeZone: timezone,
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(date);
}

function formatDateTime(
  value: string | null,
  timezone: string,
): string {
  if (!value) {
    return "—";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "—";
  }

  return new Intl.DateTimeFormat("en-PK", {
    timeZone: timezone,
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function formatTokenNumber(tokenNumber: number): string {
  return `#${tokenNumber}`;
}

function getQueueStatusLabel(status: QueueStatus): string {
  const labels: Record<QueueStatus, string> = {
    scheduled: "Scheduled",
    active: "Live",
    paused: "Paused",
    completed: "Completed",
    ended: "Ended",
    cancelled: "Cancelled",
  };

  return labels[status];
}

function getTokenStatusLabel(status: TokenStatus): string {
  const labels: Record<TokenStatus, string> = {
    waiting: "Waiting",
    serving: "Serving",
    completed: "Completed",
    skipped: "Skipped",
    cancelled: "Cancelled",
  };

  return labels[status];
}

function queueStatusClass(status: QueueStatus): string {
  const classes: Record<QueueStatus, string> = {
    scheduled: "bg-surface-muted text-muted",
    active: "bg-success/10 text-success",
    paused: "bg-warning/10 text-warning",
    completed: "bg-primary/10 text-primary",
    ended: "bg-danger/10 text-danger",
    cancelled: "bg-danger/10 text-danger",
  };

  return classes[status];
}

function tokenStatusClass(status: TokenStatus): string {
  const classes: Record<TokenStatus, string> = {
    waiting: "bg-warning/10 text-warning",
    serving: "bg-success/10 text-success",
    completed: "bg-primary/10 text-primary",
    skipped: "bg-surface-muted text-muted",
    cancelled: "bg-danger/10 text-danger",
  };

  return classes[status];
}

function isTerminalQueue(status: QueueStatus): boolean {
  return terminalStatuses.includes(status);
}

function getWebSocketUrl(path: string): string {
  const apiBase =
    process.env.NEXT_PUBLIC_API_BASE_URL ??
    "http://localhost:8000/api/v1";

  const websocketBase = apiBase
    .replace(/^https:/, "wss:")
    .replace(/^http:/, "ws:")
    .replace(/\/$/, "");

  return `${websocketBase}${path}`;
}

/* =========================================================
   SMALL UI COMPONENTS
========================================================= */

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

function StatusBadge({
  status,
}: {
  status: QueueStatus | TokenStatus;
}) {
  const queueStatuses: QueueStatus[] = [
    "scheduled",
    "active",
    "paused",
    "completed",
    "ended",
    "cancelled",
  ];

  const isQueueStatus = queueStatuses.includes(
    status as QueueStatus,
  );

  const label = isQueueStatus
    ? getQueueStatusLabel(status as QueueStatus)
    : getTokenStatusLabel(status as TokenStatus);

  const className = isQueueStatus
    ? queueStatusClass(status as QueueStatus)
    : tokenStatusClass(status as TokenStatus);

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ${className}`}
    >
      <span className="size-1.5 rounded-full bg-current" />
      {label}
    </span>
  );
}

function ErrorBanner({
  message,
  onDismiss,
}: {
  message: string;
  onDismiss: () => void;
}) {
  if (!message) {
    return null;
  }

  return (
    <div
      role="alert"
      className="flex items-start justify-between gap-3 rounded-lg border border-danger/20 bg-danger/10 px-4 py-3 text-sm text-danger"
    >
      <p className="leading-6">{message}</p>

      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss error"
        className="shrink-0"
      >
        <Icon className="text-lg">close</Icon>
      </button>
    </div>
  );
}

function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-5 py-12 text-center">
      <span className="mb-3 flex size-12 items-center justify-center rounded-full bg-surface-muted text-muted">
        <Icon className="text-2xl">confirmation_number</Icon>
      </span>

      <h3 className="font-semibold">{title}</h3>

      <p className="mt-1 max-w-sm text-sm leading-6 text-muted">
        {description}
      </p>
    </div>
  );
}

/* =========================================================
   MAIN COMPONENT
========================================================= */

export function QueueOperations({
  templateId,
}: {
  templateId: string;
}) {
  const [template, setTemplate] =
    useState<QueueTemplate | null>(null);

  const [schedule, setSchedule] =
    useState<QueueSchedule | null>(null);

  const [session, setSession] =
    useState<QueueSession | null>(null);

  const [sessionQueue, setSessionQueue] =
    useState<SessionQueue | null>(null);

  const [tokens, setTokens] = useState<QueueToken[]>([]);

  const [selectedDate, setSelectedDate] = useState("");

  const [loading, setLoading] = useState(true);
  const [sessionLoading, setSessionLoading] =
    useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const [error, setError] = useState("");
  const [actionLoading, setActionLoading] =
    useState<string | null>(null);

  const [walkInForm, setWalkInForm] =
    useState<WalkInForm>({
      customerName: "",
      customerPhone: "",
    });

  const [showWalkInForm, setShowWalkInForm] =
    useState(false);

  const [showEndDialog, setShowEndDialog] =
    useState(false);

  const [endReason, setEndReason] = useState("");

  const [tokenSearch, setTokenSearch] = useState("");

  const [connectionStatus, setConnectionStatus] =
    useState<"connecting" | "connected" | "disconnected">(
      "disconnected",
    );

  const requestVersionRef = useRef(0);
  const queueDataRequestRef = useRef(0);

  const activeSessionQueueIdRef = useRef<string | null>(
    null,
  );

  const websocketRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);

  /* -------------------------------------------------------
     Load current queue data
  ------------------------------------------------------- */

  const loadQueueData = useCallback(
    async (
      currentSessionQueueId: string,
      isRefresh = false,
    ) => {
      if (
        activeSessionQueueIdRef.current !==
        currentSessionQueueId
      ) {
        return;
      }

      const requestVersion = ++queueDataRequestRef.current;

      if (isRefresh) {
        setRefreshing(true);
      }

      try {
        const queue = await apiRequest<SessionQueue>(
          `/queues/session-queues/${currentSessionQueueId}`,
          { method: "GET" },
        );

        const [
          loadedTemplate,
          loadedSchedule,
          parentSession,
          queueTokens,
        ] = await Promise.all([
          apiRequest<QueueTemplate>(
            `/queues/templates/${templateId}`,
            { method: "GET" },
          ),
          apiRequest<QueueSchedule>(
            `/queues/schedules/${template?.schedule_id}`,
            { method: "GET" },
          ),
          apiRequest<QueueSession>(
            `/queues/sessions/${queue.session_id}`,
            { method: "GET" },
          ),
          apiRequest<QueueToken[]>(
            `/queues/session-queues/${currentSessionQueueId}/tokens`,
            { method: "GET" },
          ),
        ]);

        if (
          activeSessionQueueIdRef.current !==
            currentSessionQueueId ||
          requestVersion !== queueDataRequestRef.current
        ) {
          return;
        }

        setSessionQueue(queue);
        setTemplate(loadedTemplate);
        setSchedule(loadedSchedule);
        setSession(parentSession);

        setTokens(
          queueTokens.slice().sort((a, b) => {
            return a.token_number - b.token_number;
          }),
        );

        setError("");
      } catch (loadError) {
        if (
          activeSessionQueueIdRef.current ===
            currentSessionQueueId &&
          requestVersion === queueDataRequestRef.current
        ) {
          setError(errorMessage(loadError));
        }
      } finally {
        if (requestVersion === queueDataRequestRef.current) {
          setRefreshing(false);
        }
      }
    },
    [templateId, template?.schedule_id],
  );

  /* -------------------------------------------------------
     Load queue configuration
  ------------------------------------------------------- */

  useEffect(() => {
    let active = true;

    async function loadConfiguration() {
      setLoading(true);
      setError("");

      activeSessionQueueIdRef.current = null;
      queueDataRequestRef.current += 1;

      setTemplate(null);
      setSchedule(null);
      setSession(null);
      setSessionQueue(null);
      setTokens([]);

      try {
        const loadedTemplate =
          await apiRequest<QueueTemplate>(
            `/queues/templates/${templateId}`,
            { method: "GET" },
          );

        const loadedSchedule =
          await apiRequest<QueueSchedule>(
            `/queues/schedules/${loadedTemplate.schedule_id}`,
            { method: "GET" },
          );

        if (!active) {
          return;
        }

        setTemplate(loadedTemplate);
        setSchedule(loadedSchedule);

        setSelectedDate(
          getDateInTimezone(loadedSchedule.timezone),
        );
      } catch (loadError) {
        if (active) {
          setError(errorMessage(loadError));
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void loadConfiguration();

    return () => {
      active = false;
      activeSessionQueueIdRef.current = null;
      requestVersionRef.current += 1;
      queueDataRequestRef.current += 1;
    };
  }, [templateId]);

  /* -------------------------------------------------------
     Load existing session before generating a new one
  ------------------------------------------------------- */

  const loadSession = useCallback(async () => {
    if (!template || !schedule || !selectedDate) {
      return;
    }

    const requestVersion = ++requestVersionRef.current;

    activeSessionQueueIdRef.current = null;
    queueDataRequestRef.current += 1;

    setSessionLoading(true);
    setRefreshing(false);
    setError("");

    setSession(null);
    setSessionQueue(null);
    setTokens([]);

    try {
      /*
       * Always look for an existing session first.
       *
       * This is essential for deactivated and revoked queues:
       * their existing sessions remain accessible, but the
       * backend correctly refuses to generate new sessions.
       */
      const existingSessions =
        await apiRequest<QueueSession[]>(
          `/queues/sessions?schedule_id=${encodeURIComponent(schedule.id)}`,
          { method: "GET" },
        );

      if (requestVersion !== requestVersionRef.current) {
        return;
      }

      let selectedSession =
        existingSessions.find(
          (item) => item.session_date === selectedDate,
        ) ?? null;

      /*
       * Generate only when no session exists and both the
       * schedule and template are operational.
       */
      const canGenerateSession = Boolean(
        template.is_active &&
          !template.deactivated_at &&
          !template.revoked_at &&
          schedule.is_active &&
          !schedule.revoked_at,
      );

      if (!selectedSession && canGenerateSession) {
        try {
          selectedSession =
            await apiRequest<QueueSession>(
              `/queues/schedules/${schedule.id}/sessions/generate?session_date=${encodeURIComponent(selectedDate)}`,
              { method: "POST" },
            );
        } catch (generationError) {
          if (
            generationError instanceof ApiError &&
            generationError.status === 404
          ) {
            selectedSession = null;
          } else {
            throw generationError;
          }
        }
      }

      if (requestVersion !== requestVersionRef.current) {
        return;
      }

      if (!selectedSession) {
        setSession(null);
        setSessionQueue(null);
        setTokens([]);
        return;
      }

      setSession(selectedSession);

      const sessionQueues =
        await apiRequest<SessionQueue[]>(
          `/queues/sessions/${selectedSession.id}/queues`,
          { method: "GET" },
        );

      if (requestVersion !== requestVersionRef.current) {
        return;
      }

      const currentQueue = sessionQueues.find(
        (queue) =>
          queue.queue_template_id === template.id,
      );

      if (!currentQueue) {
        setSessionQueue(null);
        setTokens([]);
        return;
      }

      activeSessionQueueIdRef.current = currentQueue.id;
      setSessionQueue(currentQueue);

      const queueTokens =
        await apiRequest<QueueToken[]>(
          `/queues/session-queues/${currentQueue.id}/tokens`,
          { method: "GET" },
        );

      if (
        requestVersion !== requestVersionRef.current ||
        activeSessionQueueIdRef.current !== currentQueue.id
      ) {
        return;
      }

      setTokens(
        queueTokens.slice().sort((a, b) => {
          return a.token_number - b.token_number;
        }),
      );
    } catch (loadError) {
      if (requestVersion === requestVersionRef.current) {
        activeSessionQueueIdRef.current = null;
        setSession(null);
        setSessionQueue(null);
        setTokens([]);
        setError(errorMessage(loadError));
      }
    } finally {
      if (requestVersion === requestVersionRef.current) {
        setSessionLoading(false);
      }
    }
  }, [template, schedule, selectedDate]);

  useEffect(() => {
    void loadSession();
  }, [loadSession]);

  /* -------------------------------------------------------
     Refresh current session queue
  ------------------------------------------------------- */

  const refreshCurrentQueue = useCallback(async () => {
    if (!sessionQueue) {
      return;
    }

    await loadQueueData(sessionQueue.id, true);
  }, [sessionQueue, loadQueueData]);

  /* -------------------------------------------------------
     WebSocket connection
  ------------------------------------------------------- */

  useEffect(() => {
    if (
      !sessionQueue ||
      sessionQueue.status !== "active" ||
      session?.status !== "active" ||
      !template?.is_active ||
      !schedule?.is_active
    ) {
      setConnectionStatus("disconnected");
      return;
    }

    const sessionQueueId = sessionQueue.id;

    let active = true;
    let reconnectDelay = 2000;

    function connect() {
      if (!active) {
        return;
      }

      const accessToken = getAccessToken();

      if (!accessToken) {
        setConnectionStatus("disconnected");

        reconnectTimerRef.current = window.setTimeout(
          connect,
          reconnectDelay,
        );

        return;
      }

      setConnectionStatus("connecting");

      const websocket = new WebSocket(
        getWebSocketUrl(
          `/ws/business/session-queues/${sessionQueueId}`,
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
            setConnectionStatus("connected");
            reconnectDelay = 2000;
            return;
          }

          if (
            message.type === "queue.updated" ||
            message.type === "token.updated"
          ) {
            void loadQueueData(sessionQueueId);
          }
        } catch {
          // Ignore malformed WebSocket messages.
        }
      };

      websocket.onerror = () => {
        setConnectionStatus("disconnected");
      };

      websocket.onclose = () => {
        if (!active) {
          return;
        }

        setConnectionStatus("disconnected");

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
  }, [
    sessionQueue?.id,
    sessionQueue?.status,
    session?.status,
    template?.is_active,
    schedule?.is_active,
    loadQueueData,
  ]);

  /* -------------------------------------------------------
     Periodic refresh fallback
  ------------------------------------------------------- */

  useEffect(() => {
    if (
      !sessionQueue ||
      sessionQueue.status !== "active" ||
      session?.status !== "active"
    ) {
      return;
    }

    const sessionQueueId = sessionQueue.id;

    const interval = window.setInterval(() => {
      void loadQueueData(sessionQueueId);
    }, 15000);

    return () => {
      window.clearInterval(interval);
    };
  }, [
    sessionQueue?.id,
    sessionQueue?.status,
    session?.status,
    loadQueueData,
  ]);

  /* -------------------------------------------------------
     Queue lifecycle actions
  ------------------------------------------------------- */

  async function performQueueAction(
    action: "start" | "pause" | "resume" | "complete" | "cancel",
  ) {
    if (!sessionQueue || actionLoading) {
      return;
    }

    if (!canManageQueueLifecycle) {
      setError(
        "This queue is read-only. Its historical records are still available.",
      );
      return;
    }

    setActionLoading(action);
    setError("");

    try {
      if (action === "start" || action === "resume") {
        const currentSession =
          await apiRequest<QueueSession>(
            `/queues/sessions/${sessionQueue.session_id}`,
            { method: "GET" },
          );

        if (currentSession.status === "scheduled") {
          await apiRequest(
            `/queues/sessions/${currentSession.id}/start`,
            { method: "POST" },
          );
        } else if (currentSession.status === "paused") {
          await apiRequest(
            `/queues/sessions/${currentSession.id}/resume`,
            { method: "POST" },
          );
        } else if (currentSession.status !== "active") {
          throw new Error(
            "The parent session is closed. This queue is read-only.",
          );
        }
      }

      await apiRequest(
        `/queues/session-queues/${sessionQueue.id}/${action}`,
        { method: "POST" },
      );

      await loadQueueData(sessionQueue.id);
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setActionLoading(null);
    }
  }

  /* -------------------------------------------------------
     Parent session actions
  ------------------------------------------------------- */

  async function performParentSessionAction(
    action: "start" | "resume",
  ) {
    if (!session || !sessionQueue || actionLoading) {
      return;
    }

    if (!templateIsOperational) {
      setError(
        "This queue is deactivated or revoked. Historical records remain available, but live operations are disabled.",
      );
      return;
    }

    setActionLoading(`session-${action}`);
    setError("");

    try {
      await apiRequest(
        `/queues/sessions/${session.id}/${action}`,
        { method: "POST" },
      );

      await loadQueueData(sessionQueue.id);
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setActionLoading(null);
    }
  }

  /* -------------------------------------------------------
     End queue
  ------------------------------------------------------- */

  async function endQueue() {
    if (
      !sessionQueue ||
      actionLoading ||
      !endReason.trim()
    ) {
      return;
    }

    if (!canManageQueueLifecycle) {
      setError("This queue is read-only.");
      return;
    }

    setActionLoading("end");
    setError("");

    try {
      await apiRequest(
        `/queues/session-queues/${sessionQueue.id}/end`,
        {
          method: "POST",
          body: JSON.stringify({
            reason: endReason.trim(),
          }),
        },
      );

      setShowEndDialog(false);
      setEndReason("");

      await loadQueueData(sessionQueue.id);
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setActionLoading(null);
    }
  }

  /* -------------------------------------------------------
     Token creation
  ------------------------------------------------------- */

  async function handleWalkInSubmit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (!sessionQueue || actionLoading) {
      return;
    }

    if (!canManageTokens) {
      setError(
        "Tokens can only be managed while the queue and parent session are active.",
      );
      return;
    }

    const customerName = walkInForm.customerName.trim();

    if (!customerName) {
      setError("Enter the customer's name.");
      return;
    }

    setActionLoading("add-token");
    setError("");

    try {
      await apiRequest<QueueToken>(
        `/queues/session-queues/${sessionQueue.id}/tokens`,
        {
          method: "POST",
          body: JSON.stringify({
            customer_name: customerName,
            customer_phone:
              walkInForm.customerPhone.trim() || null,
          }),
        },
      );

      setWalkInForm({
        customerName: "",
        customerPhone: "",
      });

      setShowWalkInForm(false);

      await loadQueueData(sessionQueue.id);
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setActionLoading(null);
    }
  }

  /* -------------------------------------------------------
     Call next token
  ------------------------------------------------------- */

  async function callNextToken() {
    if (!sessionQueue || actionLoading) {
      return;
    }

    if (!canManageTokens) {
      setError(
        "Tokens can only be managed while the queue and parent session are active.",
      );
      return;
    }

    setActionLoading("call-next");
    setError("");

    try {
      await apiRequest<QueueToken>(
        `/queues/session-queues/${sessionQueue.id}/call-next`,
        { method: "POST" },
      );

      await loadQueueData(sessionQueue.id);
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setActionLoading(null);
    }
  }

  /* -------------------------------------------------------
     Token lifecycle actions
  ------------------------------------------------------- */

  async function performTokenAction(
    token: QueueToken,
    action: "complete" | "skip" | "cancel",
  ) {
    if (!sessionQueue || actionLoading) {
      return;
    }

    if (!canManageTokens) {
      setError(
        "Tokens can only be managed while the queue and parent session are active.",
      );
      return;
    }

    setActionLoading(`${action}-${token.id}`);
    setError("");

    try {
      await apiRequest(
        `/queues/session-queues/${sessionQueue.id}/tokens/${token.id}/${action}`,
        { method: "POST" },
      );

      await loadQueueData(sessionQueue.id);
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setActionLoading(null);
    }
  }

  /* -------------------------------------------------------
     Derived state
  ------------------------------------------------------- */

  const waitingTokens = tokens.filter(
    (token) => token.status === "waiting",
  );

  const servingToken =
    tokens.find((token) => token.status === "serving") ??
    null;

  const completedCount = tokens.filter(
    (token) => token.status === "completed",
  ).length;

  const terminalCount = tokens.filter((token) =>
    tokenTerminalStatuses.includes(token.status),
  ).length;

  const filteredTokens = tokens.filter((token) => {
    const search = tokenSearch.trim().toLowerCase();

    if (!search) {
      return true;
    }

    return (
      token.customer_name.toLowerCase().includes(search) ||
      String(token.token_number).includes(search) ||
      (token.customer_phone ?? "").includes(search)
    );
  });

  const templateIsOperational = Boolean(
    template &&
      template.is_active &&
      !template.deactivated_at &&
      !template.revoked_at &&
      schedule?.is_active &&
      !schedule.revoked_at,
  );

  const sessionIsTerminal = Boolean(
    session && isTerminalQueue(session.status),
  );

  const queueIsTerminal = Boolean(
    (sessionQueue && isTerminalQueue(sessionQueue.status)) ||
      sessionIsTerminal,
  );

  const canManageQueueLifecycle = Boolean(
    templateIsOperational &&
      session &&
      !sessionIsTerminal,
  );

  const canManageTokens = Boolean(
    sessionQueue?.status === "active" &&
      session?.status === "active" &&
      templateIsOperational,
  );

  const isHistoricalOnly = Boolean(
    template &&
      (!template.is_active ||
        template.deactivated_at ||
        template.revoked_at ||
        !schedule?.is_active ||
        schedule.revoked_at),
  );

  /* -------------------------------------------------------
     Loading state
  ------------------------------------------------------- */

  if (loading) {
    return (
      <main className="mx-auto w-full max-w-[1500px] space-y-6 p-4 sm:p-6 xl:p-8">
        <div className="h-8 w-56 animate-pulse rounded-lg bg-surface-muted" />
        <div className="h-32 animate-pulse rounded-xl bg-surface-muted" />
        <div className="h-72 animate-pulse rounded-xl bg-surface-muted" />
      </main>
    );
  }

  /* -------------------------------------------------------
     Main page
  ------------------------------------------------------- */

  return (
    <main className="mx-auto w-full max-w-[1500px] space-y-6 p-4 sm:p-6 xl:p-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
        <div className="min-w-0">
          <Link
            href="/queues"
            className="mb-3 inline-flex items-center gap-1 text-xs font-semibold text-muted transition-colors hover:text-foreground"
          >
            <Icon className="text-base">arrow_back</Icon>
            Back to queues
          </Link>

          <h1 className="font-headline text-2xl font-bold tracking-tight sm:text-3xl">
            {template?.name ?? "Queue operations"}
          </h1>

          <p className="mt-1 max-w-2xl text-sm leading-6 text-muted">
            Manage live activity or review historical customers and tokens.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {sessionQueue?.status === "active" &&
          session?.status === "active" ? (
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-2 text-xs font-semibold ${
                connectionStatus === "connected"
                  ? "bg-success/10 text-success"
                  : "bg-warning/10 text-warning"
              }`}
            >
              <span
                className={`size-1.5 rounded-full ${
                  connectionStatus === "connected"
                    ? "bg-success"
                    : "bg-warning"
                }`}
              />

              {connectionStatus === "connected"
                ? "Live updates connected"
                : connectionStatus === "connecting"
                  ? "Connecting..."
                  : "Refresh fallback active"}
            </span>
          ) : null}

          <button
            type="button"
            onClick={() => void refreshCurrentQueue()}
            disabled={refreshing || !sessionQueue}
            className="ql-button ql-button-secondary min-h-9 px-3 py-2 text-xs"
          >
            <Icon
              className={`text-base ${
                refreshing ? "animate-spin" : ""
              }`}
            >
              refresh
            </Icon>
            Refresh
          </button>
        </div>
      </div>

      <ErrorBanner
        message={error}
        onDismiss={() => setError("")}
      />

      {/* Date selection */}

      <section className="ql-card flex flex-col gap-4 p-4 sm:flex-row sm:items-end sm:justify-between sm:p-5">
        <div>
          <h2 className="font-semibold">
            Queue session
          </h2>

          <p className="mt-1 text-xs leading-5 text-muted">
            Select a date to view its session and token history.
            Existing sessions remain accessible after deactivation or revocation.
          </p>
        </div>

        <div className="flex flex-col gap-2 sm:min-w-64">
          <label
            htmlFor="session-date"
            className="text-xs font-semibold"
          >
            Session date
          </label>

          <input
            id="session-date"
            type="date"
            value={selectedDate}
            onChange={(event) =>
              setSelectedDate(event.target.value)
            }
            className={`${inputClassName} ql-date-control`}
          />
        </div>
      </section>

      {sessionLoading ? (
        <section className="ql-card space-y-4 p-5">
          <div className="h-5 w-48 animate-pulse rounded bg-surface-muted" />
          <div className="h-20 animate-pulse rounded-lg bg-surface-muted" />
          <div className="h-40 animate-pulse rounded-lg bg-surface-muted" />
        </section>
      ) : null}

      {!sessionLoading && !session ? (
        <section className="ql-card">
          <EmptyState
            title="No session found for this date"
            description={
              isHistoricalOnly
                ? "This queue is deactivated or revoked. No existing session was found for the selected date, and new sessions cannot be generated."
                : "There is no existing session for this date. If the date matches the operating schedule, a session will be generated automatically."
            }
          />

          {!isHistoricalOnly ? (
            <div className="flex justify-center pb-6">
              <button
                type="button"
                onClick={() => void loadSession()}
                className="ql-button ql-button-primary"
              >
                <Icon className="text-base">refresh</Icon>
                Try again
              </button>
            </div>
          ) : null}
        </section>
      ) : null}

      {!sessionLoading && session && !sessionQueue ? (
        <section className="ql-card">
          <EmptyState
            title="Queue not found in this session"
            description="The selected session exists, but it does not contain this queue. The queue may have been created after this session was generated."
          />
        </section>
      ) : null}

      {!sessionLoading && session && sessionQueue ? (
        <>
          {/* Queue overview */}

          <section className="ql-card space-y-5 p-4 sm:p-5">
            <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="font-headline text-lg font-bold">
                    {sessionQueue.name}
                  </h2>

                  <StatusBadge status={sessionQueue.status} />
                </div>

                <p className="mt-1 text-xs text-muted">
                  {formatDate(
                    selectedDate,
                    schedule?.timezone ?? "UTC",
                  )}
                  {" · "}
                  {formatDateTime(
                    sessionQueue.starts_at,
                    schedule?.timezone ?? "UTC",
                  )}
                  {" – "}
                  {formatDateTime(
                    sessionQueue.ends_at,
                    schedule?.timezone ?? "UTC",
                  )}
                </p>

                <p className="mt-1 text-xs text-muted">
                  Parent session: {session.status}
                </p>

                {sessionQueue.ended_reason ? (
                  <p className="mt-2 text-xs text-danger">
                    End reason: {sessionQueue.ended_reason}
                  </p>
                ) : null}
              </div>

              <div className="flex flex-wrap gap-2">
                {sessionQueue.status === "scheduled" ? (
                  <>
                    <button
                      type="button"
                      disabled={
                        Boolean(actionLoading) ||
                        !canManageQueueLifecycle
                      }
                      onClick={() =>
                        void performQueueAction("start")
                      }
                      className="ql-button ql-button-primary"
                    >
                      <Icon className="text-base">
                        play_arrow
                      </Icon>
                      Start queue
                    </button>

                    <button
                      type="button"
                      disabled={
                        Boolean(actionLoading) ||
                        !canManageQueueLifecycle
                      }
                      onClick={() =>
                        void performQueueAction("cancel")
                      }
                      className="ql-button ql-button-danger"
                    >
                      Cancel queue
                    </button>
                  </>
                ) : null}

                {sessionQueue.status === "active" ? (
                  <>
                    <button
                      type="button"
                      disabled={
                        Boolean(actionLoading) ||
                        !canManageQueueLifecycle ||
                        session.status !== "active"
                      }
                      onClick={() =>
                        void performQueueAction("pause")
                      }
                      className="ql-button ql-button-warning"
                    >
                      <Icon className="text-base">pause</Icon>
                      Pause
                    </button>

                    <button
                      type="button"
                      disabled={
                        Boolean(actionLoading) ||
                        !canManageQueueLifecycle ||
                        session.status !== "active"
                      }
                      onClick={() =>
                        void performQueueAction("complete")
                      }
                      className="ql-button ql-button-success"
                    >
                      <Icon className="text-base">
                        check_circle
                      </Icon>
                      Complete queue
                    </button>

                    <button
                      type="button"
                      disabled={
                        Boolean(actionLoading) ||
                        !canManageQueueLifecycle
                      }
                      onClick={() => setShowEndDialog(true)}
                      className="ql-button ql-button-danger"
                    >
                      <Icon className="text-base">stop</Icon>
                      End queue
                    </button>
                  </>
                ) : null}

                {sessionQueue.status === "paused" ? (
                  <>
                    <button
                      type="button"
                      disabled={
                        Boolean(actionLoading) ||
                        !canManageQueueLifecycle
                      }
                      onClick={() =>
                        void performQueueAction("resume")
                      }
                      className="ql-button ql-button-primary"
                    >
                      <Icon className="text-base">
                        play_arrow
                      </Icon>
                      Resume queue
                    </button>

                    <button
                      type="button"
                      disabled={
                        Boolean(actionLoading) ||
                        !canManageQueueLifecycle
                      }
                      onClick={() => setShowEndDialog(true)}
                      className="ql-button ql-button-danger"
                    >
                      <Icon className="text-base">stop</Icon>
                      End queue
                    </button>
                  </>
                ) : null}

                {sessionQueue.status === "active" &&
                session.status === "scheduled" ? (
                  <button
                    type="button"
                    disabled={
                      Boolean(actionLoading) ||
                      !canManageQueueLifecycle
                    }
                    onClick={() =>
                      void performParentSessionAction("start")
                    }
                    className="ql-button ql-button-primary"
                  >
                    <Icon className="text-base">play_arrow</Icon>
                    Start parent session
                  </button>
                ) : null}

                {sessionQueue.status === "active" &&
                session.status === "paused" ? (
                  <button
                    type="button"
                    disabled={
                      Boolean(actionLoading) ||
                      !canManageQueueLifecycle
                    }
                    onClick={() =>
                      void performParentSessionAction("resume")
                    }
                    className="ql-button ql-button-primary"
                  >
                    <Icon className="text-base">play_arrow</Icon>
                    Resume parent session
                  </button>
                ) : null}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <div className="rounded-lg bg-surface-muted p-4">
                <p className="text-xs text-muted">
                  Total tokens
                </p>

                <p className="mt-2 font-headline text-2xl font-bold tabular-nums">
                  {tokens.length}
                </p>
              </div>

              <div className="rounded-lg bg-surface-muted p-4">
                <p className="text-xs text-muted">
                  Waiting
                </p>

                <p className="mt-2 font-headline text-2xl font-bold tabular-nums">
                  {waitingTokens.length}
                </p>
              </div>

              <div className="rounded-lg bg-surface-muted p-4">
                <p className="text-xs text-muted">
                  Currently serving
                </p>

                <p className="mt-2 font-headline text-2xl font-bold tabular-nums">
                  {servingToken
                    ? formatTokenNumber(
                        servingToken.token_number,
                      )
                    : "—"}
                </p>
              </div>

              <div className="rounded-lg bg-surface-muted p-4">
                <p className="text-xs text-muted">
                  Completed
                </p>

                <p className="mt-2 font-headline text-2xl font-bold tabular-nums">
                  {completedCount}
                </p>
              </div>
            </div>

            {isHistoricalOnly ? (
              <div className="rounded-lg border border-warning/20 bg-warning/10 px-4 py-3 text-sm leading-6 text-warning">
                This queue is deactivated or revoked. Historical
                customer and token records are preserved and
                available below. Live operations are disabled.
              </div>
            ) : null}

            {session.status === "paused" && !queueIsTerminal ? (
              <div className="rounded-lg border border-warning/20 bg-warning/10 px-4 py-3 text-sm leading-6 text-warning">
                The parent session is paused. Resume the parent
                session before issuing or calling tokens.
              </div>
            ) : null}

            {sessionQueue.status === "paused" ? (
              <div className="rounded-lg border border-warning/20 bg-warning/10 px-4 py-3 text-sm leading-6 text-warning">
                This queue is paused. Existing tokens are
                preserved, but new tokens cannot be issued or
                called until it resumes.
              </div>
            ) : null}

            {queueIsTerminal ? (
              <div className="rounded-lg border border-border bg-surface-muted px-4 py-3 text-sm leading-6 text-muted">
                This queue session is closed and read-only.
                Historical customer and token records remain
                available.
              </div>
            ) : null}
          </section>

          {/* Current serving and actions */}

          <section className="grid gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(320px,0.8fr)]">
            <div className="ql-card p-5">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <h2 className="font-headline text-lg font-bold">
                    Currently serving
                  </h2>

                  <p className="mt-1 text-xs text-muted">
                    The customer currently being served.
                  </p>
                </div>

                <span className="rounded-full bg-success/10 px-2.5 py-1 text-[11px] font-semibold text-success">
                  {canManageTokens ? "Live counter" : "Read-only"}
                </span>
              </div>

              {servingToken ? (
                <div className="mt-5 rounded-xl border border-success/20 bg-success/5 p-5">
                  <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-muted">
                        Token number
                      </p>

                      <p className="mt-1 font-headline text-4xl font-bold tracking-tight">
                        {formatTokenNumber(
                          servingToken.token_number,
                        )}
                      </p>

                      <p className="mt-2 text-sm font-semibold">
                        {servingToken.customer_name}
                      </p>

                      {servingToken.customer_phone ? (
                        <p className="mt-1 text-xs text-muted">
                          {servingToken.customer_phone}
                        </p>
                      ) : null}

                      <p className="mt-2 text-xs text-muted">
                        Called at{" "}
                        {formatDateTime(
                          servingToken.called_at,
                          schedule?.timezone ?? "UTC",
                        )}
                      </p>
                    </div>

                    {canManageTokens ? (
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          disabled={Boolean(actionLoading)}
                          onClick={() =>
                            void performTokenAction(
                              servingToken,
                              "complete",
                            )
                          }
                          className="ql-button ql-button-success"
                        >
                          <Icon className="text-base">
                            check_circle
                          </Icon>
                          Complete
                        </button>

                        <button
                          type="button"
                          disabled={Boolean(actionLoading)}
                          onClick={() =>
                            void performTokenAction(
                              servingToken,
                              "skip",
                            )
                          }
                          className="ql-button ql-button-secondary"
                        >
                          <Icon className="text-base">
                            skip_next
                          </Icon>
                          Skip
                        </button>
                      </div>
                    ) : null}
                  </div>
                </div>
              ) : (
                <div className="mt-5 rounded-xl border border-dashed border-border">
                  <EmptyState
                    title="No customer is being served"
                    description="There is no serving token in this session."
                  />
                </div>
              )}

              {canManageTokens ? (
                <div className="mt-5 flex flex-col gap-2 sm:flex-row">
                  <button
                    type="button"
                    disabled={
                      waitingTokens.length === 0 ||
                      Boolean(actionLoading)
                    }
                    onClick={() => void callNextToken()}
                    className="ql-button ql-button-primary flex-1"
                  >
                    {actionLoading === "call-next" ? (
                      <Icon className="animate-spin text-base">
                        progress_activity
                      </Icon>
                    ) : (
                      <Icon className="text-base">
                        campaign
                      </Icon>
                    )}
                    Call next customer
                  </button>

                  <button
                    type="button"
                    disabled={Boolean(actionLoading)}
                    onClick={() =>
                      setShowWalkInForm((visible) => !visible)
                    }
                    className="ql-button ql-button-secondary flex-1"
                  >
                    <Icon className="text-base">person_add</Icon>
                    Add walk-in customer
                  </button>
                </div>
              ) : null}

              {showWalkInForm && canManageTokens ? (
                <form
                  onSubmit={handleWalkInSubmit}
                  className="mt-5 space-y-4 rounded-xl border border-border bg-surface-muted/50 p-4"
                >
                  <div className="flex items-center justify-between gap-3">
                    <h3 className="font-semibold">
                      New walk-in token
                    </h3>

                    <button
                      type="button"
                      onClick={() =>
                        setShowWalkInForm(false)
                      }
                      aria-label="Close form"
                    >
                      <Icon className="text-lg">close</Icon>
                    </button>
                  </div>

                  <div>
                    <label
                      htmlFor="walk-in-name"
                      className="mb-2 block text-xs font-semibold"
                    >
                      Customer name
                    </label>

                    <input
                      id="walk-in-name"
                      required
                      maxLength={150}
                      value={walkInForm.customerName}
                      onChange={(event) =>
                        setWalkInForm((current) => ({
                          ...current,
                          customerName: event.target.value,
                        }))
                      }
                      placeholder="Enter customer name"
                      className={inputClassName}
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="walk-in-phone"
                      className="mb-2 block text-xs font-semibold"
                    >
                      Phone number (optional)
                    </label>

                    <input
                      id="walk-in-phone"
                      maxLength={20}
                      value={walkInForm.customerPhone}
                      onChange={(event) =>
                        setWalkInForm((current) => ({
                          ...current,
                          customerPhone: event.target.value,
                        }))
                      }
                      placeholder="Enter phone number"
                      className={inputClassName}
                    />
                  </div>

                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        setShowWalkInForm(false)
                      }
                      className="ql-button ql-button-secondary"
                    >
                      Cancel
                    </button>

                    <button
                      type="submit"
                      disabled={actionLoading === "add-token"}
                      className="ql-button ql-button-primary"
                    >
                      {actionLoading === "add-token"
                        ? "Adding..."
                        : "Issue token"}
                    </button>
                  </div>
                </form>
              ) : null}
            </div>

            {/* Waiting list */}

            <div className="ql-card overflow-hidden">
              <div className="border-b border-border p-5">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <h2 className="font-headline text-lg font-bold">
                      Waiting list
                    </h2>

                    <p className="mt-1 text-xs text-muted">
                      Customers waiting to be called.
                    </p>
                  </div>

                  <span className="rounded-full bg-warning/10 px-3 py-1 text-xs font-bold text-warning">
                    {waitingTokens.length}
                  </span>
                </div>
              </div>

              {waitingTokens.length === 0 ? (
                <EmptyState
                  title="No waiting customers"
                  description="There are no waiting tokens in this session."
                />
              ) : (
                <div className="max-h-[430px] divide-y divide-border overflow-y-auto">
                  {waitingTokens.map((token, index) => (
                    <div
                      key={token.id}
                      className="flex items-center gap-3 px-5 py-4"
                    >
                      <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-surface-muted font-headline text-sm font-bold tabular-nums">
                        {formatTokenNumber(token.token_number)}
                      </span>

                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-semibold">
                          {token.customer_name}
                        </p>

                        <p className="mt-1 text-xs text-muted">
                          Position {index + 1}
                        </p>
                      </div>

                      {canManageTokens ? (
                        <button
                          type="button"
                          disabled={Boolean(actionLoading)}
                          onClick={() =>
                            void performTokenAction(
                              token,
                              "cancel",
                            )
                          }
                          aria-label={`Cancel token ${token.token_number}`}
                          className="rounded-lg p-2 text-muted transition-colors hover:bg-danger/10 hover:text-danger"
                        >
                          <Icon className="text-lg">close</Icon>
                        </button>
                      ) : null}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          {/* Token history */}

          <section className="ql-card overflow-hidden">
            <div className="flex flex-col gap-4 border-b border-border p-5 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="font-headline text-lg font-bold">
                  All tokens
                </h2>

                <p className="mt-1 text-xs text-muted">
                  Complete token history for this queue session.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <span className="text-xs text-muted">
                  {terminalCount} closed
                </span>

                <input
                  value={tokenSearch}
                  onChange={(event) =>
                    setTokenSearch(event.target.value)
                  }
                  placeholder="Search tokens..."
                  className={`${inputClassName} min-h-9 w-full sm:w-56`}
                />
              </div>
            </div>

            {filteredTokens.length === 0 ? (
              <EmptyState
                title="No tokens found"
                description={
                  tokens.length === 0
                    ? "There are no tokens in this session."
                    : "Try changing your search."
                }
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] text-left">
                  <thead className="bg-surface-muted/70 text-[11px] uppercase tracking-wider text-muted">
                    <tr>
                      <th className="px-5 py-3 font-semibold">
                        Token
                      </th>

                      <th className="px-4 py-3 font-semibold">
                        Customer
                      </th>

                      <th className="px-4 py-3 font-semibold">
                        Phone
                      </th>

                      <th className="px-4 py-3 font-semibold">
                        Issued
                      </th>

                      <th className="px-5 py-3 font-semibold">
                        Status
                      </th>
                    </tr>
                  </thead>

                  <tbody className="divide-y divide-border">
                    {filteredTokens.map((token) => (
                      <tr
                        key={token.id}
                        className="transition-colors hover:bg-surface-muted/40"
                      >
                        <td className="px-5 py-4 font-semibold tabular-nums">
                          {formatTokenNumber(token.token_number)}
                        </td>

                        <td className="px-4 py-4 text-sm font-medium">
                          {token.customer_name}
                        </td>

                        <td className="px-4 py-4 text-sm text-muted">
                          {token.customer_phone || "—"}
                        </td>

                        <td className="px-4 py-4 text-xs text-muted">
                          {formatDateTime(
                            token.created_at,
                            schedule?.timezone ?? "UTC",
                          )}
                        </td>

                        <td className="px-5 py-4">
                          <StatusBadge status={token.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      ) : null}

      {/* End queue dialog */}

      {showEndDialog && sessionQueue ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="end-queue-title"
            className="w-full max-w-md rounded-xl border border-border bg-surface p-5 shadow-2xl"
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2
                  id="end-queue-title"
                  className="font-headline text-lg font-bold"
                >
                  End this queue?
                </h2>

                <p className="mt-1 text-sm leading-6 text-muted">
                  This will close the live queue. Existing
                  customer and token records will be preserved.
                </p>
              </div>

              <button
                type="button"
                onClick={() => setShowEndDialog(false)}
                aria-label="Close dialog"
                className="rounded-lg p-1 text-muted hover:bg-surface-muted"
              >
                <Icon>close</Icon>
              </button>
            </div>

            <div className="mt-5">
              <label
                htmlFor="end-reason"
                className="mb-2 block text-xs font-semibold"
              >
                Reason for ending
              </label>

              <textarea
                id="end-reason"
                required
                rows={4}
                maxLength={2000}
                value={endReason}
                onChange={(event) =>
                  setEndReason(event.target.value)
                }
                placeholder="Explain why this queue is being ended..."
                className={`${inputClassName} min-h-24 resize-y`}
              />
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowEndDialog(false)}
                className="ql-button ql-button-secondary"
              >
                Keep queue open
              </button>

              <button
                type="button"
                disabled={
                  !endReason.trim() ||
                  actionLoading === "end" ||
                  !canManageQueueLifecycle
                }
                onClick={() => void endQueue()}
                className="ql-button ql-button-danger"
              >
                {actionLoading === "end"
                  ? "Ending..."
                  : "End queue"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </main>
  );
}