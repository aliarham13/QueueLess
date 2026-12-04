"use client";

import { useRouter } from "next/navigation";
import {
  useCallback,
  useEffect,
  useState,
} from "react";

import { ApiError, apiRequest } from "@/lib/api/client";

interface Business {
  id: string;
  name: string;
  category: string;
}

interface QueueSchedule {
  id: string;
  name: string;
  timezone: string;
  is_active: boolean;
  revoked_at: string | null;
}

interface QueueTemplate {
  id: string;
  schedule_id: string;
  name: string;
  is_active: boolean;
  deactivated_at: string | null;
  revoked_at: string | null;
}

interface QueueSession {
  id: string;
  schedule_id: string;
  session_date: string;
  starts_at: string;
  ends_at: string;
  status: string;
}

interface SessionQueue {
  id: string;
  session_id: string;
  queue_template_id: string;
  name: string;
  starts_at: string;
  ends_at: string;
  status: string;
}

interface QueueToken {
  id: string;
  session_queue_id: string;
  token_number: number;
  customer_name: string;
  status: string;
  created_at: string;
}

interface AuditLog {
  id: string;
  actor_type: string;
  action: string;
  entity_type: string;
  details: Record<string, unknown>;
  created_at: string;
}

interface QueueOverviewItem {
  id: string;
  name: string;
  scheduleName: string;
  startsAt: string;
  endsAt: string;
  status: string;
  servingToken: number | null;
  waitingCount: number;
}

interface DashboardData {
  business: Business;
  totalQueues: number;
  activeQueues: number;
  pausedQueues: number;
  waitingCustomers: number;
  currentlyServing: {
    tokenNumber: number;
    queueName: string;
  } | null;
  queues: QueueOverviewItem[];
  activity: AuditLog[];
}

function dateInTimezone(
  date: Date,
  timezone: string,
): string {
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: timezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(date);

    const values = Object.fromEntries(
      parts.map((part) => [part.type, part.value]),
    );

    return `${values.year}-${values.month}-${values.day}`;
  } catch {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");

    return `${year}-${month}-${day}`;
  }
}

function formatTokenNumber(
  tokenNumber: number | null,
): string {
  if (tokenNumber === null) {
    return "—";
  }

  return String(tokenNumber).padStart(3, "0");
}

function formatTime(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "—";
  }

  return date.toLocaleTimeString("en-PK", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatActivityTime(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "";
  }

  return date.toLocaleString("en-PK", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function readableLabel(value: string): string {
  return value
    .replaceAll("_", " ")
    .replaceAll(".", " ")
    .trim()
    .replace(/\s+/g, " ")
    .replace(/\b\w/g, (character) =>
      character.toUpperCase(),
    );
}

function getStatusStyles(status: string): string {
  switch (status) {
    case "active":
      return "bg-success/10 text-success";

    case "paused":
      return "bg-warning/10 text-warning";

    case "scheduled":
      return "bg-primary/10 text-primary";

    case "completed":
      return "bg-secondary/10 text-secondary";

    default:
      return "bg-surface-muted text-muted";
  }
}

async function loadDashboardData(): Promise<DashboardData> {
  const [business, schedules, sessions] = await Promise.all([
    apiRequest<Business>(
      "/businesses/me",
      { method: "GET" },
    ),

    apiRequest<QueueSchedule[]>(
      "/queues/schedules",
      { method: "GET" },
    ),

    apiRequest<QueueSession[]>(
      "/queues/sessions",
      { method: "GET" },
    ),
  ]);

  const templatesBySchedule = await Promise.all(
    schedules.map(async (schedule) => {
      const templates = await apiRequest<QueueTemplate[]>(
        `/queues/schedules/${schedule.id}/templates`,
        { method: "GET" },
      );

      return [schedule.id, templates] as const;
    }),
  );

  const allTemplates = templatesBySchedule.flatMap(
    ([, templates]) => templates,
  );

  const schedulesById = new Map(
    schedules.map((schedule) => [
      schedule.id,
      schedule,
    ]),
  );

  const now = new Date();

  const currentSessions = sessions.filter((session) => {
    const schedule = schedulesById.get(
      session.schedule_id,
    );

    const timezone =
      schedule?.timezone ?? "Asia/Karachi";

    const today = dateInTimezone(now, timezone);

    return (
      session.session_date === today &&
      ["scheduled", "active", "paused"].includes(
        session.status,
      )
    );
  });

  const sessionQueueGroups = await Promise.all(
    currentSessions.map(async (session) => {
      const queues = await apiRequest<SessionQueue[]>(
        `/queues/sessions/${session.id}/queues`,
        { method: "GET" },
      );

      return {
        session,
        queues,
      };
    }),
  );

  const currentQueues = sessionQueueGroups.flatMap(
    ({ session, queues }) =>
      queues.map((queue) => ({
        queue,
        session,
        schedule: schedulesById.get(
          session.schedule_id,
        ),
      })),
  );

  const tokenGroups = await Promise.all(
    currentQueues.map(async ({ queue }) => {
      const tokens = await apiRequest<QueueToken[]>(
        `/queues/session-queues/${queue.id}/tokens`,
        { method: "GET" },
      );

      return [queue.id, tokens] as const;
    }),
  );

  const tokensByQueue = new Map<string, QueueToken[]>(
    tokenGroups,
  );

  const queueOverview: QueueOverviewItem[] =
    currentQueues.map(({ queue, schedule }) => {
      const tokens =
        tokensByQueue.get(queue.id) ?? [];

      const servingToken = tokens.find(
        (token) => token.status === "serving",
      );

      return {
        id: queue.id,
        name: queue.name,
        scheduleName: schedule?.name ?? "",
        startsAt: queue.starts_at,
        endsAt: queue.ends_at,
        status: queue.status,
        servingToken:
          servingToken?.token_number ?? null,
        waitingCount: tokens.filter(
          (token) => token.status === "waiting",
        ).length,
      };
    });

  const allCurrentTokens = tokenGroups.flatMap(
    ([, tokens]) => tokens,
  );

  const firstServingQueue = currentQueues.find(
    ({ queue }) =>
      (tokensByQueue.get(queue.id) ?? []).some(
        (token) => token.status === "serving",
      ),
  );

  const servingToken = firstServingQueue
    ? (
        tokensByQueue.get(firstServingQueue.queue.id) ?? []
      ).find((token) => token.status === "serving")
    : undefined;

  let activity: AuditLog[] = [];

  try {
    const auditResponse = await apiRequest<{
      items: AuditLog[];
      total: number;
      limit: number;
      offset: number;
    }>("/audit-logs/?limit=5&offset=0", {
      method: "GET",
    });

    activity = auditResponse.items;
  } catch {
    activity = [];
  }

  return {
    business,

    totalQueues: allTemplates.filter(
      (template) => !template.revoked_at,
    ).length,

    activeQueues: currentQueues.filter(
      ({ queue }) => queue.status === "active",
    ).length,

    pausedQueues: currentQueues.filter(
      ({ queue }) => queue.status === "paused",
    ).length,

    waitingCustomers: allCurrentTokens.filter(
      (token) => token.status === "waiting",
    ).length,

    currentlyServing:
      servingToken && firstServingQueue
        ? {
            tokenNumber: servingToken.token_number,
            queueName: firstServingQueue.queue.name,
          }
        : null,

    queues: queueOverview,
    activity,
  };
}

function MetricCard({
  label,
  value,
  icon,
  tone = "default",
  description,
}: {
  label: string;
  value: string | number;
  icon: string;
  tone?: "default" | "primary" | "success" | "warning";
  description?: string;
}) {
  const iconTone = {
    default: "text-muted",
    primary: "text-primary",
    success: "text-success",
    warning: "text-warning",
  }[tone];

  return (
    <article className="flex min-h-36 flex-col justify-between gap-4 rounded-xl border border-border bg-surface p-4 sm:p-5">
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs font-semibold text-muted sm:text-sm">
          {label}
        </p>

        <span
          className={`material-symbols-outlined text-xl ${iconTone}`}
          aria-hidden="true"
        >
          {icon}
        </span>
      </div>

      <div>
        <p className="font-headline text-3xl font-bold tabular-nums tracking-tight sm:text-4xl">
          {value}
        </p>

        {description ? (
          <p className="mt-1 truncate text-xs text-muted">
            {description}
          </p>
        ) : null}
      </div>
    </article>
  );
}

function DashboardSkeleton() {
  return (
    <main className="mx-auto flex w-full max-w-[1600px] flex-col gap-6 p-4 sm:p-6 xl:p-8">
      <div className="h-20 animate-pulse rounded-xl bg-surface-muted" />

      <div className="grid grid-cols-2 gap-3 xl:grid-cols-5">
        {Array.from({ length: 5 }, (_, index) => (
          <div
            key={index}
            className="h-36 animate-pulse rounded-xl bg-surface-muted"
          />
        ))}
      </div>

      <div className="grid gap-6 xl:grid-cols-12">
        <div className="h-80 animate-pulse rounded-xl bg-surface-muted xl:col-span-8" />
        <div className="h-80 animate-pulse rounded-xl bg-surface-muted xl:col-span-4" />
      </div>
    </main>
  );
}

export default function DashboardPage() {
  const router = useRouter();

  const [data, setData] = useState<DashboardData | null>(
    null,
  );

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(
    async (isRefresh = false) => {
      if (isRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      setError("");

      try {
        const result = await loadDashboardData();
        setData(result);
      } catch (loadError) {
        if (
          loadError instanceof ApiError &&
          loadError.status === 404
        ) {
          router.replace("/onboarding");
          return;
        }

        setError(
          loadError instanceof ApiError
            ? loadError.message
            : "We couldn't load your dashboard. Please try again.",
        );
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [router],
  );

  useEffect(() => {
    void load();
  }, [load]);

  if (loading && !data) {
    return <DashboardSkeleton />;
  }

  if (error && !data) {
    return (
      <main className="mx-auto flex w-full max-w-3xl flex-1 items-center justify-center p-6">
        <section className="w-full rounded-xl border border-border bg-surface p-8 text-center">
          <span
            className="material-symbols-outlined text-4xl text-danger"
            aria-hidden="true"
          >
            error_outline
          </span>

          <h2 className="mt-4 font-headline text-xl font-semibold">
            Dashboard unavailable
          </h2>

          <p className="mt-2 text-sm leading-6 text-muted">
            {error}
          </p>

          <button
            type="button"
            onClick={() => void load()}
            className="mt-6 inline-flex items-center justify-center rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground transition hover:opacity-90"
          >
            Try again
          </button>
        </section>
      </main>
    );
  }

  if (!data) {
    return null;
  }

  const todayLabel = new Date().toLocaleDateString(
    "en-PK",
    {
      weekday: "long",
      day: "numeric",
      month: "long",
      year: "numeric",
    },
  );

  return (
    <main className="mx-auto flex w-full max-w-[1600px] flex-col gap-6 p-4 sm:p-6 xl:p-8">
      <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-muted">
            {todayLabel}
          </p>

          <h2 className="mt-2 truncate font-headline text-2xl font-bold tracking-tight sm:text-3xl">
            {data.business.name}
          </h2>

          <p className="mt-1 text-sm text-muted">
            {data.business.category} · Your queue activity at a glance
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled
            title="Walk-in token management is coming in the next implementation phase."
            className="inline-flex cursor-not-allowed items-center justify-center gap-2 rounded-lg border border-border bg-surface px-3.5 py-2.5 text-sm font-semibold text-muted opacity-65"
          >
            <span
              className="material-symbols-outlined text-lg"
              aria-hidden="true"
            >
              person_add
            </span>

            Issue walk-in token
          </button>

          <button
            type="button"
            disabled
            title="Queue creation is coming in the next implementation phase."
            className="inline-flex cursor-not-allowed items-center justify-center gap-2 rounded-lg bg-primary px-3.5 py-2.5 text-sm font-semibold text-primary-foreground opacity-65"
          >
            <span
              className="material-symbols-outlined text-lg"
              aria-hidden="true"
            >
              add
            </span>

            Create queue
          </button>
        </div>
      </section>

      {error ? (
        <div
          role="alert"
          className="rounded-lg border border-warning/30 bg-warning/10 px-4 py-3 text-sm text-warning"
        >
          Dashboard data may be out of date. {error}
        </div>
      ) : null}

      <section
        aria-label="Queue statistics"
        className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5 xl:gap-4"
      >
        <MetricCard
          label="Total queues"
          value={data.totalQueues}
          icon="layers"
        />

        <MetricCard
          label="Active queues"
          value={data.activeQueues}
          icon="check_circle"
          tone="success"
        />

        <MetricCard
          label="Paused queues"
          value={data.pausedQueues}
          icon="pause_circle"
          tone="warning"
        />

        <MetricCard
          label="Waiting customers"
          value={data.waitingCustomers}
          icon="groups"
        />

        <MetricCard
          label="Currently serving"
          value={
            data.currentlyServing
              ? formatTokenNumber(
                  data.currentlyServing.tokenNumber,
                )
              : "—"
          }
          icon="support_agent"
          tone="primary"
          description={
            data.currentlyServing?.queueName ??
            "No token being served"
          }
        />
      </section>

      <section className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12">
        <div className="flex min-w-0 flex-col gap-3 xl:col-span-8">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h3 className="font-headline text-lg font-semibold">
                Queue status overview
              </h3>

              <p className="mt-1 text-xs text-muted">
                Today's scheduled and active queues
              </p>
            </div>

            <button
              type="button"
              onClick={() => void load(true)}
              disabled={refreshing}
              className="inline-flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold text-primary transition hover:bg-primary/10 disabled:opacity-60"
            >
              <span
                className={`material-symbols-outlined text-base ${
                  refreshing ? "animate-spin" : ""
                }`}
                aria-hidden="true"
              >
                refresh
              </span>

              Refresh
            </button>
          </div>

          <div className="overflow-hidden rounded-xl border border-border bg-surface">
            {data.queues.length === 0 ? (
              <div className="flex min-h-64 flex-col items-center justify-center px-6 py-10 text-center">
                <span className="flex size-12 items-center justify-center rounded-full bg-surface-muted text-muted">
                  <span
                    className="material-symbols-outlined text-2xl"
                    aria-hidden="true"
                  >
                    event_available
                  </span>
                </span>

                <h4 className="mt-4 font-headline text-base font-semibold">
                  No queues scheduled for today
                </h4>

                <p className="mt-2 max-w-sm text-sm leading-6 text-muted">
                  Your queues will appear here when a schedule has a session for today. You can review your queue setup in the next section of the workspace.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] border-collapse text-left">
                  <thead className="border-b border-border bg-surface-muted">
                    <tr>
                      <th className="px-5 py-3 text-[11px] font-bold uppercase tracking-wide text-muted">
                        Queue
                      </th>

                      <th className="px-4 py-3 text-[11px] font-bold uppercase tracking-wide text-muted">
                        Status
                      </th>

                      <th className="px-4 py-3 text-[11px] font-bold uppercase tracking-wide text-muted">
                        Serving
                      </th>

                      <th className="px-4 py-3 text-[11px] font-bold uppercase tracking-wide text-muted">
                        Waiting
                      </th>

                      <th className="px-5 py-3 text-right text-[11px] font-bold uppercase tracking-wide text-muted">
                        Hours
                      </th>
                    </tr>
                  </thead>

                  <tbody className="divide-y divide-border">
                    {data.queues.map((queue) => (
                      <tr
                        key={queue.id}
                        className="transition-colors hover:bg-surface-muted/60"
                      >
                        <td className="px-5 py-4">
                          <p className="text-sm font-semibold">
                            {queue.name}
                          </p>

                          <p className="mt-1 text-xs text-muted">
                            {queue.scheduleName ||
                              "Queue schedule"}
                          </p>
                        </td>

                        <td className="px-4 py-4">
                          <span
                            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ${getStatusStyles(
                              queue.status,
                            )}`}
                          >
                            <span className="size-1.5 rounded-full bg-current" />

                            {readableLabel(queue.status)}
                          </span>
                        </td>

                        <td className="px-4 py-4 font-mono text-sm font-semibold tabular-nums text-primary">
                          {formatTokenNumber(
                            queue.servingToken,
                          )}
                        </td>

                        <td className="px-4 py-4 font-mono text-sm tabular-nums">
                          {queue.waitingCount}
                        </td>

                        <td className="px-5 py-4 text-right text-xs text-muted">
                          {formatTime(queue.startsAt)} –{" "}
                          {formatTime(queue.endsAt)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        <div className="flex min-w-0 flex-col gap-3 xl:col-span-4">
          <div>
            <h3 className="font-headline text-lg font-semibold">
              Recent activity
            </h3>

            <p className="mt-1 text-xs text-muted">
              Latest recorded business events
            </p>
          </div>

          <div className="overflow-hidden rounded-xl border border-border bg-surface">
            {data.activity.length === 0 ? (
              <div className="flex min-h-64 flex-col items-center justify-center px-6 py-10 text-center">
                <span
                  className="material-symbols-outlined text-3xl text-muted"
                  aria-hidden="true"
                >
                  history
                </span>

                <p className="mt-3 text-sm font-semibold">
                  No recent activity
                </p>

                <p className="mt-1 text-xs leading-5 text-muted">
                  Queue and token events will appear here as your business starts operating.
                </p>
              </div>
            ) : (
              <ul className="divide-y divide-border">
                {data.activity.map((item) => (
                  <li
                    key={item.id}
                    className="flex gap-3 px-4 py-4"
                  >
                    <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                      <span
                        className="material-symbols-outlined text-lg"
                        aria-hidden="true"
                      >
                        {item.entity_type
                          .toLowerCase()
                          .includes("token")
                          ? "confirmation_number"
                          : item.entity_type
                                .toLowerCase()
                                .includes("queue")
                            ? "view_list"
                            : "history"}
                      </span>
                    </span>

                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium leading-5">
                        {readableLabel(item.action)}
                      </p>

                      <p className="mt-1 text-xs text-muted">
                        {readableLabel(item.entity_type)} ·{" "}
                        {readableLabel(item.actor_type)}
                      </p>

                      <p className="mt-1 font-mono text-[10px] text-muted-subtle">
                        {formatActivityTime(item.created_at)}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </section>

      {data.totalQueues === 0 ? (
        <section className="rounded-xl border border-dashed border-border bg-surface p-6 sm:p-8">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="max-w-2xl">
              <p className="text-xs font-bold uppercase tracking-[0.12em] text-primary">
                Get started
              </p>

              <h3 className="mt-2 font-headline text-lg font-semibold">
                Your business workspace is ready
              </h3>

              <p className="mt-2 text-sm leading-6 text-muted">
                You have completed your business profile. Queue setup is the next step, where you'll create schedules and add the queues your customers can join.
              </p>
            </div>

            <span className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs font-semibold text-muted">
              <span
                className="material-symbols-outlined text-base"
                aria-hidden="true"
              >
                construction
              </span>

              Queue setup coming next
            </span>
          </div>
        </section>
      ) : null}

      <footer className="flex flex-col gap-2 border-t border-border pt-4 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
        <p>QueueLess · Less waiting. Better experiences.</p>

        <p>
          Dashboard data is loaded from your business workspace.
        </p>
      </footer>
    </main>
  );
}