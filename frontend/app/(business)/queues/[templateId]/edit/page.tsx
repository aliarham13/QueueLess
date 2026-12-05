"use client";

import Link from "next/link";
import { useParams } from "next/navigation";

import { QueueForm } from "@/components/queues/queue-workspace";

export default function EditQueuePage() {
  const params = useParams<{ templateId: string }>();

  return (
    <div className="mx-auto w-full max-w-5xl px-4 pt-4 sm:px-6 xl:px-8">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <Link
          href={`/queues/${params.templateId}/operations`}
          className="inline-flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-xs font-semibold text-foreground transition-colors hover:bg-surface-muted"
        >
          <span className="material-symbols-outlined text-base">
            history
          </span>

          View session history
        </Link>
      </div>

      <QueueForm templateId={params.templateId} />
    </div>
  );
}