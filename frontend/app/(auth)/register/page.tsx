import type { Metadata } from "next";

import { RegisterForm } from "@/components/auth/register-form";

export const metadata: Metadata = {
  title: "Create Business Account | QueueLess",
};

export default function RegisterPage() {
  return <RegisterForm />;
}