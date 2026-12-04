
import type { Metadata } from "next";

import { CustomerEmailVerification } from "@/components/customer/customer-email-verification";

export const metadata: Metadata = {
  title: "Verify Customer Email",
  robots: {
    index: false,
    follow: false,
  },
};

export default async function CustomerVerifyPage({
  searchParams,
}: {
  searchParams: Promise<{
    token?: string;
  }>;
}) {
  const { token } = await searchParams;

  return (
    <CustomerEmailVerification token={token ?? ""} />
  );
}
