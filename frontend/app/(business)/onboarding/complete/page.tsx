import type { Metadata } from "next";

import { OnboardingCompletion } from "@/components/onboarding/onboarding-completion";

export const metadata: Metadata = {
  title: "Business Setup Complete | QueueLess",
};

export default function OnboardingCompletePage() {
  return <OnboardingCompletion />;
}