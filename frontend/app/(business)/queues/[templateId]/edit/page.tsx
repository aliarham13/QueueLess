"use client";

import { useParams } from "next/navigation";

import { QueueForm } from "@/components/queues/queue-workspace";

export default function EditQueuePage() {
  const params = useParams<{ templateId: string }>();

  return <QueueForm templateId={params.templateId} />;
}