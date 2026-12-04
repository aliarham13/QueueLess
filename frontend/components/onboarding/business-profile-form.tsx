
"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import {
  apiRequest,
  ApiError,
} from "@/lib/api/client";

import {
  AuthField,
  FormError,
} from "@/components/auth/auth-field";

const categories = [
  "Healthcare",
  "Customer Support",
  "Financial Services",
  "Government & Public Desk",
  "Retail & Service",
];

const inputClassName =
  "w-full rounded-lg border border-[#C4C5D5] bg-white px-4 py-3 text-sm text-[#131B2E] outline-none transition focus:border-[#00288E] focus:ring-2 focus:ring-[#00288E]/15 dark:border-[#353535] dark:bg-[#292929] dark:text-[#F5F5F5] dark:focus:border-[#93B4FF]";

export function BusinessProfileForm() {
  const router = useRouter();

  const [name, setName] = useState("");
  const [category, setCategory] = useState("Healthcare");
  const [description, setDescription] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [address, setAddress] = useState("");

  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setError("");
    setLoading(true);

    try {
      await apiRequest("/businesses/", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          category,
          description: description.trim() || null,
          contact_phone: contactPhone.trim() || null,
          contact_email: contactEmail.trim().toLowerCase() || null,
          address: address.trim() || null,
        }),
      });

      router.push("/onboarding/complete");
    } catch (error) {
      setError(
        error instanceof ApiError
          ? error.message
          : "Unable to create your business profile. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto w-full max-w-2xl px-4 py-10 sm:px-8">
      <div className="mb-8">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-teal-700 dark:text-teal-300">
            <span className="flex size-7 items-center justify-center rounded-full bg-teal-100 dark:bg-teal-950">
              ✓
            </span>
            Account verified
          </div>

          <div className="h-px flex-1 bg-[#DADDE8] dark:bg-[#353535]" />

          <div className="flex items-center gap-2 text-sm font-semibold text-[#00288E] dark:text-[#93B4FF]">
            <span className="flex size-7 items-center justify-center rounded-full bg-[#00288E] text-white dark:bg-[#93B4FF] dark:text-[#0A1E5E]">
              2
            </span>
            <span className="hidden sm:inline">Business profile</span>
          </div>

          <div className="h-px flex-1 bg-[#DADDE8] dark:bg-[#353535]" />

          <div className="flex items-center gap-2 text-sm text-[#747B8B] dark:text-[#A3A3A3]">
            <span className="flex size-7 items-center justify-center rounded-full border border-[#C4C5D5] dark:border-[#454545]">
              3
            </span>
            <span className="hidden sm:inline">Ready</span>
          </div>
        </div>

        <h1 className="font-display text-2xl font-bold tracking-tight sm:text-3xl">
          Set up your business profile
        </h1>

        <p className="mt-3 text-sm leading-6 text-[#747B8B] dark:text-[#A3A3A3]">
          Customers will see your business name and contact details when opening your public queue links.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="space-y-5 rounded-xl border border-[#E1E1F2] bg-white p-6 shadow-sm dark:border-[#353535] dark:bg-[#222222] sm:p-8"
      >
        <FormError message={error} />

        <AuthField
          id="business-name"
          label="Business name"
          type="text"
          placeholder="Enter your business name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          minLength={2}
          maxLength={150}
          required
        />

        <label htmlFor="business-category" className="flex flex-col gap-2">
          <span className="text-sm font-semibold">
            Business category
          </span>

          <select
            id="business-category"
            value={category}
            onChange={(event) => setCategory(event.target.value)}
            className={inputClassName}
            required
          >
            {categories.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>

        <label htmlFor="business-description" className="flex flex-col gap-2">
          <span className="text-sm font-semibold">
            Business description
          </span>

          <textarea
            id="business-description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Describe the services your business provides."
            maxLength={5000}
            rows={4}
            className={inputClassName}
          />
        </label>

        <div className="grid gap-5 sm:grid-cols-2">
          <AuthField
            id="contact-phone"
            label="Contact phone"
            type="tel"
            placeholder="Enter contact number"
            value={contactPhone}
            onChange={(event) => setContactPhone(event.target.value)}
            maxLength={30}
          />

          <AuthField
            id="contact-email"
            label="Public contact email"
            type="email"
            placeholder="contact@business.com"
            value={contactEmail}
            onChange={(event) => setContactEmail(event.target.value)}
            maxLength={254}
          />
        </div>

        <AuthField
          id="business-address"
          label="Street address"
          type="text"
          placeholder="Enter business address"
          value={address}
          onChange={(event) => setAddress(event.target.value)}
          maxLength={255}
        />

        <button
          type="submit"
          disabled={loading}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-[#00288E] px-5 py-3.5 text-sm font-semibold text-white transition hover:bg-[#1E40AF] disabled:cursor-not-allowed disabled:opacity-60 dark:bg-[#93B4FF] dark:text-[#0A1E5E] dark:hover:bg-[#B5CCFF]"
        >
          {loading ? "Creating profile..." : "Complete Onboarding"}

          <span className="material-symbols-outlined text-lg">
            arrow_forward
          </span>
        </button>
      </form>
    </div>
  );
}
