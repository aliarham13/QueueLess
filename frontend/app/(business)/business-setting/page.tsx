
"use client";

import {
  useCallback,
  useEffect,
  useState,
  type FormEvent,
} from "react";
import { useRouter } from "next/navigation";

import {
  ApiError,
  apiRequest,
} from "@/lib/api/client";

/* =========================================================
   TYPES
========================================================= */

interface BusinessProfile {
  id: string;
  owner_id: string;
  name: string;
  category: string;
  description: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  address: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

interface BusinessFormValues {
  name: string;
  category: string;
  description: string;
  contact_email: string;
  contact_phone: string;
  address: string;
}

/* =========================================================
   CONSTANTS
========================================================= */

const categories = [
  "Healthcare",
  "Customer Support",
  "Financial Services",
  "Government & Public Desk",
  "Retail & Service",
];

const inputClassName = "ql-input";

const labelClassName =
  "mb-2 block text-xs font-semibold text-foreground";

/* =========================================================
   HELPERS
========================================================= */

function getFormValues(
  business: BusinessProfile,
): BusinessFormValues {
  return {
    name: business.name,
    category: business.category,
    description: business.description ?? "",
    contact_email: business.contact_email ?? "",
    contact_phone: business.contact_phone ?? "",
    address: business.address ?? "",
  };
}

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }

  return "Something went wrong. Please try again.";
}

/* =========================================================
   COMPONENT
========================================================= */

export default function BusinessSettingsPage() {
  const router = useRouter();

  const [business, setBusiness] =
    useState<BusinessProfile | null>(null);

  const [form, setForm] =
    useState<BusinessFormValues | null>(null);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadBusiness = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const response =
        await apiRequest<BusinessProfile>(
          "/businesses/me",
          {
            method: "GET",
          },
        );

      setBusiness(response);
      setForm(getFormValues(response));
    } catch (loadError) {
      if (
        loadError instanceof ApiError &&
        loadError.status === 404
      ) {
        router.replace("/onboarding");
        return;
      }

      setError(getErrorMessage(loadError));
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    void loadBusiness();
  }, [loadBusiness]);

  const isDirty =
    business !== null &&
    form !== null &&
    JSON.stringify(form) !==
      JSON.stringify(getFormValues(business));

  function updateField<K extends keyof BusinessFormValues>(
    field: K,
    value: BusinessFormValues[K],
  ) {
    setForm((current) =>
      current
        ? {
            ...current,
            [field]: value,
          }
        : current,
    );

    setError("");
    setSuccess("");
  }

  function handleDiscard() {
    if (!business) {
      return;
    }

    setForm(getFormValues(business));
    setError("");
    setSuccess("");
  }

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (!form || !business || !isDirty || saving) {
      return;
    }

    const name = form.name.trim();
    const category = form.category.trim();

    if (name.length < 2) {
      setError(
        "Business name must contain at least 2 characters.",
      );
      return;
    }

    if (!category) {
      setError("Please select a business category.");
      return;
    }

    setSaving(true);
    setError("");
    setSuccess("");

    try {
      const response =
        await apiRequest<BusinessProfile>(
          "/businesses/me",
          {
            method: "PATCH",
            body: JSON.stringify({
              name,
              category,
              description:
                form.description.trim() || null,
              contact_email:
                form.contact_email.trim().toLowerCase() ||
                null,
              contact_phone:
                form.contact_phone.trim() || null,
              address:
                form.address.trim() || null,
            }),
          },
        );

      setBusiness(response);
      setForm(getFormValues(response));
      setSuccess("Business profile updated successfully.");

      window.dispatchEvent(
        new Event("queueless:business-profile-updated"),
      );
    } catch (saveError) {
      setError(getErrorMessage(saveError));
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <main className="mx-auto w-full max-w-4xl space-y-6 p-4 sm:p-6 xl:p-8">
        <div className="space-y-2">
          <div className="h-7 w-56 animate-pulse rounded bg-surface-muted" />
          <div className="h-4 w-80 max-w-full animate-pulse rounded bg-surface-muted" />
        </div>

        <div className="h-[520px] animate-pulse rounded-xl border border-border bg-surface" />
      </main>
    );
  }

  if (!business || !form) {
    return (
      <main className="mx-auto flex w-full max-w-3xl flex-1 items-center justify-center p-6">
        <section className="w-full rounded-xl border border-border bg-surface p-8 text-center">
          <span
            className="material-symbols-outlined text-4xl text-danger"
            aria-hidden="true"
          >
            error_outline
          </span>

          <h2 className="mt-4 font-headline text-xl font-semibold">
            Business profile unavailable
          </h2>

          <p className="mt-2 text-sm leading-6 text-muted">
            {error ||
              "We couldn't load your business profile."}
          </p>

          <button
            type="button"
            onClick={() => void loadBusiness()}
            className="ql-button ql-button-primary mt-6"
          >
            Try again
          </button>
        </section>
      </main>
    );
  }

  const availableCategories = categories.includes(
    form.category,
  )
    ? categories
    : [...categories, form.category];

  return (
    <main className="mx-auto w-full max-w-4xl space-y-6 p-4 sm:p-6 xl:p-8">
      <section>
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="font-headline text-2xl font-bold tracking-tight sm:text-3xl">
            Business Profile
          </h2>

          <span
            className={[
              "rounded-full px-2.5 py-1 text-[11px] font-semibold",
              business.is_active
                ? "bg-success/10 text-success"
                : "bg-warning/10 text-warning",
            ].join(" ")}
          >
            {business.is_active ? "Active" : "Inactive"}
          </span>
        </div>

        <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
          Manage the public business information customers
          see when they open your queue links.
        </p>
      </section>

      <form
        onSubmit={handleSubmit}
        className="ql-card flex flex-col gap-6 p-4 sm:p-6 lg:p-8"
      >
        {error ? (
          <div
            role="alert"
            className="rounded-lg border border-danger/20 bg-danger/10 px-4 py-3 text-sm leading-6 text-danger"
          >
            {error}
          </div>
        ) : null}

        {success ? (
          <div
            role="status"
            className="rounded-lg border border-success/20 bg-success/10 px-4 py-3 text-sm leading-6 text-success"
          >
            {success}
          </div>
        ) : null}

        <div>
          <h3 className="text-sm font-semibold">
            Business information
          </h3>

          <p className="mt-1 text-xs leading-5 text-muted">
            Keep your business details accurate and up to date.
          </p>
        </div>

        <div className="grid gap-5 sm:grid-cols-2">
          <label>
            <span className={labelClassName}>
              Business name
            </span>

            <input
              type="text"
              value={form.name}
              onChange={(event) =>
                updateField("name", event.target.value)
              }
              className={inputClassName}
              placeholder="Enter business name"
              minLength={2}
              maxLength={150}
              required
              disabled={saving}
            />
          </label>

          <label>
            <span className={labelClassName}>
              Business category
            </span>

            <select
              value={form.category}
              onChange={(event) =>
                updateField("category", event.target.value)
              }
              className={inputClassName}
              required
              disabled={saving}
            >
              {availableCategories.map((category) => (
                <option key={category} value={category}>
                  {category}
                </option>
              ))}
            </select>
          </label>
        </div>

        <label>
          <span className={labelClassName}>
            Business description
          </span>

          <textarea
            value={form.description}
            onChange={(event) =>
              updateField("description", event.target.value)
            }
            className={`${inputClassName} min-h-32 resize-y`}
            placeholder="Describe the services your business provides."
            maxLength={5000}
            rows={4}
            disabled={saving}
          />

          <span className="mt-1 block text-right text-[11px] text-muted">
            {form.description.length}/5000
          </span>
        </label>

        <div className="border-t border-border pt-6">
          <h3 className="text-sm font-semibold">
            Public contact information
          </h3>

          <p className="mt-1 text-xs leading-5 text-muted">
            These details can be displayed to customers on
            your public queue pages.
          </p>
        </div>

        <label>
          <span className={labelClassName}>
            Street address
          </span>

          <input
            type="text"
            value={form.address}
            onChange={(event) =>
              updateField("address", event.target.value)
            }
            className={inputClassName}
            placeholder="Enter business address"
            maxLength={255}
            disabled={saving}
          />
        </label>

        <div className="grid gap-5 sm:grid-cols-2">
          <label>
            <span className={labelClassName}>
              Public contact email
            </span>

            <input
              type="email"
              value={form.contact_email}
              onChange={(event) =>
                updateField(
                  "contact_email",
                  event.target.value,
                )
              }
              className={inputClassName}
              placeholder="contact@business.com"
              maxLength={254}
              disabled={saving}
            />
          </label>

          <label>
            <span className={labelClassName}>
              Contact phone
            </span>

            <input
              type="tel"
              value={form.contact_phone}
              onChange={(event) =>
                updateField(
                  "contact_phone",
                  event.target.value,
                )
              }
              className={inputClassName}
              placeholder="Enter contact number"
              maxLength={30}
              disabled={saving}
            />
          </label>
        </div>

        <div className="flex flex-col-reverse gap-3 border-t border-border pt-5 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs text-muted">
            {isDirty
              ? "You have unsaved changes."
              : "Your business profile is up to date."}
          </p>

          <div className="flex flex-col-reverse gap-2 sm:flex-row">
            <button
              type="button"
              onClick={handleDiscard}
              disabled={!isDirty || saving}
              className="ql-button ql-button-secondary"
            >
              Discard changes
            </button>

            <button
              type="submit"
              disabled={!isDirty || saving}
              className="ql-button ql-button-primary"
            >
              {saving ? (
                <>
                  <span
                    className="material-symbols-outlined animate-spin text-base"
                    aria-hidden="true"
                  >
                    progress_activity
                  </span>
                  Saving...
                </>
              ) : (
                <>
                  <span
                    className="material-symbols-outlined text-base"
                    aria-hidden="true"
                  >
                    save
                  </span>
                  Save Business Profile
                </>
              )}
            </button>
          </div>
        </div>
      </form>
    </main>
  );
}
