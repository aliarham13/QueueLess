
import type { Metadata } from "next";

import { PublicQueue } from "@/components/customer/public-queue";

export const metadata: Metadata = {
  title: "Join Queue",
  description:
    "View queue status and join a QueueLess customer queue.",
};

export default async function PublicQueuePage({
  params,
}: {
  params: Promise<{
    templateId: string;
  }>;
}) {
  const { templateId } = await params;

  return <PublicQueue templateId={templateId} />;
}
