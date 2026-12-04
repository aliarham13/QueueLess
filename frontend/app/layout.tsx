
import type { Metadata } from "next";

import { ThemeProvider } from "@/components/theme/theme-provider";
import { AuthProvider } from "@/components/auth/auth-provider";
import { CustomerAuthProvider } from "@/components/customer/customer-auth-provider";

import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "QueueLess — Smart Queue Management",
    template: "%s | QueueLess",
  },
  description:
    "Manage customer queues digitally. Give customers real-time visibility into their waiting experience.",
};

const themeInitializationScript = `
(function () {
  try {
    var theme = localStorage.getItem("queueless-theme") || "system";
    var prefersDark = window.matchMedia(
      "(prefers-color-scheme: dark)"
    ).matches;

    var isDark = theme === "dark" ||
      (theme === "system" && prefersDark);

    document.documentElement.classList.toggle("dark", isDark);

    if (theme === "light" || theme === "dark") {
      document.documentElement.setAttribute("data-theme", theme);
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
  } catch (error) {
    document.documentElement.classList.remove("dark");
  }
})();
`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          id="queueless-theme-initialization"
          dangerouslySetInnerHTML={{
            __html: themeInitializationScript,
          }}
        />

        <link
          rel="preconnect"
          href="https://fonts.googleapis.com"
        />

        <link
          rel="preconnect"
          href="https://fonts.gstatic.com"
          crossOrigin="anonymous"
        />

        <link
          href="https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700&family=Red+Hat+Mono:wght@500;600;700&display=swap"
          rel="stylesheet"
        />

        <link
          href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=block"
          rel="stylesheet"
        />

        <style>
          {`
            .material-symbols-outlined {
              display: inline-block;
              font-family: "Material Symbols Outlined";
              font-weight: normal;
              font-style: normal;
              line-height: 1;
              white-space: nowrap;
              direction: ltr;
              font-feature-settings: "liga";
              -webkit-font-feature-settings: "liga";
              -webkit-font-smoothing: antialiased;
            }
          `}
        </style>
      </head>

      <body>
        <ThemeProvider>
          <AuthProvider>
            <CustomerAuthProvider>
              {children}
            </CustomerAuthProvider>
          </AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
