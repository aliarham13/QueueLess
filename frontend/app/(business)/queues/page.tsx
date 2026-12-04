import type { Metadata } from "next";

import { QueueListing } from "@/components/queues/queue-workspace";

export const metadata: Metadata = {
  title: "Queues",
};

export default function QueuesPage() {
  return <QueueListing />;
}