
import type { Metadata } from "next";

import { QueueOperations } from "@/components/queues/queue-operations";
import { QueueShareLink } from "@/components/queues/queue-share-link";

export const metadata: Metadata = {
  title: "Live Queue Operations",
};

export default async function QueueOperationsPage({
  params,
}: {
  params: Promise<{
    templateId: string;
  }>;
}) {
  const { templateId } = await params;

  return (
    <>
      <div className="mx-auto w-full max-w-[1500px] px-4 pt-5 sm:px-6 xl:px-8">
        <QueueShareLink templateId={templateId} />
      </div>

      <QueueOperations templateId={templateId} />
    </>
  );
}
