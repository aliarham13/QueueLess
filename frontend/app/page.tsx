
import Link from "next/link";

import { ThemeSwitcher } from "@/components/theme/theme-switcher";

const workflowSteps = [
  {
    number: "01",
    icon: "calendar_month",
    title: "Create queues and schedules",
    description:
      "Set up service desks with recurring weekday hours or one-time schedules, then share your public link or QR code.",
  },
  {
    number: "02",
    icon: "qr_code_scanner",
    title: "Customers join and verify",
    description:
      "Visitors open your link on their phone, complete email verification, and receive a digital token without installing an app.",
  },
  {
    number: "03",
    icon: "support_agent",
    title: "Call, serve and track live",
    description:
      "Staff manage tokens from the live desk while customers follow their position and waiting time.",
  },
];

const faqs = [
  {
    question: "How do customers verify their identity?",
    answer:
      "Customers enter their email address and confirm through a verification link sent by email. No SMS charges or mobile app downloads are required.",
  },
  {
    question: "Can staff add walk-in customers?",
    answer:
      "Yes. Staff can issue a walk-in token from Live Queue Operations and manage it alongside online customer tickets.",
  },
  {
    question: "What happens when a queue is paused or closed?",
    answer:
      "Pausing suspends queue progression while preserving existing records. Deactivation and revocation communicate the queue's changed status to customers.",
  },
];

function Brand() {
  return (
    <Link href="/" className="flex items-center gap-2">
      <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
        <span className="material-symbols-outlined text-xl">
          confirmation_number
        </span>
      </span>

      <span className="font-headline text-lg font-bold tracking-tight">
        QueueLess
      </span>
    </Link>
  );
}

function DashboardPreview() {
  return (
    <div className="mx-auto mt-14 max-w-6xl rounded-2xl border border-border bg-surface p-2 shadow-2xl">
      <div className="overflow-hidden rounded-xl border border-border bg-background">
        <div className="flex items-center justify-between border-b border-border bg-surface px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <span className="material-symbols-outlined text-lg">
                confirmation_number
              </span>
            </div>

            <div>
              <p className="font-headline text-sm font-semibold">
                Northstar Medical Centre
              </p>
              <p className="text-xs text-muted">
                Business dashboard preview
              </p>
            </div>
          </div>

          <span className="inline-flex items-center gap-2 rounded-full border border-border px-3 py-1.5 text-xs text-muted">
            <span className="h-2 w-2 rounded-full bg-success" />
            Sample data
          </span>
        </div>

        <div className="grid min-h-[340px] grid-cols-1 md:grid-cols-[190px_1fr]">
          <aside className="hidden border-r border-border bg-surface-muted p-4 md:block">
            <p className="mb-4 px-3 text-[10px] font-semibold uppercase tracking-wider text-muted">
              Workspace
            </p>

            {[
              ["dashboard", "Overview"],
              ["view_list", "Queues"],
              ["calendar_month", "Schedules"],
              ["history", "Audit history"],
            ].map(([icon, label], index) => (
              <div
                key={label}
                className={[
                  "mb-1 flex items-center gap-3 rounded-lg px-3 py-2.5 text-xs",
                  index === 0
                    ? "bg-primary/10 font-semibold text-primary"
                    : "text-muted",
                ].join(" ")}
              >
                <span className="material-symbols-outlined text-base">
                  {icon}
                </span>
                {label}
              </div>
            ))}
          </aside>

          <div className="p-4 sm:p-6">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="font-headline text-lg font-semibold">
                  Operations overview
                </p>
                <p className="mt-1 text-xs text-muted">
                  An example of your queue activity
                </p>
              </div>

              <span className="rounded-lg border border-border px-3 py-2 text-xs text-muted">
                Today
              </span>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {[
                ["18", "Waiting", "groups"],
                ["03", "Active queues", "view_list"],
                ["42", "Served today", "task_alt"],
              ].map(([value, label, icon]) => (
                <div
                  key={label}
                  className="rounded-xl border border-border bg-surface p-4"
                >
                  <span className="material-symbols-outlined text-muted">
                    {icon}
                  </span>

                  <p className="mt-3 font-mono text-2xl font-semibold">
                    {value}
                  </p>

                  <p className="mt-1 text-xs text-muted">{label}</p>
                </div>
              ))}
            </div>

            <div className="mt-5 rounded-xl border border-border bg-surface p-4">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-semibold">
                    General Consultation
                  </p>
                  <p className="mt-1 text-xs text-muted">
                    6 waiting · Next up: A005
                  </p>
                </div>

                <span className="rounded-full bg-success/10 px-3 py-1 text-xs font-medium text-success">
                  Active
                </span>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
                <div>
                  <p className="text-xs text-muted">Currently serving</p>
                  <p className="mt-1 font-mono text-xl font-semibold">
                    A004
                  </p>
                </div>

                <div>
                  <p className="text-xs text-muted">Next token</p>
                  <p className="mt-1 font-mono text-xl font-semibold text-primary">
                    A005
                  </p>
                </div>

                <span className="rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground">
                  Call next
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function Home() {
  return (
    <>
      <header className="ql-glass sticky top-0 z-40">
        <div className="ql-container flex h-16 items-center justify-between gap-4">
          <Brand />

          <nav
            aria-label="Main navigation"
            className="hidden items-center gap-7 text-sm text-muted md:flex"
          >
            <Link href="#how-it-works" className="hover:text-primary">
              How it works
            </Link>

            <Link href="#features" className="hover:text-primary">
              Features
            </Link>

            <Link
              href="#customer-experience"
              className="hover:text-primary"
            >
              Customer view
            </Link>

            <Link href="#faq" className="hover:text-primary">
              FAQ
            </Link>
          </nav>

          <div className="flex items-center gap-2">
            <ThemeSwitcher />

            <Link
              href="/login"
              className="hidden rounded-lg px-3 py-2 text-sm font-semibold hover:bg-surface-muted sm:inline-flex"
            >
              Sign in
            </Link>

            <Link
              href="/register"
              className="ql-button ql-button-primary"
            >
              Get started
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="ql-container pb-16 pt-20 text-center sm:pt-24">
          <div className="mx-auto max-w-3xl">
            <span className="inline-flex items-center gap-2 rounded-full border border-border bg-surface-muted px-4 py-2 text-xs font-semibold text-secondary">
              <span className="material-symbols-outlined text-base">
                bolt
              </span>
              Real-time queue operations
            </span>

            <h1 className="mt-7 font-display text-4xl font-bold leading-tight tracking-tight sm:text-5xl lg:text-6xl">
              End crowded waiting rooms with digital queues that run
              themselves
            </h1>

            <p className="mx-auto mt-6 max-w-2xl text-base leading-7 text-muted sm:text-lg">
              QueueLess gives clinics, service desks, and support centers
              live token control while customers join through a link or
              QR code and track their turn from any phone.
            </p>

            <div className="mt-8 flex flex-wrap justify-center gap-3">
              <Link
                href="/register"
                className="ql-button ql-button-primary"
              >
                Create business account
                <span className="material-symbols-outlined text-lg">
                  arrow_forward
                </span>
              </Link>

              <Link
                href="#how-it-works"
                className="ql-button ql-button-secondary"
              >
                Explore how it works
              </Link>
            </div>
          </div>

          <DashboardPreview />
        </section>

        <section
          id="how-it-works"
          className="border-y border-border bg-surface-muted py-20"
        >
          <div className="ql-container">
            <div className="mx-auto max-w-2xl text-center">
              <h2 className="font-headline text-3xl font-bold tracking-tight">
                How QueueLess works
              </h2>

              <p className="mt-4 text-base leading-7 text-muted">
                Three straightforward steps from opening a queue to
                serving your next customer.
              </p>
            </div>

            <div className="mt-12 grid gap-5 md:grid-cols-3">
              {workflowSteps.map((step) => (
                <article
                  key={step.number}
                  className="ql-card p-6"
                >
                  <div className="flex items-center justify-between">
                    <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary/10 text-primary">
                      <span className="material-symbols-outlined text-xl">
                        {step.icon}
                      </span>
                    </span>

                    <span className="font-mono text-sm text-muted-subtle">
                      {step.number}
                    </span>
                  </div>

                  <h3 className="mt-6 font-headline text-lg font-semibold">
                    {step.title}
                  </h3>

                  <p className="mt-3 text-sm leading-6 text-muted">
                    {step.description}
                  </p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section id="features" className="ql-container py-20">
          <div className="grid items-center gap-10 md:grid-cols-2">
            <div>
              <p className="text-xs font-semibold uppercase tracking-widest text-primary">
                Built for service teams
              </p>

              <h2 className="mt-4 font-headline text-3xl font-bold tracking-tight">
                Queue operations without the uncertainty
              </h2>

              <p className="mt-4 leading-7 text-muted">
                Manage multiple queues, create schedules, issue
                walk-in tokens and keep your team informed as customer
                activity changes.
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3">
              {[
                ["view_list", "Multiple queues"],
                ["schedule", "Flexible schedules"],
                ["confirmation_number", "Digital tokens"],
                ["sync", "Live updates"],
                ["qr_code_2", "Shareable QR codes"],
                ["history", "Audit history"],
              ].map(([icon, label]) => (
                <div
                  key={label}
                  className="ql-card flex min-h-28 flex-col justify-center gap-3 p-4"
                >
                  <span className="material-symbols-outlined text-2xl text-primary">
                    {icon}
                  </span>

                  <span className="text-sm font-semibold">
                    {label}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section
          id="customer-experience"
          className="border-y border-border bg-surface-muted py-20"
        >
          <div className="ql-container grid items-center gap-10 md:grid-cols-2">
            <div className="mx-auto w-full max-w-sm rounded-2xl border border-border bg-surface p-6 shadow-xl">
              <div className="text-center">
                <p className="text-xs font-semibold uppercase tracking-widest text-muted">
                  Northstar Medical Centre
                </p>

                <p className="mt-6 text-sm text-muted">
                  Your queue token
                </p>

                <p className="mt-2 font-mono text-5xl font-bold tracking-tight text-primary">
                  A005
                </p>

                <span className="mt-4 inline-flex rounded-full bg-success/10 px-3 py-1 text-xs font-semibold text-success">
                  Waiting
                </span>
              </div>

              <div className="mt-8 rounded-xl bg-surface-muted p-4">
                <p className="text-sm font-semibold">
                  3 people ahead of you
                </p>

                <div className="mt-3 h-2 overflow-hidden rounded-full bg-border">
                  <div className="h-full w-2/3 rounded-full bg-primary" />
                </div>

                <p className="mt-3 text-xs text-muted">
                  Estimated wait: approximately 15 minutes
                </p>
              </div>

              <p className="mt-5 text-center text-xs text-muted">
                Example ticket preview
              </p>
            </div>

            <div>
              <p className="text-xs font-semibold uppercase tracking-widest text-primary">
                Customer experience
              </p>

              <h2 className="mt-4 font-headline text-3xl font-bold tracking-tight">
                Built for clarity on every customer&apos;s phone
              </h2>

              <p className="mt-4 leading-7 text-muted">
                Customers get a clear token number, how many people
                are ahead of them, and an honest estimated wait when
                enough information is available.
              </p>
            </div>
          </div>
        </section>

        <section id="faq" className="ql-container py-20">
          <div className="mx-auto max-w-3xl">
            <h2 className="text-center font-headline text-3xl font-bold tracking-tight">
              Frequently asked questions
            </h2>

            <div className="mt-10 space-y-3">
              {faqs.map((faq) => (
                <details
                  key={faq.question}
                  className="ql-card group p-5"
                >
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-semibold">
                    {faq.question}

                    <span className="material-symbols-outlined text-muted transition-transform group-open:rotate-180">
                      expand_more
                    </span>
                  </summary>

                  <p className="mt-4 max-w-2xl leading-7 text-muted">
                    {faq.answer}
                  </p>
                </details>
              ))}
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-border bg-surface-muted py-8">
        <div className="ql-container flex flex-col items-center justify-between gap-4 text-center sm:flex-row sm:text-left">
          <Brand />

          <p className="text-xs text-muted">
            QueueLess — Less waiting. Better experiences.
          </p>
        </div>
      </footer>
    </>
  );
}