import type { Metadata } from "next";

import { ForgotPasswordForm } from "@/components/auth/forgot-password-form";

export const metadata: Metadata = {
  title: "Forgot Password | QueueLess",
};

export default function ForgotPasswordPage() {
  return <ForgotPasswordForm />;
}