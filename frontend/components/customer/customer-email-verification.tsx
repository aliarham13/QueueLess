
"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import {
  customerApiRequest,
  type CustomerAuthResponse,
} from "@/lib/api/customer-client";

import { useCustomerAuth } from "@/components/customer/customer-auth-provider";

export function CustomerEmailVerification({
  token,
}: {
  token: string;
}) {
  const router = useRouter();

  const { acceptAuthentication } = useCustomerAuth();

  const startedRef = useRef(false);

  const [status, setStatus] = useState<
    "verifying" | "success" | "error"
  >("verifying");

  const [error, setError] = useState("");

  useEffect(() => {
    if (startedRef.current) {
      return;
    }

    startedRef.current = true;

    async function verify() {
      if (!token) {
        setStatus("error");
        setError(
          "The verification link is missing its token.",
        );
        return;
      }

      try {
        const response =
          await customerApiRequest<CustomerAuthResponse>(
            "/customers/auth/email/verify",
            {
              method: "POST",
              authenticated: false,
              retryOnUnauthorized: false,
              body: JSON.stringify({
                token,
              }),
            },
          );

        acceptAuthentication(response);

        setStatus("success");

        const pendingTemplateId = sessionStorage.getItem(
          "queueless_pending_template_id",
        );

        if (pendingTemplateId) {
          sessionStorage.removeItem(
            "queueless_pending_template_id",
          );

          router.replace(`/q/${pendingTemplateId}`);
        } else {
          router.replace("/customer/tickets");
        }
      } catch (verificationError) {
        setStatus("error");

        setError(
          verificationError instanceof Error
            ? verificationError.message
            : "Email verification failed.",
        );
      }
    }

    void verify();
  }, [token, acceptAuthentication, router]);

  return (
    <main className="flex min-h-screen items-center justify-center px-5 py-10">
      <section className="ql-card w-full max-w-md p-7 text-center sm:p-9">
        {status === "verifying" ? (
          <>
            <div className="mx-auto flex size-14 items-center justify-center rounded-full bg-primary/10 text-primary">
              <span className="size-6 animate-spin rounded-full border-2 border-current border-t-transparent" />
            </div>

            <h1 className="mt-5 font-headline text-xl font-bold">
              Verifying your email
            </h1>

            <p className="mt-2 text-sm leading-6 text-muted">
              Please wait while we securely verify your email
              address and create your customer session.
            </p>
          </>
        ) : null}

        {status === "success" ? (
          <>
            <div className="mx-auto flex size-14 items-center justify-center rounded-full bg-success/10 text-success">
              <span className="material-symbols-outlined text-3xl">
                check_circle
              </span>
            </div>

            <h1 className="mt-5 font-headline text-xl font-bold">
              Email verified
            </h1>

            <p className="mt-2 text-sm leading-6 text-muted">
              Your customer account is ready. Redirecting you
              now...
            </p>
          </>
        ) : null}

        {status === "error" ? (
          <>
            <div className="mx-auto flex size-14 items-center justify-center rounded-full bg-danger/10 text-danger">
              <span className="material-symbols-outlined text-3xl">
                error_outline
              </span>
            </div>

            <h1 className="mt-5 font-headline text-xl font-bold">
              Verification failed
            </h1>

            <p className="mt-2 text-sm leading-6 text-danger">
              {error}
            </p>

            <p className="mt-3 text-sm leading-6 text-muted">
              The link may have expired or already been used.
              Return to the queue and request a new verification
              link.
            </p>

            <Link
              href="/"
              className="ql-button ql-button-primary mt-6 w-full"
            >
              Return to QueueLess
            </Link>
          </>
        ) : null}
      </section>
    </main>
  );
}
