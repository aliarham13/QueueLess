
"use client";

import { useEffect, type ReactNode } from "react";
import { useRouter } from "next/navigation";

import { useAuth } from "@/components/auth/auth-provider";

export function ProtectedRoute({
  children,
}: {
  children: ReactNode;
}) {
  const router = useRouter();
  const { status } = useAuth();

  useEffect(() => {
    if (status === "unauthenticated") {
      router.replace("/login");
    }
  }, [status, router]);

  if (status === "loading" || status === "unauthenticated") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#FAF8FF] dark:bg-[#171717]">
        <div className="size-9 animate-spin rounded-full border-4 border-[#E1E1F2] border-t-[#00288E] dark:border-[#454545] dark:border-t-[#93B4FF]" />
      </main>
    );
  }

  return children;
}
