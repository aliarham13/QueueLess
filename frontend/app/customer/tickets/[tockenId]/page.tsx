
import type { Metadata } from "next";

import { CustomerTicketTrackingPage } from "@/components/customer/customer-tickets";

export const metadata: Metadata = {
  title: "Live Ticket Tracking",
  robots: {
    index: false,
    follow: false,
  },
};

export default async function CustomerTicketRoute({
  params,
}: {
  params: Promise<{
    tokenId: string;
  }>;
}) {
  const { tokenId } = await params;

  return (
    <CustomerTicketTrackingPage tokenId={tokenId} />
  );
}
