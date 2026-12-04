import type { Metadata } from "next";

import { VerificationSent } from "@/components/auth/verification-sent";

export const metadata: Metadata = {
  title: "Verify Your Email | QueueLess",
};

export default function VerificationSentPage() {
  return <VerificationSent />;
}