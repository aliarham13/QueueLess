import type { Metadata } from "next";

import { QueueForm } from "@/components/queues/queue-workspace";

export const metadata: Metadata = {
  title: "Create Queue",
};

export default function CreateQueuePage() {
  return <QueueForm />;
}