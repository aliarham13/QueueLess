"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  useCallback,
  useEffect,
  useState,
  type FormEvent,
} from "react";

import {
  ApiError,
  apiRequest,
} from "@/lib/api/client";

/* =========================================================
   TYPES
========================================================= */

interface QueueSchedule {
  id: string;
  business_id: string;
  name: string;
  schedule_type: "recurring" | "one_time";
  timezone: string;
  effective_from: string | null;
  effective_until: string | null;
  days_of_week: number[] | null;
  start_time: string | null;
  end_time: string | null;
  one_time_starts_at: string | null;
  one_time_ends_at: string | null;
  is_active: boolean;
  revoked_at: string | null;
  created_at: string;
  updated_at: string;
}

interface QueueTemplate {
  id: string;
  business_id: string;
  schedule_id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  deactivated_at: string | null;
  revoked_at: string | null;
  created_at: string;
  updated_at: string;
}

interface QueueEntry {
  template: QueueTemplate;
  schedule: QueueSchedule;
  status: "active" | "deactivated" | "revoked";
}

type QueueFilter =
  | "all"
  | "active"
  | "deactivated"
  | "revoked";

type ScheduleType = "recurring" | "one_time";

interface QueueFormState {
  name: string;
  description: string;
  scheduleType: ScheduleType;
  timezone: string;
  effectiveFrom: string;
  effectiveUntil: string;
  daysOfWeek: number[];
  startTime: string;
  endTime: string;
  oneTimeStartsAt: string;
  oneTimeEndsAt: string;
}

/* =========================================================
   CONSTANTS
========================================================= */

const inputClassName = "ql-input";

const labelClassName =
  "mb-2 block text-xs font-semibold text-foreground";

const dayOptions = [
  { value: 0, label: "Mon", fullLabel: "Monday" },
  { value: 1, label: "Tue", fullLabel: "Tuesday" },
  { value: 2, label: "Wed", fullLabel: "Wednesday" },
  { value: 3, label: "Thu", fullLabel: "Thursday" },
  { value: 4, label: "Fri", fullLabel: "Friday" },
  { value: 5, label: "Sat", fullLabel: "Saturday" },
  { value: 6, label: "Sun", fullLabel: "Sunday" },
];

const fallbackTimezones = [
  "Africa/Cairo",
  "Africa/Johannesburg",
  "America/Anchorage",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "America/New_York",
  "America/Sao_Paulo",
  "Asia/Dhaka",
  "Asia/Dubai",
  "Asia/Hong_Kong",
  "Asia/Karachi",
  "Asia/Kolkata",
  "Asia/Riyadh",
  "Asia/Singapore",
  "Asia/Tokyo",
  "Australia/Melbourne",
  "Australia/Sydney",
  "Europe/Berlin",
  "Europe/Istanbul",
  "Europe/London",
  "Europe/Paris",
  "Pacific/Auckland",
  "UTC",
];

type IntlWithTimezones = typeof Intl & {
  supportedValuesOf?: (
    key: "timeZone",
  ) => string[];
};

function getSupportedTimezones(): string[] {
  const intl = Intl as IntlWithTimezones;

  const zones =
    intl.supportedValuesOf?.("timeZone") ??
    fallbackTimezones;

  const currentTimezone =
    Intl.DateTimeFormat().resolvedOptions().timeZone;

  return Array.from(
    new Set([
      ...zones,
      "UTC",
      currentTimezone,
    ]),
  ).sort((a, b) => a.localeCompare(b));
}

const supportedTimezones = getSupportedTimezones();

const timezoneGroups = supportedTimezones.reduce<
  Record<string, string[]>
>((groups, timezone) => {
  const region = timezone.includes("/")
    ? timezone.split("/")[0]
    : "Other";

  if (!groups[region]) {
    groups[region] = [];
  }

  groups[region].push(timezone);

  return groups;
}, {});

const timezoneRegions = Object.keys(timezoneGroups).sort(
  (a, b) => {
    if (a === "Other") return 1;
    if (b === "Other") return -1;

    return a.localeCompare(b);
  },
);

/* =========================================================
   GENERAL HELPERS
========================================================= */

function getLocalDate(): string {
  const now = new Date();

  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");

  return `${year}-${month}-${day}`;
}

function getLocalTimezone(): string {
  return (
    Intl.DateTimeFormat().resolvedOptions().timeZone ||
    "Asia/Karachi"
  );
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "Something went wrong. Please try again.";
}

function readableLabel(value: string): string {
  return value
    .replace(/_/g, " ")
    .trim()
    .replace(/\s+/g, " ")
    .replace(/\b\w/g, (character) =>
      character.toUpperCase(),
    );
}

function getQueueStatus(
  template: QueueTemplate,
  schedule: QueueSchedule,
): QueueEntry["status"] {
  if (template.revoked_at || schedule.revoked_at) {
    return "revoked";
  }

  if (!template.is_active || !schedule.is_active) {
    return "deactivated";
  }

  return "active";
}

function statusLabel(
  status: QueueEntry["status"],
): string {
  if (status === "deactivated") {
    return "Deactivated";
  }

  return status.charAt(0).toUpperCase() + status.slice(1);
}

function statusClassName(
  status: QueueEntry["status"],
): string {
  if (status === "active") {
    return "bg-success/10 text-success";
  }

  if (status === "deactivated") {
    return "bg-warning/10 text-warning";
  }

  return "bg-danger/10 text-danger";
}

function formatTime(value: string | null): string {
  if (!value) {
    return "—";
  }

  const [hours, minutes] = value.split(":");

  const date = new Date();

  date.setHours(
    Number(hours),
    Number(minutes),
    0,
    0,
  );

  return date.toLocaleTimeString("en-PK", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatScheduleDateTime(
  value: string,
  timezone: string,
): string {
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

function formatSchedule(
  schedule: QueueSchedule,
): string {
  if (schedule.schedule_type === "one_time") {
    if (!schedule.one_time_starts_at) {
      return "One-time schedule";
    }

    const starts = formatScheduleDateTime(
      schedule.one_time_starts_at,
      schedule.timezone,
    );

    const ends = schedule.one_time_ends_at
      ? formatScheduleDateTime(
          schedule.one_time_ends_at,
          schedule.timezone,
        )
      : "";

    return ends
      ? `${starts} – ${ends}`
      : starts;
  }

  const days = (schedule.days_of_week ?? [])
    .slice()
    .sort((a, b) => a - b)
    .map((day) => dayOptions[day]?.label)
    .filter(Boolean);

  const dayLabel =
    days.length === 7
      ? "Every day"
      : days.length === 5 &&
          [0, 1, 2, 3, 4].every((day) =>
            schedule.days_of_week?.includes(day),
          )
        ? "Mon–Fri"
        : days.join(", ") || "No days selected";

  return `${dayLabel} · ${formatTime(
    schedule.start_time,
  )} – ${formatTime(schedule.end_time)}`;
}

function toTimezoneDateTimeInput(
  value: string | null,
  timezone: string,
): string {
  if (!value) {
    return "";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "";
  }

  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(date);

  const values = Object.fromEntries(
    parts.map((part) => [part.type, part.value]),
  );

  return `${values.year}-${values.month}-${values.day}T${values.hour}:${values.minute}`;
}

/*
 * Convert a datetime-local value in the selected IANA timezone
 * into a UTC ISO string.
 *
 * This avoids incorrectly treating the browser's timezone as
 * the business's selected timezone.
 */
function timezoneDateTimeToUtc(
  value: string,
  timezone: string,
): string {
  const match = value.match(
    /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/,
  );

  if (!match) {
    throw new Error("Enter a valid date and time.");
  }

  const [
    ,
    year,
    month,
    day,
    hour,
    minute,
  ] = match;

  const desiredTimestamp = Date.UTC(
    Number(year),
    Number(month) - 1,
    Number(day),
    Number(hour),
    Number(minute),
  );

  const formatter = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  });

  let candidateTimestamp = desiredTimestamp;

  for (let attempt = 0; attempt < 5; attempt += 1) {
    const parts = formatter.formatToParts(
      new Date(candidateTimestamp),
    );

    const values = Object.fromEntries(
      parts.map((part) => [part.type, part.value]),
    );

    const observedTimestamp = Date.UTC(
      Number(values.year),
      Number(values.month) - 1,
      Number(values.day),
      Number(values.hour),
      Number(values.minute),
      Number(values.second),
    );

    const difference =
      desiredTimestamp - observedTimestamp;

    if (difference === 0) {
      break;
    }

    candidateTimestamp += difference;
  }

  const finalParts = formatter.formatToParts(
    new Date(candidateTimestamp),
  );

  const finalValues = Object.fromEntries(
    finalParts.map((part) => [part.type, part.value]),
  );

  const matches =
    Number(finalValues.year) === Number(year) &&
    Number(finalValues.month) === Number(month) &&
    Number(finalValues.day) === Number(day) &&
    Number(finalValues.hour) === Number(hour) &&
    Number(finalValues.minute) === Number(minute);

  if (!matches) {
    throw new Error(
      "This local time does not exist in the selected timezone because of a daylight-saving-time change. Choose another time.",
    );
  }

  return new Date(candidateTimestamp).toISOString();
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

function PageSkeleton() {
  return (
    <main className="mx-auto w-full max-w-[1500px] space-y-6 p-4 sm:p-6 xl:p-8">
      <div className="h-20 animate-pulse rounded-xl bg-surface-muted" />

      <div className="h-12 animate-pulse rounded-xl bg-surface-muted" />

      <div className="h-80 animate-pulse rounded-xl bg-surface-muted" />
    </main>
  );
}

function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex items-start justify-between gap-3 rounded-lg border border-danger/20 bg-danger/10 px-4 py-3 text-sm text-danger"
    >
      <p className="leading-6">{message}</p>

      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="shrink-0 font-semibold underline underline-offset-2"
        >
          Retry
        </button>
      ) : null}
    </div>
  );
}

function StatusBadge({
  status,
}: {
  status: QueueEntry["status"];
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ${statusClassName(
        status,
      )}`}
    >
      <span className="size-1.5 rounded-full bg-current" />
      {statusLabel(status)}
    </span>
  );
}

/* =========================================================
   QUEUE LISTING
========================================================= */

export function QueueListing() {
  const [queues, setQueues] = useState<QueueEntry[]>([]);
  const [filter, setFilter] = useState<QueueFilter>("all");
  const [search, setSearch] = useState("");

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const [error, setError] = useState("");
  const [actionId, setActionId] = useState<string | null>(
    null,
  );

  const loadQueues = useCallback(
    async (isRefresh = false): Promise<void> => {
      if (isRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }

      setError("");

      try {
        const schedules = await apiRequest<QueueSchedule[]>(
          "/queues/schedules",
          { method: "GET" },
        );

        const groups = await Promise.all(
          schedules.map(async (schedule) => {
            const templates =
              await apiRequest<QueueTemplate[]>(
                `/queues/schedules/${schedule.id}/templates`,
                { method: "GET" },
              );

            return templates.map((template) => ({
              template,
              schedule,
              status: getQueueStatus(
                template,
                schedule,
              ),
            }));
          }),
        );

        const entries = groups.flat();

        entries.sort((a, b) => {
          const statusOrder = {
            active: 0,
            deactivated: 1,
            revoked: 2,
          };

          const difference =
            statusOrder[a.status] -
            statusOrder[b.status];

          if (difference !== 0) {
            return difference;
          }

          return a.template.name.localeCompare(
            b.template.name,
          );
        });

        setQueues(entries);
      } catch (loadError) {
        setError(errorMessage(loadError));
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [],
  );

  useEffect(() => {
    void loadQueues();
  }, [loadQueues]);

  const counts = {
    all: queues.length,
    active: queues.filter(
      (queue) => queue.status === "active",
    ).length,
    deactivated: queues.filter(
      (queue) => queue.status === "deactivated",
    ).length,
    revoked: queues.filter(
      (queue) => queue.status === "revoked",
    ).length,
  };

  const filteredQueues = queues.filter((queue) => {
    const matchesFilter =
      filter === "all" || queue.status === filter;

    const searchText = search.trim().toLowerCase();

    const matchesSearch =
      !searchText ||
      queue.template.name
        .toLowerCase()
        .includes(searchText) ||
      (queue.template.description ?? "")
        .toLowerCase()
        .includes(searchText) ||
      queue.schedule.name
        .toLowerCase()
        .includes(searchText);

    return matchesFilter && matchesSearch;
  });

  async function activateQueue(
    entry: QueueEntry,
  ): Promise<void> {
    if (
      entry.template.revoked_at ||
      entry.schedule.revoked_at ||
      actionId
    ) {
      return;
    }

    setActionId(entry.template.id);
    setError("");

    try {
      if (!entry.schedule.is_active) {
        await apiRequest(
          `/queues/schedules/${entry.schedule.id}/activate`,
          { method: "POST" },
        );
      }

      if (!entry.template.is_active) {
        await apiRequest(
          `/queues/templates/${entry.template.id}/activate`,
          { method: "POST" },
        );
      }

      await loadQueues(true);
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setActionId(null);
    }
  }

  async function deactivateQueue(
    entry: QueueEntry,
  ): Promise<void> {
    if (actionId) {
      return;
    }

    setActionId(entry.template.id);
    setError("");

    try {
      await apiRequest(
        `/queues/templates/${entry.template.id}/deactivate`,
        { method: "POST" },
      );

      await loadQueues(true);
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setActionId(null);
    }
  }

  async function revokeQueue(
    entry: QueueEntry,
  ): Promise<void> {
    if (actionId) {
      return;
    }

    const confirmed = window.confirm(
      `Permanently revoke "${entry.template.name}"? This action cannot be undone. Existing records will be preserved.`,
    );

    if (!confirmed) {
      return;
    }

    setActionId(entry.template.id);
    setError("");

    try {
      await apiRequest(
        `/queues/templates/${entry.template.id}/revoke`,
        { method: "POST" },
      );

      await loadQueues(true);
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setActionId(null);
    }
  }

  if (loading) {
    return <PageSkeleton />;
  }

  return (
    <main className="mx-auto flex w-full max-w-[1500px] flex-col gap-6 p-4 sm:p-6 xl:p-8">
      <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-muted">
            Workspace
          </p>

          <h2 className="mt-2 font-headline text-2xl font-bold tracking-tight sm:text-3xl">
            All Service Queues
          </h2>

          <p className="mt-1 max-w-2xl text-sm leading-6 text-muted">
            Create, configure, and manage the queues your customers can join.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled
            title="Walk-in token creation is part of the live operations implementation."
            className="ql-button ql-button-secondary"
          >
            <Icon className="text-lg">person_add</Icon>
            Add Walk-in
          </button>

          <Link
            href="/queues/new"
            className="ql-button ql-button-primary"
          >
            <Icon className="text-lg">add</Icon>
            Create Queue
          </Link>
        </div>
      </section>

      {error ? (
        <ErrorBanner
          message={error}
          onRetry={() => void loadQueues(true)}
        />
      ) : null}

      <section className="flex flex-col justify-between gap-3 md:flex-row md:items-center">
        <div
          role="group"
          aria-label="Filter queues by status"
          className="flex flex-wrap items-center gap-1 rounded-lg border border-border bg-surface-muted p-1"
        >
          {(
            [
              ["all", "All"],
              ["active", "Active"],
              ["deactivated", "Deactivated"],
              ["revoked", "Revoked"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={filter === value}
              onClick={() => setFilter(value)}
              className={[
                "rounded-md px-3 py-2 text-xs font-semibold transition-all duration-200",
                filter === value
                  ? "bg-surface text-primary shadow-sm"
                  : "text-muted hover:bg-surface/60 hover:text-foreground",
              ].join(" ")}
            >
              {label}
              <span className="ml-1.5 tabular-nums text-muted">
                {counts[value]}
              </span>
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <label className="relative min-w-0 flex-1 md:w-72">
            <Icon className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-lg text-muted">
              search
            </Icon>

            <input
              type="search"
              value={search}
              onChange={(event) =>
                setSearch(event.target.value)
              }
              placeholder="Search queues..."
              aria-label="Search queues"
              className={`${inputClassName} pl-10`}
            />
          </label>

          <button
            type="button"
            aria-label="Refresh queues"
            title="Refresh queues"
            disabled={refreshing}
            onClick={() => void loadQueues(true)}
            className="ql-button ql-button-secondary size-11 min-h-11 shrink-0 p-0"
          >
            <Icon
              className={
                refreshing ? "animate-spin" : ""
              }
            >
              refresh
            </Icon>
          </button>
        </div>
      </section>

      <section className="overflow-hidden rounded-xl border border-border bg-surface">
        {filteredQueues.length === 0 ? (
          <div className="flex min-h-72 flex-col items-center justify-center px-6 py-12 text-center">
            <span className="flex size-14 items-center justify-center rounded-full bg-surface-muted text-muted">
              <Icon className="text-3xl">
                {queues.length === 0
                  ? "queue"
                  : "search_off"}
              </Icon>
            </span>

            <h3 className="mt-4 font-headline text-lg font-semibold">
              {queues.length === 0
                ? "No queues created yet"
                : "No matching queues"}
            </h3>

            <p className="mt-2 max-w-md text-sm leading-6 text-muted">
              {queues.length === 0
                ? "Create your first queue and configure its operating schedule."
                : "Try another search term or change the selected status filter."}
            </p>

            {queues.length === 0 ? (
              <Link
                href="/queues/new"
                className="ql-button ql-button-primary mt-5"
              >
                <Icon className="text-lg">add</Icon>
                Create your first queue
              </Link>
            ) : null}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] border-collapse text-left">
              <thead className="border-b border-border bg-surface-muted">
                <tr>
                  <th className="px-5 py-4 text-[10px] font-bold uppercase tracking-[0.12em] text-muted">
                    Queue
                  </th>

                  <th className="px-4 py-4 text-[10px] font-bold uppercase tracking-[0.12em] text-muted">
                    Schedule
                  </th>

                  <th className="px-4 py-4 text-[10px] font-bold uppercase tracking-[0.12em] text-muted">
                    Status
                  </th>

                  <th className="px-5 py-4 text-right text-[10px] font-bold uppercase tracking-[0.12em] text-muted">
                    Actions
                  </th>
                </tr>
              </thead>

              <tbody className="divide-y divide-border">
                {filteredQueues.map((entry) => {
                  const busy =
                    actionId === entry.template.id;

                  return (
                    <tr
                      key={entry.template.id}
                      className="transition-colors duration-200 hover:bg-surface-muted/50"
                    >
                      <td className="px-5 py-4">
                        <p className="font-semibold">
                          {entry.template.name}
                        </p>

                        <p className="mt-1 max-w-md truncate text-xs text-muted">
                          {entry.template.description ||
                            "No description added"}
                        </p>
                      </td>

                      <td className="px-4 py-4">
                        <p className="text-sm font-medium">
                          {entry.schedule.name}
                        </p>

                        <p className="mt-1 text-xs text-muted">
                          {formatSchedule(entry.schedule)}
                        </p>
                      </td>

                      <td className="px-4 py-4">
                        <StatusBadge status={entry.status} />
                      </td>

                      <td className="px-5 py-4">
                        <div className="flex items-center justify-end gap-2">
                            {entry.status === "active" ? (
                                <Link
                                href={`/queues/${entry.template.id}/operations`}
                                className="ql-button ql-button-primary min-h-9 px-3 py-1.5 text-xs"
                                >
                                <Icon className="text-base">
                                    play_circle
                                </Icon>
                                Operations
                                </Link>
                            ) : null}

                            <Link
                                href={`/queues/${entry.template.id}/edit`}
                            className="ql-button ql-button-secondary min-h-9 px-3 py-1.5 text-xs"
                          >
                            <Icon className="text-base">
                              edit
                            </Icon>
                            Edit
                          </Link>

                          {entry.status === "active" ? (
                            <button
                              type="button"
                              disabled={busy || Boolean(actionId)}
                              onClick={() =>
                                void deactivateQueue(entry)
                              }
                              className="ql-button ql-button-warning min-h-9 px-3 py-1.5 text-xs"
                            >
                              {busy ? (
                                <Icon className="animate-spin text-base">
                                  progress_activity
                                </Icon>
                              ) : null}
                              {busy
                                ? "Working..."
                                : "Deactivate"}
                            </button>
                          ) : null}

                          {entry.status === "deactivated" ? (
                            <button
                              type="button"
                              disabled={busy || Boolean(actionId)}
                              onClick={() =>
                                void activateQueue(entry)
                              }
                              className="ql-button ql-button-success min-h-9 px-3 py-1.5 text-xs"
                            >
                              {busy ? (
                                <Icon className="animate-spin text-base">
                                  progress_activity
                                </Icon>
                              ) : null}
                              {busy
                                ? "Working..."
                                : "Activate"}
                            </button>
                          ) : null}

                          {entry.status !== "revoked" ? (
                            <button
                              type="button"
                              disabled={busy || Boolean(actionId)}
                              onClick={() =>
                                void revokeQueue(entry)
                              }
                              title="Revocation is permanent"
                              aria-label={`Revoke ${entry.template.name}`}
                              className="ql-button ql-button-danger size-9 min-h-9 shrink-0 p-0"
                            >
                              {busy ? (
                                <Icon className="animate-spin text-base">
                                  progress_activity
                                </Icon>
                              ) : (
                                <Icon className="text-lg">
                                  block
                                </Icon>
                              )}
                            </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <p className="text-xs leading-5 text-muted">
        Queue records are retained when deactivated or revoked.
        Revocation is permanent. Pausing applies to a live queue
        session, not to its reusable queue configuration.
      </p>
    </main>
  );
}

/* =========================================================
   QUEUE FORM
========================================================= */

export function QueueForm({
  templateId,
}: {
  templateId?: string;
}) {
  const router = useRouter();
  const isEditing = Boolean(templateId);

  const [form, setForm] = useState<QueueFormState>({
    name: "",
    description: "",
    scheduleType: "recurring",
    timezone: getLocalTimezone(),
    effectiveFrom: getLocalDate(),
    effectiveUntil: "",
    daysOfWeek: [0, 1, 2, 3, 4],
    startTime: "09:00",
    endTime: "17:00",
    oneTimeStartsAt: "",
    oneTimeEndsAt: "",
  });

  const [template, setTemplate] =
    useState<QueueTemplate | null>(null);

  const [schedule, setSchedule] =
    useState<QueueSchedule | null>(null);

  const [pendingScheduleId, setPendingScheduleId] =
    useState<string | null>(null);

  const [loading, setLoading] = useState(isEditing);
  const [saving, setSaving] = useState(false);

  const [lifecycleLoading, setLifecycleLoading] =
    useState(false);

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    if (!templateId) {
      return;
    }

    let active = true;

    async function loadQueue(): Promise<void> {
      setLoading(true);
      setError("");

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

        setForm({
          name: loadedTemplate.name,
          description:
            loadedTemplate.description ?? "",
          scheduleType: loadedSchedule.schedule_type,
          timezone: loadedSchedule.timezone,
          effectiveFrom:
            loadedSchedule.effective_from ?? getLocalDate(),
          effectiveUntil:
            loadedSchedule.effective_until ?? "",
          daysOfWeek:
            loadedSchedule.days_of_week ?? [],
          startTime:
            loadedSchedule.start_time?.slice(0, 5) ??
            "09:00",
          endTime:
            loadedSchedule.end_time?.slice(0, 5) ??
            "17:00",
          oneTimeStartsAt: toTimezoneDateTimeInput(
            loadedSchedule.one_time_starts_at,
            loadedSchedule.timezone,
          ),
          oneTimeEndsAt: toTimezoneDateTimeInput(
            loadedSchedule.one_time_ends_at,
            loadedSchedule.timezone,
          ),
        });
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

    void loadQueue();

    return () => {
      active = false;
    };
  }, [templateId]);

  function updateForm<K extends keyof QueueFormState>(
    key: K,
    value: QueueFormState[K],
  ): void {
    setForm((current) => ({
      ...current,
      [key]: value,
    }));
  }

  function toggleDay(day: number): void {
    setForm((current) => {
      const exists = current.daysOfWeek.includes(day);

      return {
        ...current,
        daysOfWeek: exists
          ? current.daysOfWeek.filter(
              (item) => item !== day,
            )
          : [...current.daysOfWeek, day].sort(
              (a, b) => a - b,
            ),
      };
    });
  }

  function validateForm(): string | null {
    if (form.name.trim().length < 2) {
      return "Queue name must contain at least 2 characters.";
    }

    if (form.name.trim().length > 150) {
      return "Queue name cannot exceed 150 characters.";
    }

    if (!supportedTimezones.includes(form.timezone)) {
      return "Select a valid timezone from the dropdown.";
    }

    if (form.scheduleType === "recurring") {
      if (!form.effectiveFrom) {
        return "Select when this schedule becomes effective.";
      }

      if (form.daysOfWeek.length === 0) {
        return "Select at least one operating day.";
      }

      if (!form.startTime || !form.endTime) {
        return "Enter the schedule start and end times.";
      }

      if (form.endTime <= form.startTime) {
        return "The schedule end time must be later than its start time. Overnight schedules are not supported.";
      }

      if (
        form.effectiveUntil &&
        form.effectiveUntil < form.effectiveFrom
      ) {
        return "The schedule end date cannot be before its start date.";
      }
    }

    if (form.scheduleType === "one_time") {
      if (
        !form.oneTimeStartsAt ||
        !form.oneTimeEndsAt
      ) {
        return "Enter both the start and end date and time.";
      }

      if (
        new Date(form.oneTimeEndsAt).getTime() <=
        new Date(form.oneTimeStartsAt).getTime()
      ) {
        return "The schedule end must be later than its start.";
      }
    }

    return null;
  }

  function buildSchedulePayload(
    includeType: boolean,
  ): Record<string, unknown> {
    const payload: Record<string, unknown> = {
      name: form.name.trim(),
      timezone: form.timezone,
    };

    if (includeType) {
      payload.schedule_type = form.scheduleType;
    }

    if (form.scheduleType === "recurring") {
      payload.effective_from = form.effectiveFrom;

      payload.effective_until =
        form.effectiveUntil || null;

      payload.days_of_week = form.daysOfWeek;

      payload.start_time = `${form.startTime}:00`;
      payload.end_time = `${form.endTime}:00`;

      payload.one_time_starts_at = null;
      payload.one_time_ends_at = null;
    } else {
      payload.effective_from = null;
      payload.effective_until = null;
      payload.days_of_week = null;
      payload.start_time = null;
      payload.end_time = null;

      payload.one_time_starts_at =
        timezoneDateTimeToUtc(
          form.oneTimeStartsAt,
          form.timezone,
        );

      payload.one_time_ends_at =
        timezoneDateTimeToUtc(
          form.oneTimeEndsAt,
          form.timezone,
        );
    }

    return payload;
  }

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>,
  ): Promise<void> {
    event.preventDefault();

    setError("");
    setSuccess("");

    const validationError = validateForm();

    if (validationError) {
      setError(validationError);
      return;
    }

    if (
      isEditing &&
      (!template || !schedule)
    ) {
      setError("Queue details are not available.");
      return;
    }

    if (
      isEditing &&
      (template?.revoked_at || schedule?.revoked_at)
    ) {
      setError("A revoked queue cannot be edited.");
      return;
    }

    setSaving(true);

    let scheduleCreatedDuringSubmit = false;

    try {
      const templatePayload = {
        name: form.name.trim(),
        description: form.description.trim() || null,
      };

      if (isEditing && template && schedule) {
        await apiRequest<QueueSchedule>(
          `/queues/schedules/${schedule.id}`,
          {
            method: "PATCH",
            body: JSON.stringify(
              buildSchedulePayload(false),
            ),
          },
        );

        await apiRequest<QueueTemplate>(
          `/queues/templates/${template.id}`,
          {
            method: "PATCH",
            body: JSON.stringify(templatePayload),
          },
        );

        router.push("/queues");
        router.refresh();

        return;
      }

      let scheduleId = pendingScheduleId;

      if (scheduleId) {
        await apiRequest<QueueSchedule>(
          `/queues/schedules/${scheduleId}`,
          {
            method: "PATCH",
            body: JSON.stringify(
              buildSchedulePayload(false),
            ),
          },
        );
      } else {
        const createdSchedule =
          await apiRequest<QueueSchedule>(
            "/queues/schedules",
            {
              method: "POST",
              body: JSON.stringify(
                buildSchedulePayload(true),
              ),
            },
          );

        scheduleId = createdSchedule.id;
        scheduleCreatedDuringSubmit = true;

        setPendingScheduleId(createdSchedule.id);
      }

      await apiRequest<QueueTemplate>(
        `/queues/schedules/${scheduleId}/templates`,
        {
          method: "POST",
          body: JSON.stringify(templatePayload),
        },
      );

      setPendingScheduleId(null);

      router.push("/queues");
      router.refresh();
    } catch (submitError) {
      if (
        !isEditing &&
        (pendingScheduleId || scheduleCreatedDuringSubmit)
      ) {
        setError(
          `${errorMessage(submitError)} Your schedule has already been saved. You can retry creating the queue without creating another schedule.`,
        );
      } else {
        setError(errorMessage(submitError));
      }
    } finally {
      setSaving(false);
    }
  }

  async function handleDeactivate(): Promise<void> {
    if (!template || lifecycleLoading) {
      return;
    }

    setLifecycleLoading(true);
    setError("");
    setSuccess("");

    try {
      const updatedTemplate =
        await apiRequest<QueueTemplate>(
          `/queues/templates/${template.id}/deactivate`,
          { method: "POST" },
        );

      setTemplate(updatedTemplate);

      setSuccess(
        "Queue deactivated. Existing records have been preserved.",
      );
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setLifecycleLoading(false);
    }
  }

  async function handleActivate(): Promise<void> {
    if (
      !template ||
      !schedule ||
      lifecycleLoading
    ) {
      return;
    }

    if (template.revoked_at || schedule.revoked_at) {
      setError(
        "A revoked queue or schedule cannot be reactivated.",
      );
      return;
    }

    setLifecycleLoading(true);
    setError("");
    setSuccess("");

    try {
      let updatedSchedule = schedule;
      let updatedTemplate = template;

      if (!updatedSchedule.is_active) {
        updatedSchedule =
          await apiRequest<QueueSchedule>(
            `/queues/schedules/${schedule.id}/activate`,
            { method: "POST" },
          );

        setSchedule(updatedSchedule);
      }

      if (!updatedTemplate.is_active) {
        updatedTemplate =
          await apiRequest<QueueTemplate>(
            `/queues/templates/${template.id}/activate`,
            { method: "POST" },
          );

        setTemplate(updatedTemplate);
      }

      setSuccess("Queue activated successfully.");
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setLifecycleLoading(false);
    }
  }

  async function handleRevoke(): Promise<void> {
    if (!template || lifecycleLoading) {
      return;
    }

    const confirmed = window.confirm(
      `Permanently revoke "${template.name}"? This cannot be undone. Existing queue, customer, and token records will be preserved.`,
    );

    if (!confirmed) {
      return;
    }

    setLifecycleLoading(true);
    setError("");
    setSuccess("");

    try {
      const updatedTemplate =
        await apiRequest<QueueTemplate>(
          `/queues/templates/${template.id}/revoke`,
          { method: "POST" },
        );

      setTemplate(updatedTemplate);

      setSuccess(
        "Queue permanently revoked. Historical records remain preserved.",
      );
    } catch (actionError) {
      setError(errorMessage(actionError));
    } finally {
      setLifecycleLoading(false);
    }
  }

  if (loading) {
    return <PageSkeleton />;
  }

  const currentStatus =
    template && schedule
      ? getQueueStatus(template, schedule)
      : null;

  const isRevoked = currentStatus === "revoked";

  const submitDisabled =
    saving ||
    (isEditing &&
      (!template ||
        !schedule ||
        isRevoked));

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-col gap-6 p-4 sm:p-6 xl:p-8">
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <Link
          href="/queues"
          className="transition-colors hover:text-primary"
        >
          Queues
        </Link>

        <Icon className="text-sm">chevron_right</Icon>

        <span className="text-foreground">
          {isEditing ? "Edit Queue" : "Create Queue"}
        </span>
      </div>

      <section className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-muted">
            Queue configuration
          </p>

          <h2 className="mt-2 font-headline text-2xl font-bold tracking-tight sm:text-3xl">
            {isEditing ? "Edit Queue" : "Create Queue"}
          </h2>

          <p className="mt-1 max-w-2xl text-sm leading-6 text-muted">
            {isEditing
              ? "Update the queue details and its operating schedule."
              : "Define the queue details and when customers can use it."}
          </p>
        </div>

        {currentStatus ? (
          <StatusBadge status={currentStatus} />
        ) : null}
      </section>

      {error ? <ErrorBanner message={error} /> : null}

      {success ? (
        <div
          role="status"
          className="rounded-lg border border-success/20 bg-success/10 px-4 py-3 text-sm leading-6 text-success"
        >
          {success}
        </div>
      ) : null}

      {pendingScheduleId && !isEditing ? (
        <div className="rounded-lg border border-warning/30 bg-warning/10 px-4 py-3 text-sm leading-6 text-warning">
          Your schedule has been created, but the queue template was not. Submit again to retry queue creation. The existing schedule will be reused.
        </div>
      ) : null}

      {isRevoked ? (
        <div className="rounded-lg border border-danger/20 bg-danger/10 px-4 py-3 text-sm leading-6 text-danger">
          This queue has been permanently revoked. Its historical records are preserved, but it cannot be edited or reactivated.
        </div>
      ) : null}

      <form
        onSubmit={handleSubmit}
        className="flex flex-col gap-6"
      >
        {/* Queue details */}

        <section className="rounded-xl border border-border bg-surface p-5 transition-colors duration-200 sm:p-7">
          <div className="mb-6">
            <h3 className="font-headline text-base font-semibold">
              Queue details
            </h3>

            <p className="mt-1 text-xs text-muted">
              These details identify the queue and explain it to customers.
            </p>
          </div>

          <div className="grid gap-5">
            <div>
              <label
                htmlFor="queue-name"
                className={labelClassName}
              >
                Queue name
              </label>

              <input
                id="queue-name"
                type="text"
                required
                minLength={2}
                maxLength={150}
                value={form.name}
                disabled={submitDisabled}
                onChange={(event) =>
                  updateForm("name", event.target.value)
                }
                placeholder="e.g. General Consultation"
                className={inputClassName}
              />

              <p className="mt-1.5 text-xs text-muted">
                This name appears on the public queue page.
              </p>
            </div>

            <div>
              <label
                htmlFor="queue-description"
                className={labelClassName}
              >
                Description
              </label>

              <textarea
                id="queue-description"
                rows={4}
                maxLength={5000}
                value={form.description}
                disabled={submitDisabled}
                onChange={(event) =>
                  updateForm(
                    "description",
                    event.target.value,
                  )
                }
                placeholder="Explain what this queue is used for..."
                className={`${inputClassName} min-h-28 resize-y`}
              />

              <p className="mt-1.5 text-right text-[11px] text-muted">
                {form.description.length}/5000
              </p>
            </div>
          </div>
        </section>

        {/* Schedule */}

        <section className="rounded-xl border border-border bg-surface p-5 transition-colors duration-200 sm:p-7">
          <div className="mb-6">
            <h3 className="font-headline text-base font-semibold">
              Operating schedule
            </h3>

            <p className="mt-1 text-xs leading-5 text-muted">
              The schedule determines when sessions are generated for this queue.
            </p>
          </div>

          {!isEditing ? (
            <div className="mb-6">
              <span className={labelClassName}>
                Schedule type
              </span>

              <div className="grid gap-3 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() =>
                    updateForm("scheduleType", "recurring")
                  }
                  className={[
                    "rounded-lg border p-4 text-left transition-all duration-200 hover:-translate-y-0.5 hover:shadow-sm",
                    form.scheduleType === "recurring"
                      ? "border-primary bg-primary/5 ring-1 ring-primary"
                      : "border-border hover:bg-surface-muted",
                  ].join(" ")}
                >
                  <Icon className="text-xl text-primary">
                    calendar_month
                  </Icon>

                  <p className="mt-2 text-sm font-semibold">
                    Recurring schedule
                  </p>

                  <p className="mt-1 text-xs leading-5 text-muted">
                    Repeats on selected days and times.
                  </p>
                </button>

                <button
                  type="button"
                  onClick={() =>
                    updateForm("scheduleType", "one_time")
                  }
                  className={[
                    "rounded-lg border p-4 text-left transition-all duration-200 hover:-translate-y-0.5 hover:shadow-sm",
                    form.scheduleType === "one_time"
                      ? "border-primary bg-primary/5 ring-1 ring-primary"
                      : "border-border hover:bg-surface-muted",
                  ].join(" ")}
                >
                  <Icon className="text-xl text-primary">
                    event
                  </Icon>

                  <p className="mt-2 text-sm font-semibold">
                    One-time schedule
                  </p>

                  <p className="mt-1 text-xs leading-5 text-muted">
                    Runs once within a specific date and time range.
                  </p>
                </button>
              </div>
            </div>
          ) : (
            <div className="mb-6 rounded-lg bg-surface-muted px-4 py-3">
              <p className="text-xs font-semibold text-muted">
                Schedule type
              </p>

              <p className="mt-1 text-sm font-semibold">
                {form.scheduleType === "recurring"
                  ? "Recurring schedule"
                  : "One-time schedule"}
              </p>

              <p className="mt-1 text-[11px] text-muted">
                The existing schedule type cannot be changed.
              </p>
            </div>
          )}

          {/* Timezone dropdown */}

          <div className="mb-6">
            <label
              htmlFor="queue-timezone"
              className={labelClassName}
            >
              Timezone
            </label>

            <div className="relative">
              <select
                id="queue-timezone"
                required
                value={form.timezone}
                disabled={submitDisabled}
                onChange={(event) =>
                  updateForm("timezone", event.target.value)
                }
                className={`${inputClassName} appearance-none pr-11`}
              >
                {timezoneRegions.map((region) => (
                  <optgroup
                    key={region}
                    label={region}
                  >
                    {timezoneGroups[region].map(
                      (timezone) => (
                        <option
                          key={timezone}
                          value={timezone}
                        >
                          {timezone.replace(/_/g, " ")}
                        </option>
                      ),
                    )}
                  </optgroup>
                ))}
              </select>

              <Icon className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-lg text-muted">
                expand_more
              </Icon>
            </div>

            <p className="mt-1.5 text-xs text-muted">
              All schedule times are interpreted in this timezone. Your current timezone is selected by default.
            </p>
          </div>

          {form.scheduleType === "recurring" ? (
            <div className="grid gap-5">
              <div className="grid gap-5 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="effective-from"
                    className={labelClassName}
                  >
                    Effective from
                  </label>

                  <input
                    id="effective-from"
                    type="date"
                    required
                    value={form.effectiveFrom}
                    disabled={submitDisabled}
                    onChange={(event) =>
                      updateForm(
                        "effectiveFrom",
                        event.target.value,
                      )
                    }
                    className={`${inputClassName} ql-date-control`}
                  />
                </div>

                <div>
                  <label
                    htmlFor="effective-until"
                    className={labelClassName}
                  >
                    Effective until
                    <span className="ml-1 font-normal text-muted">
                      (Optional)
                    </span>
                  </label>

                  <input
                    id="effective-until"
                    type="date"
                    min={form.effectiveFrom}
                    value={form.effectiveUntil}
                    disabled={submitDisabled}
                    onChange={(event) =>
                      updateForm(
                        "effectiveUntil",
                        event.target.value,
                      )
                    }
                    className={`${inputClassName} ql-date-control`}
                  />
                </div>
              </div>

              <div>
                <span className={labelClassName}>
                  Operating days
                </span>

                <div className="flex flex-wrap gap-2">
                  {dayOptions.map((day) => {
                    const selected =
                      form.daysOfWeek.includes(day.value);

                    return (
                      <button
                        key={day.value}
                        type="button"
                        disabled={submitDisabled}
                        aria-label={day.fullLabel}
                        aria-pressed={selected}
                        onClick={() =>
                          toggleDay(day.value)
                        }
                        className={[
                          "flex h-11 min-w-11 items-center justify-center rounded-lg border px-3 text-xs font-semibold transition-all duration-200 hover:-translate-y-0.5",
                          selected
                            ? "border-primary bg-primary text-primary-foreground shadow-sm"
                            : "border-border bg-surface text-muted hover:bg-surface-muted hover:text-foreground",
                        ].join(" ")}
                      >
                        {day.label}
                      </button>
                    );
                  })}
                </div>

                <p className="mt-2 text-xs text-muted">
                  Select the days on which this queue should operate.
                </p>
              </div>

              <div className="grid gap-5 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="start-time"
                    className={labelClassName}
                  >
                    Start time
                  </label>

                  <input
                    id="start-time"
                    type="time"
                    step={60}
                    required
                    value={form.startTime}
                    disabled={submitDisabled}
                    onChange={(event) =>
                      updateForm(
                        "startTime",
                        event.target.value,
                      )
                    }
                    className={`${inputClassName} ql-date-control`}
                  />
                </div>

                <div>
                  <label
                    htmlFor="end-time"
                    className={labelClassName}
                  >
                    End time
                  </label>

                  <input
                    id="end-time"
                    type="time"
                    step={60}
                    required
                    value={form.endTime}
                    disabled={submitDisabled}
                    onChange={(event) =>
                      updateForm(
                        "endTime",
                        event.target.value,
                      )
                    }
                    className={`${inputClassName} ql-date-control`}
                  />
                </div>
              </div>
            </div>
          ) : (
            <div className="grid gap-5 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="one-time-start"
                  className={labelClassName}
                >
                  Starts at
                </label>

                <input
                  id="one-time-start"
                  type="datetime-local"
                  step={60}
                  required
                  value={form.oneTimeStartsAt}
                  disabled={submitDisabled}
                  onChange={(event) =>
                    updateForm(
                      "oneTimeStartsAt",
                      event.target.value,
                    )
                  }
                  className={`${inputClassName} ql-date-control`}
                />

                <p className="mt-1.5 text-xs text-muted">
                  Uses the selected timezone.
                </p>
              </div>

              <div>
                <label
                  htmlFor="one-time-end"
                  className={labelClassName}
                >
                  Ends at
                </label>

                <input
                  id="one-time-end"
                  type="datetime-local"
                  step={60}
                  min={form.oneTimeStartsAt || undefined}
                  required
                  value={form.oneTimeEndsAt}
                  disabled={submitDisabled}
                  onChange={(event) =>
                    updateForm(
                      "oneTimeEndsAt",
                      event.target.value,
                    )
                  }
                  className={`${inputClassName} ql-date-control`}
                />

                <p className="mt-1.5 text-xs text-muted">
                  Must be later than the start time.
                </p>
              </div>
            </div>
          )}
        </section>

        {!isEditing ? (
          <section className="rounded-xl border border-primary/20 bg-primary/5 p-5 sm:p-6">
            <div className="flex items-start gap-3">
              <Icon className="mt-0.5 text-xl text-primary">
                info
              </Icon>

              <div>
                <h3 className="text-sm font-semibold">
                  Queue activation
                </h3>

                <p className="mt-1 text-xs leading-5 text-muted">
                  The current backend creates new schedules and queue templates as active. Draft creation is not supported yet. You can deactivate the queue after creation if you don't want customers to join it.
                </p>
              </div>
            </div>
          </section>
        ) : null}

        <div className="flex flex-col-reverse justify-between gap-3 border-t border-border pt-5 sm:flex-row sm:items-center">
          <Link
            href="/queues"
            className="ql-button ql-button-secondary"
          >
            {isEditing ? "Discard Changes" : "Cancel"}
          </Link>

          <button
            type="submit"
            disabled={submitDisabled}
            className="ql-button ql-button-primary min-w-40"
          >
            <Icon
              className={
                saving ? "animate-spin text-lg" : "text-lg"
              }
            >
              {saving ? "progress_activity" : "save"}
            </Icon>

            {saving
              ? "Saving..."
              : isEditing
                ? "Save Changes"
                : pendingScheduleId
                  ? "Retry Queue Creation"
                  : "Create Queue"}
          </button>
        </div>
      </form>

      {/* Queue lifecycle */}

      {isEditing && template && schedule ? (
        <section className="rounded-xl border border-danger/20 bg-danger/5 p-5 transition-colors duration-200 sm:p-6">
          <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-center">
            <div className="max-w-2xl">
              <h3 className="font-headline text-base font-semibold">
                Lifecycle & Queue Closure
              </h3>

              <p className="mt-2 text-sm leading-6 text-muted">
                Deactivating stops new customers from joining.
                Revoking permanently closes this queue. Existing
                queue, customer, and token records are retained.
              </p>
            </div>

            <div className="flex flex-wrap gap-2">
              {currentStatus === "active" ? (
                <button
                  type="button"
                  disabled={lifecycleLoading}
                  onClick={() => void handleDeactivate()}
                  className="ql-button ql-button-warning"
                >
                  {lifecycleLoading ? (
                    <Icon className="animate-spin text-base">
                      progress_activity
                    </Icon>
                  ) : (
                    <Icon className="text-base">
                      pause_circle
                    </Icon>
                  )}
                  Deactivate
                </button>
              ) : null}

              {currentStatus === "deactivated" ? (
                <button
                  type="button"
                  disabled={lifecycleLoading}
                  onClick={() => void handleActivate()}
                  className="ql-button ql-button-success"
                >
                  {lifecycleLoading ? (
                    <Icon className="animate-spin text-base">
                      progress_activity
                    </Icon>
                  ) : (
                    <Icon className="text-base">
                      play_circle
                    </Icon>
                  )}
                  Activate
                </button>
              ) : null}

              {!isRevoked ? (
                <button
                  type="button"
                  disabled={lifecycleLoading}
                  onClick={() => void handleRevoke()}
                  className="ql-button ql-button-danger"
                >
                  {lifecycleLoading ? (
                    <Icon className="animate-spin text-base">
                      progress_activity
                    </Icon>
                  ) : (
                    <Icon className="text-base">
                      block
                    </Icon>
                  )}
                  Revoke Queue
                </button>
              ) : null}
            </div>
          </div>

          <p className="mt-4 border-t border-danger/10 pt-4 text-xs leading-5 text-muted">
            Pause and resume are actions on a generated live
            session queue. This screen manages the reusable
            queue configuration.
          </p>
        </section>
      ) : null}
    </main>
  );
}