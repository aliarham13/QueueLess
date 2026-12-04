
"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import {
  apiRequest,
  ApiError,
  type ApiMessage,
} from "@/lib/api/client";

type VerificationStatus = "loading" | "verified" | "error";

export function VerifyEmail() {
  const [status, setStatus] = useState<VerificationStatus>("loading");
  const [message, setMessage] = useState("");

  const requestStarted = useRef(false);

  useEffect(() => {
    if (requestStarted.current) return;

    requestStarted.current = true;

    async function verify() {
      const params = new URLSearchParams(window.location.search);
      const token = params.get("token");

      if (!token) {
        setStatus("error");
        setMessage("The verification link is missing or invalid.");
        return;
      }

      try {
        const response = await apiRequest<ApiMessage>(
          "/auth/verify-email",
          {
            method: "POST",
            authenticated: false,
            body: JSON.stringify({ token }),
          },
        );

        setMessage(response.message);
        setStatus("verified");
      } catch (error) {
        setMessage(
          error instanceof ApiError
            ? error.message
            : "Unable to verify your email address.",
        );

        setStatus("error");
      }
    }

    void verify();
  }, []);

  if (status === "loading") {
    return (
      <div className="rounded-xl border border-[#E1E1F2] bg-white p-8 text-center shadow-sm dark:border-[#353535] dark:bg-[#222222]">
        <div className="mx-auto size-9 animate-spin rounded-full border-4 border-[#E1E1F2] border-t-[#00288E] dark:border-[#454545] dark:border-t-[#93B4FF]" />

        <h1 className="mt-5 font-display text-xl font-bold">
          Verifying your email
        </h1>

        <p className="mt-2 text-sm text-[#747B8B] dark:text-[#A3A3A3]">
          Please wait while we verify your email address.
        </p>
      </div>
    );
  }

  if (status === "verified") {
    return (
      <div className="rounded-xl border border-[#E1E1F2] bg-white p-8 shadow-sm dark:border-[#353535] dark:bg-[#222222]">
        <div className="mb-5 flex size-14 items-center justify-center rounded-full bg-teal-50 text-teal-700 dark:bg-teal-950/40 dark:text-teal-300">
          <span className="material-symbols-outlined text-3xl">
            check_circle
          </span>
        </div>

        <h1 className="font-display text-2xl font-bold">
          Email verified
        </h1>

        <p className="mt-3 text-sm leading-6 text-[#747B8B] dark:text-[#A3A3A3]">
          {message}
        </p>

        <Link
          href="/login"
          className="mt-7 flex w-full items-center justify-center rounded-lg bg-[#00288E] px-5 py-3.5 text-sm font-semibold text-white hover:bg-[#1E40AF] dark:bg-[#93B4FF] dark:text-[#0A1E5E]"
        >
          Continue to sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-[#E1E1F2] bg-white p-8 shadow-sm dark:border-[#353535] dark:bg-[#222222]">
      <div className="mb-5 flex size-14 items-center justify-center rounded-full bg-amber-50 text-amber-700 dark:bg-amber-950/40 dark:text-amber-300">
        <span className="material-symbols-outlined text-3xl">
          link_off
        </span>
      </div>

      <h1 className="font-display text-2xl font-bold">
        Verification link expired or invalid
      </h1>

      <p className="mt-3 text-sm leading-6 text-[#747B8B] dark:text-[#A3A3A3]">
        {message}
      </p>

      <Link
        href="/register"
        className="mt-7 flex w-full items-center justify-center rounded-lg bg-[#00288E] px-5 py-3.5 text-sm font-semibold text-white hover:bg-[#1E40AF] dark:bg-[#93B4FF] dark:text-[#0A1E5E]"
      >
        Return to registration
      </Link>

      <Link
        href="/login"
        className="mt-4 block text-center text-sm font-semibold text-[#00288E] hover:underline dark:text-[#93B4FF]"
      >
        Back to sign in
      </Link>
    </div>
  );
}
