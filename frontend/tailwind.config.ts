import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",

  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    ],

  theme: {
    extend: {
      colors: {
        background: "var(--color-background)",
        foreground: "var(--color-foreground)",
        surface: "var(--color-surface)",
        "surface-muted": "var(--color-surface-muted)",
        elevated: "var(--color-elevated)",
        border: "var(--color-border)",
        muted: "var(--color-muted)",
        "muted-subtle": "var(--color-muted-subtle)",
        primary: "var(--color-primary)",
        "primary-foreground": "var(--color-primary-foreground)",
        secondary: "var(--color-secondary)",
        success: "var(--color-success)",
        warning: "var(--color-warning)",
        danger: "var(--color-danger)",
      },

      fontFamily: {
        display: ["Plus Jakarta Sans", "sans-serif"],
        headline: ["Plus Jakarta Sans", "sans-serif"],
        body: ["Instrument Sans", "sans-serif"],
        label: ["Instrument Sans", "sans-serif"],
        mono: ["Red Hat Mono", "monospace"],
      },

      borderRadius: {
        DEFAULT: "8px",
        md: "12px",
        lg: "16px",
        xl: "24px",
      },

      transitionDuration: {
        "state-change": "100ms",
        "surface-enter": "200ms",
        "surface-exit": "150ms",
      },
    },
  },

  plugins: [],
};

export default config;