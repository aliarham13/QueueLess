
import type { Metadata } from "next";

import { CustomerTicketsPage } from "@/components/customer/customer-tickets";

export const metadata: Metadata = {
  title: "My Tickets",
  robots: {
    index: false,
    follow: false,
  },
};

export default function CustomerTicketsRoute() {
  return <CustomerTicketsPage />;
}
