
"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import {
  AuthField,
  FormError,
  PasswordField,
} from "@/components/auth/auth-field";

import {
  apiRequest,
  ApiError,
} from "@/lib/api/client";

export function LoginForm() {
  const router = useRouter();
  const { login } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setError("");
    setLoading(true);

    try {
      await login({
        email: email.trim().toLowerCase(),
        password,
      });

      try {
        await apiRequest("/businesses/me", {
          method: "GET",
        });

        router.replace("/dashboard");
      } catch (businessError) {
        if (
          businessError instanceof ApiError &&
          businessError.status === 404
        ) {
          router.replace("/onboarding");
          return;
        }

        throw businessError;
      }
    } catch (error) {
      setError(
        error instanceof ApiError
          ? error.message
          : "Unable to sign in. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rounded-xl border border-[#E1E1F2] bg-white p-6 shadow-sm dark:border-[#353535] dark:bg-[#222222] sm:p-8">
      <div className="mb-7">
        <h1 className="font-display text-2xl font-bold tracking-tight sm:text-3xl">
          Sign in to QueueLess
        </h1>

        <p className="mt-2 text-sm leading-6 text-[#747B8B] dark:text-[#A3A3A3]">
          Access your business operations workspace.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-5">
        <FormError message={error} />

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

        <div className="space-y-2">
          <div className="flex justify-end">
            <Link
              href="/forgot-password"
              className="text-sm font-semibold text-[#00288E] hover:underline dark:text-[#93B4FF]"
            >
              Forgot password?
            </Link>
          </div>

          <PasswordField
            id="password"
            label="Password"
            value={password}
            onChange={setPassword}
            autoComplete="current-password"
            required={true}
          />
        </div>

        <button
          type="submit"
          disabled={loading}
          className="flex w-full items-center justify-center rounded-lg bg-[#00288E] px-5 py-3.5 text-sm font-semibold text-white transition hover:bg-[#1E40AF] disabled:cursor-not-allowed disabled:opacity-60 dark:bg-[#93B4FF] dark:text-[#0A1E5E] dark:hover:bg-[#B5CCFF]"
        >
          {loading ? "Signing in..." : "Sign In"}
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-[#747B8B] dark:text-[#A3A3A3]">
        New to QueueLess?{" "}
        <Link
          href="/register"
          className="font-semibold text-[#00288E] hover:underline dark:text-[#93B4FF]"
        >
          Create an account
        </Link>
      </p>
    </div>
  );
}
