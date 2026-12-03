"use client";

import { useTheme, type ThemeMode } from "@/components/theme/theme-provider";

const options: {
  value: ThemeMode;
  label: string;
  icon: string;
}[] = [
  {
    value: "light",
    label: "Light",
    icon: "light_mode",
  },
  {
    value: "system",
    label: "System",
    icon: "contrast",
  },
  {
    value: "dark",
    label: "Dark",
    icon: "dark_mode",
  },
];

export function ThemeSwitcher() {
  const { theme, setTheme } = useTheme();

  return (
    <div
      role="group"
      aria-label="Theme preference"
      className="inline-flex items-center gap-1 rounded-full border border-border bg-surface-muted p-1"
    >
      {options.map((option) => {
        const active = theme === option.value;

        return (
          <button
            key={option.value}
            type="button"
            aria-label={`${option.label} theme`}
            aria-pressed={active}
            title={`${option.label} theme`}
            onClick={() => setTheme(option.value)}
            className={[
              "flex h-8 w-8 items-center justify-center rounded-full",
              "transition-colors duration-100",
              active
                ? "bg-surface text-primary shadow-sm"
                : "text-muted hover:bg-surface hover:text-foreground",
            ].join(" ")}
          >
            <span
              className="material-symbols-outlined text-[18px]"
              aria-hidden="true"
            >
              {option.icon}
            </span>
          </button>
        );
      })}
    </div>
  );
}