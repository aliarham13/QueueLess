
"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import {
  apiRequest,
  ApiError,
  type ApiMessage,
} from "@/lib/api/client";

import {
  AuthField,
  FormError,
  FormSuccess,
} from "@/components/auth/auth-field";

export function ForgotPasswordForm() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setError("");
    setSuccess("");
    setLoading(true);

    try {
      const response = await apiRequest<ApiMessage>(
        "/auth/forgot-password",
        {
          method: "POST",
          authenticated: false,
          body: JSON.stringify({
            email: email.trim().toLowerCase(),
          }),
        },
      );

      setSuccess(response.message);
    } catch (error) {
      setError(
        error instanceof ApiError
          ? error.message
          : "Unable to process your request. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rounded-xl border border-[#E1E1F2] bg-white p-6 shadow-sm dark:border-[#353535] dark:bg-[#222222] sm:p-8">
      <div className="mb-7">
        <div className="mb-5 flex size-12 items-center justify-center rounded-xl bg-[#EAF0FF] text-[#00288E] dark:bg-[#1E293B] dark:text-[#93B4FF]">
          <span className="material-symbols-outlined text-2xl">
            lock_reset
          </span>
        </div>

        <h1 className="font-display text-2xl font-bold tracking-tight sm:text-3xl">
          Forgot your password?
        </h1>

        <p className="mt-2 text-sm leading-6 text-[#747B8B] dark:text-[#A3A3A3]">
          Enter your registered email address and we'll send you a password reset link.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-5">
        <FormError message={error} />
        <FormSuccess message={success} />

        <AuthField
          id="email"
          label="Email address"
          type="email"
          placeholder="name@organization.org"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          required
        />

        <button
          type="submit"
          disabled={loading}
          className="flex w-full items-center justify-center rounded-lg bg-[#00288E] px-5 py-3.5 text-sm font-semibold text-white transition hover:bg-[#1E40AF] disabled:cursor-not-allowed disabled:opacity-60 dark:bg-[#93B4FF] dark:text-[#0A1E5E] dark:hover:bg-[#B5CCFF]"
        >
          {loading ? "Sending..." : "Send Reset Link"}
        </button>
      </form>

      <div className="mt-6 text-center">
        <Link
          href="/login"
          className="inline-flex items-center gap-2 text-sm font-semibold text-[#00288E] hover:underline dark:text-[#93B4FF]"
        >
          <span className="material-symbols-outlined text-lg">
            arrow_back
          </span>
          Back to sign in
        </Link>
      </div>
    </div>
  );
}
