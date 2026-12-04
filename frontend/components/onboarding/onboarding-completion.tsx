"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import {
  apiRequest,
  ApiError,
} from "@/lib/api/client";

interface Business {
  id: string;
  name: string;
  category: string;
  address: string | null;
}

export function OnboardingCompletion() {
  const [business, setBusiness] = useState<Business | null>(
    null,
  );

  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;

    async function loadBusiness() {
      try {
        const result = await apiRequest<Business>(
          "/businesses/me",
          {
            method: "GET",
          },
        );

        if (active) {
          setBusiness(result);
        }
      } catch (error) {
        if (active) {
          setError(
            error instanceof ApiError
              ? error.message
              : "Unable to load your business profile.",
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    void loadBusiness();

    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#FAF8FF] dark:bg-[#171717]">
        <div className="size-9 animate-spin rounded-full border-4 border-[#E1E1F2] border-t-[#00288E] dark:border-[#454545] dark:border-t-[#93B4FF]" />
      </main>
    );
  }

  if (error || !business) {
    return (
      <main className="mx-auto max-w-xl px-5 py-20 text-center">
        <h1 className="font-display text-2xl font-bold">
          We couldn't load your business profile
        </h1>

        <p className="mt-3 text-sm text-[#747B8B] dark:text-[#A3A3A3]">
          {error || "Please try again."}
        </p>

        <Link
          href="/onboarding"
          className="mt-6 inline-flex rounded-lg bg-[#00288E] px-5 py-3 text-sm font-semibold text-white dark:bg-[#93B4FF] dark:text-[#0A1E5E]"
        >
          Return to onboarding
        </Link>
      </main>
    );
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#FAF8FF] px-5 py-12 text-[#131B2E] dark:bg-[#171717] dark:text-[#F5F5F5]">
      <section className="w-full max-w-xl rounded-xl border border-[#E1E1F2] bg-white p-7 text-center shadow-sm dark:border-[#353535] dark:bg-[#222222] sm:p-10">
        <div className="mx-auto flex size-16 items-center justify-center rounded-full bg-teal-50 text-teal-700 dark:bg-teal-950/40 dark:text-teal-300">
          <span className="material-symbols-outlined text-4xl">
            check_circle
          </span>
        </div>

        <h1 className="mt-6 font-display text-2xl font-bold tracking-tight sm:text-3xl">
          {business.name} is ready
        </h1>

        <p className="mt-3 text-sm leading-6 text-[#747B8B] dark:text-[#A3A3A3]">
          Your business profile is active. You can now create queues, configure schedules, and start serving customers.
        </p>

        <div className="mt-8 rounded-lg bg-[#F2F3FF] p-5 text-left dark:bg-[#292929]">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#747B8B] dark:text-[#A3A3A3]">
            Business profile
          </p>

          <p className="mt-3 font-semibold">
            {business.name}
          </p>

          <p className="mt-1 text-sm text-[#747B8B] dark:text-[#A3A3A3]">
            {business.category}
          </p>

          {business.address && (
            <p className="mt-3 text-sm text-[#747B8B] dark:text-[#A3A3A3]">
              {business.address}
            </p>
          )}
        </div>

        <Link
          href="/dashboard"
          className="mt-8 flex w-full items-center justify-center rounded-lg bg-[#00288E] px-5 py-3.5 text-sm font-semibold text-white transition hover:bg-[#1E40AF] dark:bg-[#93B4FF] dark:text-[#0A1E5E] dark:hover:bg-[#B5CCFF]"
        >
          Go to dashboard
        </Link>
      </section>
    </main>
  );
}