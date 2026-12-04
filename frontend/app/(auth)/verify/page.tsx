import type { Metadata } from "next";

import { VerifyEmail } from "@/components/auth/verify-email";

export const metadata: Metadata = {
  title: "Email Verification | QueueLess",
};

export default function VerifyEmailPage() {
  return <VerifyEmail />;
}