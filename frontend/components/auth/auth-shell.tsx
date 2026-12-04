
import Link from "next/link";
import type { ReactNode } from "react";

import { ThemeSwitcher } from "@/components/theme/theme-switcher";

export function AuthShell({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <main className="min-h-screen bg-[#FAF8FF] text-[#131B2E] dark:bg-[#171717] dark:text-[#F5F5F5]">
      <header className="mx-auto flex w-full max-w-7xl items-center justify-between px-5 py-5 sm:px-8">
        <Link
          href="/"
          className="flex items-center gap-2.5"
          aria-label="QueueLess home"
        >
          <span className="material-symbols-outlined text-3xl text-[#00288E] dark:text-[#93B4FF]">
            confirmation_number
          </span>

          <span className="font-display text-xl font-bold tracking-tight">
            QueueLess
          </span>
        </Link>

        <ThemeSwitcher />
      </header>

      <section className="mx-auto flex w-full max-w-7xl justify-center px-4 pb-12 pt-8 sm:px-8 sm:pt-12">
        <div className="w-full max-w-[480px]">
          {children}
        </div>
      </section>

      <footer className="px-5 pb-8 text-center text-sm text-[#747B8B] dark:text-[#A3A3A3]">
        © {new Date().getFullYear()} QueueLess. All rights reserved.
      </footer>
    </main>
  );
}
