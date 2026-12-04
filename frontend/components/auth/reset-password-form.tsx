"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import {
  apiRequest,
  ApiError,
  type ApiMessage,
} from "@/lib/api/client";

import {
  FormError,
  FormSuccess,
  PasswordField,
} from "@/components/auth/auth-field";

export function ResetPasswordForm() {
  const router = useRouter();

  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setToken(params.get("token") ?? "");
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setError("");
    setSuccess("");

    if (!token) {
      setError("The password reset link is missing or invalid.");
      return;
    }

    if (password.length < 8) {
      setError("Your password must contain at least 8 characters.");
      return;
    }

    if (password.length > 128) {
      setError("Your password must not exceed 128 characters.");
      return;
    }

    if (!/[0-9]/.test(password)) {
      setError("Your password must contain at least one numeric digit.");
      return;
    }

    if (!/[\p{P}\p{S}]/u.test(password)) {
      setError("Your password must contain at least one special character.");
      return;
    }

    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);

    try {
      const response = await apiRequest<ApiMessage>(
        "/auth/reset-password",
        {
          method: "POST",
          authenticated: false,
          body: JSON.stringify({
            token,
            password,
          }),
        },
      );

      setSuccess(response.message);

      window.setTimeout(() => {
        router.replace("/login");
      }, 1800);
    } catch (error) {
      setError(
        error instanceof ApiError
          ? error.message
          : "Unable to reset your password. Please request a new link.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rounded-xl border border-[#E1E1F2] bg-white p-6 shadow-sm dark:border-[#353535] dark:bg-[#222222] sm:p-8">
      <div className="mb-7">
        <h1 className="font-display text-2xl font-bold tracking-tight sm:text-3xl">
          Set a new password
        </h1>

        <p className="mt-2 text-sm leading-6 text-[#747B8B] dark:text-[#A3A3A3]">
          Choose a new password for your QueueLess account.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-5">
        <FormError message={error} />
        <FormSuccess message={success} />

        <PasswordField
          id="new-password"
          label="New password"
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          helperText="Use at least 8 characters, one number, and one special character."
          minLength={8}
          showStrength
        />

        <PasswordField
          id="confirm-password"
          label="Confirm new password"
          value={confirmPassword}
          onChange={setConfirmPassword}
          autoComplete="new-password"
          minLength={8}
        />

        <button
          type="submit"
          disabled={loading || !token || Boolean(success)}
          className="flex w-full items-center justify-center rounded-lg bg-[#00288E] px-5 py-3.5 text-sm font-semibold text-white transition hover:bg-[#1E40AF] disabled:cursor-not-allowed disabled:opacity-60 dark:bg-[#93B4FF] dark:text-[#0A1E5E] dark:hover:bg-[#B5CCFF]"
        >
          {loading ? "Updating..." : "Update Password"}
        </button>
      </form>

      <div className="mt-6 text-center">
        <Link
          href="/login"
          className="text-sm font-semibold text-[#00288E] hover:underline dark:text-[#93B4FF]"
        >
          Back to sign in
        </Link>
      </div>
    </div>
  );
}