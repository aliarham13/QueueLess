import type { ReactNode } from "react";

import { ProtectedRoute } from "@/components/auth/protected-route";
import { BusinessAppShell } from "@/components/business-app-shell";

export default function BusinessLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <ProtectedRoute>
      <BusinessAppShell>
        {children}
      </BusinessAppShell>
    </ProtectedRoute>
  );
}