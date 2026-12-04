"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import {
  apiRequest,
  ApiError,
  type ApiMessage,
} from "@/lib/api/client";

import {
  AuthField,
  FormError,
  PasswordField,
} from "@/components/auth/auth-field";

export function RegisterForm() {
  const router = useRouter();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [acceptedTerms, setAcceptedTerms] = useState(false);

  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");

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

    if (!acceptedTerms) {
      setError("Please accept the Terms of Service and Privacy Policy.");
      return;
    }

    setLoading(true);

    try {
      const normalizedEmail = email.trim().toLowerCase();

      await apiRequest<ApiMessage>("/auth/register", {
        method: "POST",
        authenticated: false,
        body: JSON.stringify({
          full_name: fullName.trim(),
          email: normalizedEmail,
          password,
        }),
      });

      router.push(
        `/verification-sent?email=${encodeURIComponent(normalizedEmail)}`,
      );
    } catch (error) {
      setError(
        error instanceof ApiError
          ? error.message
          : "Unable to create your account. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rounded-xl border border-[#E1E1F2] bg-white p-6 shadow-sm dark:border-[#353535] dark:bg-[#222222] sm:p-8">
      <div className="mb-7">
        <h1 className="font-display text-2xl font-bold tracking-tight sm:text-3xl">
          Create your business account
        </h1>

        <p className="mt-2 text-sm leading-6 text-[#747B8B] dark:text-[#A3A3A3]">
          Set up QueueLess for your clinic, desk, or service center.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-5">
        <FormError message={error} />

        <AuthField
          id="full-name"
          label="Full name"
          type="text"
          placeholder="Enter your full name"
          autoComplete="name"
          value={fullName}
          onChange={(event) => setFullName(event.target.value)}
          minLength={2}
          maxLength={120}
          required
        />

        <AuthField
          id="email"
          label="Work email"
          type="email"
          placeholder="name@organization.org"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          maxLength={254}
          helperText="We'll send an email verification link."
          required
        />

        <PasswordField
          id="password"
          label="Password"
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          helperText="Use at least 8 characters, one number, and one special character."
          minLength={8}
          showStrength
        />

        <PasswordField
          id="confirm-password"
          label="Confirm password"
          value={confirmPassword}
          onChange={setConfirmPassword}
          autoComplete="new-password"
          minLength={8}
        />

        <label className="flex items-start gap-3 text-sm leading-6 text-[#555D6F] dark:text-[#B8B8B8]">
          <input
            type="checkbox"
            checked={acceptedTerms}
            onChange={(event) => setAcceptedTerms(event.target.checked)}
            className="mt-1 size-4 shrink-0 accent-[#00288E] dark:accent-[#93B4FF]"
          />

          <span>
            I agree to the Terms of Service and Privacy Policy.
          </span>
        </label>

        <button
          type="submit"
          disabled={loading}
          className="flex w-full items-center justify-center rounded-lg bg-[#00288E] px-5 py-3.5 text-sm font-semibold text-white transition hover:bg-[#1E40AF] disabled:cursor-not-allowed disabled:opacity-60 dark:bg-[#93B4FF] dark:text-[#0A1E5E] dark:hover:bg-[#B5CCFF]"
        >
          {loading ? "Creating account..." : "Create Business Account"}
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-[#747B8B] dark:text-[#A3A3A3]">
        Already have an account?{" "}
        <Link
          href="/login"
          className="font-semibold text-[#00288E] hover:underline dark:text-[#93B4FF]"
        >
          Sign in
        </Link>
      </p>
    </div>
  );
}