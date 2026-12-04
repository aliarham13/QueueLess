"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  useEffect,
  useState,
  type ReactNode,
} from "react";

import { useAuth } from "@/components/auth/auth-provider";
import { ThemeSwitcher } from "@/components/theme/theme-switcher";
import { apiRequest } from "@/lib/api/client";

interface BusinessProfile {
  name: string;
}

const primaryNavigation = [
  {
    label: "Dashboard",
    icon: "dashboard",
    href: "/dashboard",
    available: true,
  },
  {
    label: "Queues",
    icon: "view_list",
    href: "/queues",
    available: true,
  },
  {
    label: "Live Operations",
    icon: "bolt",
    href: "/operations",
    available: false,
  },
  {
    label: "Schedules",
    icon: "calendar_month",
    href: "/schedules",
    available: false,
  },
  {
    label: "Audit History",
    icon: "history",
    href: "/audit-history",
    available: false,
  },
];

const settingsNavigation = [
  {
    label: "Business Settings",
    icon: "storefront",
    href: "/business-settings",
    available: true,
  },
  {
    label: "Account Settings",
    icon: "manage_accounts",
    href: "/account-settings",
    available: false,
  },
];

function BrandMark() {
  return (
    <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
      <span
        className="material-symbols-outlined text-[21px]"
        aria-hidden="true"
      >
        confirmation_number
      </span>
    </span>
  );
}

function NavigationContent({
  pathname,
  onNavigate,
}: {
  pathname: string;
  onNavigate?: () => void;
}) {
  return (
    <>
      <nav
        aria-label="Business navigation"
        className="flex flex-col gap-1"
      >
        {primaryNavigation.map((item) => {
          const active =
            pathname === item.href ||
            (item.href === "/queues" &&
              pathname.startsWith("/queues/"));

          if (!item.available) {
            return (
              <div
                key={item.href}
                aria-disabled="true"
                title="This section is coming in the next implementation phase."
                className="flex cursor-not-allowed items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-muted-subtle opacity-65"
              >
                <span
                  className="material-symbols-outlined text-[19px]"
                  aria-hidden="true"
                >
                  {item.icon}
                </span>

                <span className="flex-1">{item.label}</span>

                <span className="text-[9px] font-semibold uppercase tracking-wide">
                  Soon
                </span>
              </div>
            );
          }

          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              aria-current={active ? "page" : undefined}
              className={[
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold transition-all duration-200",
                active
                  ? "bg-primary/10 text-primary dark:bg-primary/15"
                  : "text-muted hover:bg-surface hover:text-foreground",
              ].join(" ")}
            >
              <span
                className="material-symbols-outlined text-[19px]"
                aria-hidden="true"
              >
                {item.icon}
              </span>

              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="mt-6 border-t border-border pt-5">
        <p className="mb-2 px-3 text-[10px] font-bold uppercase tracking-[0.14em] text-muted-subtle">
          Settings
        </p>

        <nav
          aria-label="Settings navigation"
          className="flex flex-col gap-1"
        >
        {settingsNavigation.map((item) => {
        const active = pathname === item.href;

        if (!item.available) {
            return (
            <div
                key={item.href}
                aria-disabled="true"
                title="This section is coming in the next implementation phase."
                className="flex cursor-not-allowed items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-muted-subtle opacity-65"
            >
                <span
                className="material-symbols-outlined text-[19px]"
                aria-hidden="true"
                >
                {item.icon}
                </span>

                <span className="flex-1">{item.label}</span>

                <span className="text-[9px] font-semibold uppercase tracking-wide">
                Soon
                </span>
            </div>
            );
        }

        return (
            <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={[
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold transition-all duration-200",
                active
                ? "bg-primary/10 text-primary dark:bg-primary/15"
                : "text-muted hover:bg-surface hover:text-foreground",
            ].join(" ")}
            >
            <span
                className="material-symbols-outlined text-[19px]"
                aria-hidden="true"
            >
                {item.icon}
            </span>

            {item.label}
            </Link>
        );
        })}
        </nav>
      </div>
    </>
  );
}

export function BusinessAppShell({
  children,
}: {
  children: ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();

  const { user, logout } = useAuth();

  const [businessName, setBusinessName] = useState(
    "Business workspace",
  );

  const [mobileNavigationOpen, setMobileNavigationOpen] =
    useState(false);

  const [accountMenuOpen, setAccountMenuOpen] =
    useState(false);

  const [loggingOut, setLoggingOut] = useState(false);

  const isOnboardingRoute =
    pathname.startsWith("/onboarding");

  useEffect(() => {
    if (isOnboardingRoute) {
      return;
    }

    let active = true;

    async function loadBusinessName() {
      try {
        const business =
          await apiRequest<BusinessProfile>(
            "/businesses/me",
            {
              method: "GET",
            },
          );

        if (active) {
          setBusinessName(business.name);
        }
      } catch {
        if (active) {
          setBusinessName("Business workspace");
        }
      }
    }

    void loadBusinessName();

    const handleBusinessProfileUpdate = () => {
    void loadBusinessName();
    };

    window.addEventListener(
    "queueless:business-profile-updated",
    handleBusinessProfileUpdate,
    );

    return () => {
    active = false;

    window.removeEventListener(
        "queueless:business-profile-updated",
        handleBusinessProfileUpdate,
    );
    };
  }, [isOnboardingRoute]);

  useEffect(() => {
    setMobileNavigationOpen(false);
    setAccountMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!mobileNavigationOpen && !accountMenuOpen) {
      return;
    }

    function handleEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMobileNavigationOpen(false);
        setAccountMenuOpen(false);
      }
    }

    window.addEventListener("keydown", handleEscape);

    return () => {
      window.removeEventListener(
        "keydown",
        handleEscape,
      );
    };
  }, [mobileNavigationOpen, accountMenuOpen]);

  if (isOnboardingRoute) {
    return <>{children}</>;
  }

    const pageTitle =
    pathname === "/dashboard"
        ? "Dashboard"
        : pathname === "/business-settings"
        ? "Business Settings"
        : pathname.startsWith("/queues")
            ? "Queues"
            : "Workspace";

  const initials = (user?.full_name ?? "QueueLess")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");

  async function handleLogout() {
    if (loggingOut) {
      return;
    }

    setLoggingOut(true);

    try {
      await logout();
      router.replace("/login");
    } finally {
      setLoggingOut(false);
      setAccountMenuOpen(false);
    }
  }

  const sidebar = (
    <div className="flex h-full flex-col justify-between bg-surface-muted p-4">
      <div>
        <Link
          href="/dashboard"
          onClick={() =>
            setMobileNavigationOpen(false)
          }
          className="mb-8 flex items-center gap-3 rounded-lg px-2 py-1 transition-opacity hover:opacity-80"
        >
          <BrandMark />

          <span className="min-w-0">
            <span className="block font-headline text-base font-bold tracking-tight">
              QueueLess
            </span>

            <span className="block max-w-[165px] truncate text-xs text-muted">
              {businessName}
            </span>
          </span>
        </Link>

        <p className="mb-2 px-3 text-[10px] font-bold uppercase tracking-[0.14em] text-muted-subtle">
          Workspace
        </p>

        <NavigationContent
          pathname={pathname}
          onNavigate={() =>
            setMobileNavigationOpen(false)
          }
        />
      </div>

      <div className="border-t border-border pt-4">
        <div className="flex items-center gap-3 rounded-lg px-2 py-2">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-bold text-primary">
            {initials || "QL"}
          </span>

          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-semibold">
              {user?.full_name ?? "QueueLess user"}
            </span>

            <span className="block truncate text-xs text-muted">
              {user?.email ?? ""}
            </span>
          </span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-background text-foreground lg:grid lg:grid-cols-[240px_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-screen border-r border-border lg:block">
        {sidebar}
      </aside>

      {mobileNavigationOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            type="button"
            aria-label="Close navigation"
            onClick={() =>
              setMobileNavigationOpen(false)
            }
            className="absolute inset-0 bg-black/45 backdrop-blur-[2px]"
          />

          <aside className="relative z-10 h-full w-[min(82vw,300px)] animate-[ql-page-enter_200ms_ease-out] border-r border-border shadow-2xl">
            {sidebar}
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-col">
        <header className="ql-glass sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-border px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation menu"
              aria-expanded={mobileNavigationOpen}
              onClick={() =>
                setMobileNavigationOpen(true)
              }
              className="ql-button ql-button-secondary size-9 min-h-9 shrink-0 p-0 lg:hidden"
            >
              <IconMenu />
            </button>

            <h1 className="truncate font-headline text-lg font-semibold sm:text-xl">
              {pageTitle}
            </h1>
          </div>

          <div className="flex shrink-0 items-center gap-2 sm:gap-3">
            <ThemeSwitcher />

            <div className="relative">
              <button
                type="button"
                aria-expanded={accountMenuOpen}
                aria-haspopup="menu"
                onClick={() =>
                  setAccountMenuOpen((open) => !open)
                }
                className="flex items-center gap-2 rounded-full border border-border bg-surface px-1.5 py-1.5 transition-all duration-200 hover:bg-surface-muted sm:pr-3"
              >
                <span className="flex size-7 items-center justify-center rounded-full bg-primary text-[10px] font-bold text-primary-foreground">
                  {initials || "QL"}
                </span>

                <span className="hidden max-w-32 truncate text-xs font-semibold sm:block">
                  {user?.full_name ?? "Account"}
                </span>

                <span
                  className="material-symbols-outlined hidden text-base text-muted sm:block"
                  aria-hidden="true"
                >
                  expand_more
                </span>
              </button>

              {accountMenuOpen ? (
                <div
                  role="menu"
                  className="absolute right-0 top-full z-40 mt-2 w-60 origin-top-right animate-[ql-page-enter_150ms_ease-out] rounded-xl border border-border bg-surface p-2 shadow-xl"
                >
                  <div className="border-b border-border px-3 py-2">
                    <p className="truncate text-sm font-semibold">
                      {user?.full_name}
                    </p>

                    <p className="truncate text-xs text-muted">
                      {user?.email}
                    </p>
                  </div>

                  <button
                    type="button"
                    role="menuitem"
                    disabled={loggingOut}
                    onClick={handleLogout}
                    className="ql-button mt-1 min-h-10 w-full justify-start rounded-lg px-3 py-2 text-left text-sm font-semibold text-danger hover:bg-danger/10"
                  >
                    <span
                      className="material-symbols-outlined text-lg"
                      aria-hidden="true"
                    >
                      logout
                    </span>

                    {loggingOut
                      ? "Signing out..."
                      : "Sign out"}
                  </button>
                </div>
              ) : null}
            </div>
          </div>
        </header>

        {children}
      </div>
    </div>
  );
}

function IconMenu() {
  return (
    <span
      className="material-symbols-outlined text-xl"
      aria-hidden="true"
    >
      menu
    </span>
  );
}