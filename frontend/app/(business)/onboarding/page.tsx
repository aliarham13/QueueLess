import type { Metadata } from "next";

import { BusinessProfileForm } from "@/components/onboarding/business-profile-form";

export const metadata: Metadata = {
  title: "Business Onboarding | QueueLess",
};

export default function BusinessOnboardingPage() {
  return (
    <main className="min-h-screen bg-[#FAF8FF] text-[#131B2E] dark:bg-[#171717] dark:text-[#F5F5F5]">
      <BusinessProfileForm />
    </main>
  );
}