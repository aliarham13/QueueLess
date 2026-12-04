
"use client";

import { useEffect, useState } from "react";

export function QueueShareLink({
  templateId,
}: {
  templateId: string;
}) {
  const [shareUrl, setShareUrl] = useState("");
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setShareUrl(
      `${window.location.origin}/q/${templateId}`,
    );
  }, [templateId]);

  async function copyLink() {
    if (!shareUrl) {
      return;
    }

    setError("");

    try {
      await navigator.clipboard.writeText(shareUrl);
      setCopied(true);

      window.setTimeout(() => {
        setCopied(false);
      }, 2000);
    } catch {
      setError(
        "Unable to copy automatically. Select and copy the link manually.",
      );
    }
  }

  if (!shareUrl) {
    return null;
  }

  return (
    <section className="ql-card mb-5 p-4 sm:p-5">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div className="min-w-0">
          <h2 className="font-semibold">
            Public queue link
          </h2>

          <p className="mt-1 text-xs leading-5 text-muted">
            Share this link with customers so they can view
            the queue and join when it is accepting customers.
          </p>
        </div>

        <div className="flex shrink-0 gap-2">
          <a
            href={shareUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="ql-button ql-button-secondary min-h-9 px-3 py-2 text-xs"
          >
            Open page
          </a>

          <button
            type="button"
            onClick={() => void copyLink()}
            className="ql-button ql-button-primary min-h-9 px-3 py-2 text-xs"
          >
            <span className="material-symbols-outlined text-base">
              {copied ? "check" : "content_copy"}
            </span>

            {copied ? "Copied" : "Copy link"}
          </button>
        </div>
      </div>

      <div className="mt-4 rounded-lg border border-border bg-surface-muted px-3 py-2.5">
        <p className="break-all text-xs text-muted">
          {shareUrl}
        </p>
      </div>

      {error ? (
        <p role="alert" className="mt-2 text-xs text-danger">
          {error}
        </p>
      ) : null}
    </section>
  );
}
