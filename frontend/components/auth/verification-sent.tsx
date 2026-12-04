
"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import {
  apiRequest,
  ApiError,
  type ApiMessage,
} from "@/lib/api/client";

import { FormError, FormSuccess } from "@/components/auth/auth-field";

export function VerificationSent() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setEmail(params.get("email") ?? "");
  }, []);

  async function resendVerification() {
    if (!email) {
      setError("Your email address is missing. Please register again.");
      return;
    }

    setError("");
    setSuccess("");
    setLoading(true);

    try {
      const response = await apiRequest<ApiMessage>(
        "/auth/resend-verification",
        {
          method: "POST",
          authenticated: false,
          body: JSON.stringify({ email }),
        },
      );

      setSuccess(response.message);
    } catch (error) {
      setError(
        error instanceof ApiError
          ? error.message
          : "Unable to resend the verification email.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rounded-xl border border-[#E1E1F2] bg-white p-6 shadow-sm dark:border-[#353535] dark:bg-[#222222] sm:p-8">
      <div className="mb-6 flex size-14 items-center justify-center rounded-full bg-[#EAF0FF] text-[#00288E] dark:bg-[#1E293B] dark:text-[#93B4FF]">
        <span className="material-symbols-outlined text-3xl">
          mark_email_read
        </span>
      </div>

      <h1 className="font-display text-2xl font-bold tracking-tight sm:text-3xl">
        Check your inbox
      </h1>

      <p className="mt-3 text-sm leading-6 text-[#747B8B] dark:text-[#A3A3A3]">
        We sent a verification link via AWS SES to{" "}
        <strong className="break-all text-[#131B2E] dark:text-[#F5F5F5]">
          {email || "your email address"}
        </strong>.
      </p>

      <div className="mt-6 rounded-lg bg-[#F2F3FF] p-4 dark:bg-[#292929]">
        <p className="text-sm font-semibold">Next steps</p>

        <ol className="mt-3 list-inside list-decimal space-y-2 text-sm leading-6 text-[#555D6F] dark:text-[#B8B8B8]">
          <li>Open the email from QueueLess.</li>
          <li>Click the verification link to activate your account.</li>
          <li>Check your spam or junk folder if you don't see it.</li>
        </ol>
      </div>

      <div className="mt-6 space-y-4">
        <FormError message={error} />
        <FormSuccess message={success} />

        <button
          type="button"
          onClick={resendVerification}
          disabled={loading || !email}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-[#C4C5D5] px-5 py-3 text-sm font-semibold text-[#00288E] transition hover:bg-[#F2F3FF] disabled:cursor-not-allowed disabled:opacity-50 dark:border-[#454545] dark:text-[#93B4FF] dark:hover:bg-[#292929]"
        >
          <span className="material-symbols-outlined text-lg">
            refresh
          </span>

          {loading ? "Sending..." : "Resend Verification Email"}
        </button>

        <Link
          href="/register"
          className="block text-center text-sm font-semibold text-[#00288E] hover:underline dark:text-[#93B4FF]"
        >
          Change email
        </Link>

        <Link
          href="/login"
          className="block text-center text-sm text-[#747B8B] hover:underline dark:text-[#A3A3A3]"
        >
          Back to sign in
        </Link>
      </div>
    </div>
  );
}
