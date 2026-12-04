
import Link from "next/link";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Check Your Email",
  robots: {
    index: false,
    follow: false,
  },
};

export default async function VerificationSentPage({
  searchParams,
}: {
  searchParams: Promise<{
    email?: string;
    templateId?: string;
  }>;
}) {
  const { email, templateId } = await searchParams;

  return (
    <main className="flex min-h-screen items-center justify-center px-5 py-10">
      <section className="ql-card w-full max-w-md p-7 text-center sm:p-9">
        <div className="mx-auto flex size-14 items-center justify-center rounded-full bg-primary/10 text-primary">
          <span className="material-symbols-outlined text-3xl">
            mark_email_unread
          </span>
        </div>

        <h1 className="mt-5 font-headline text-xl font-bold">
          Check your email
        </h1>

        <p className="mt-2 text-sm leading-6 text-muted">
          If the address is eligible, a verification link will
          arrive shortly.
        </p>

        {email ? (
          <div className="mt-5 rounded-lg bg-surface-muted p-4">
            <p className="text-xs text-muted">
              Verification requested for
            </p>

            <p className="mt-1 break-all text-sm font-semibold">
              {email}
            </p>
          </div>
        ) : null}

        <p className="mt-5 text-xs leading-5 text-muted">
          Open the verification link in the email to activate
          your password-free customer account. Check your spam
          folder if it does not arrive.
        </p>

        {templateId ? (
          <Link
            href={`/q/${templateId}`}
            className="ql-button ql-button-secondary mt-6 w-full"
          >
            Return to queue
          </Link>
        ) : (
          <Link
            href="/"
            className="ql-button ql-button-secondary mt-6 w-full"
          >
            Return to QueueLess
          </Link>
        )}
      </section>
    </main>
  );
}
