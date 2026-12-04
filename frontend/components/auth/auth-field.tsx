"use client";

import { useState, type InputHTMLAttributes } from "react";

interface AuthFieldProps
  extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  id: string;
  helperText?: string;
}

const inputClassName =
  "w-full rounded-lg border border-[#C4C5D5] bg-white px-4 py-3 text-sm text-[#131B2E] outline-none transition focus:border-[#00288E] focus:ring-2 focus:ring-[#00288E]/15 disabled:cursor-not-allowed disabled:opacity-60 dark:border-[#353535] dark:bg-[#292929] dark:text-[#F5F5F5] dark:focus:border-[#93B4FF] dark:focus:ring-[#93B4FF]/15";

export function AuthField({
  label,
  id,
  helperText,
  className,
  ...props
}: AuthFieldProps) {
  return (
    <label htmlFor={id} className="flex flex-col gap-2">
      <span className="text-sm font-semibold">{label}</span>

      <input
        id={id}
        className={`${inputClassName} ${className ?? ""}`}
        {...props}
      />

      {helperText && (
        <span className="text-xs text-[#747B8B] dark:text-[#A3A3A3]">
          {helperText}
        </span>
      )}
    </label>
  );
}

interface PasswordFieldProps {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
  helperText?: string;
  required?: boolean;
  disabled?: boolean;
  minLength?: number;
  showStrength?: boolean;
}

export function PasswordField({
  id,
  label,
  value,
  onChange,
  autoComplete,
  helperText,
  required = true,
  disabled = false,
  minLength,
  showStrength = false,
}: PasswordFieldProps) {
  const [visible, setVisible] = useState(false);

  const hasMinimumLength = value.length >= 8;
  const hasNumber = /[0-9]/.test(value);
  const hasSpecialCharacter = /[\p{P}\p{S}]/u.test(value);
  const hasRecommendedLength = value.length >= 12;

  const requirementCount = [
    hasMinimumLength,
    hasNumber,
    hasSpecialCharacter,
  ].filter(Boolean).length;

  const strength = !value
    ? "Not set"
    : requirementCount < 2
      ? "Weak"
      : requirementCount < 3
        ? "Fair"
        : hasRecommendedLength
          ? "Strong"
          : "Good";

  const strengthIndex = {
    "Not set": -1,
    Weak: 0,
    Fair: 1,
    Good: 2,
    Strong: 3,
  }[strength];

  const strengthColors = [
    "bg-red-500",
    "bg-amber-500",
    "bg-teal-500",
    "bg-emerald-600",
  ];

  const activeStrengthColor =
    strengthIndex >= 0
      ? strengthColors[strengthIndex]
      : "";

  const requirements = [
    {
      label: "At least 8 characters",
      valid: hasMinimumLength,
    },
    {
      label: "At least one number",
      valid: hasNumber,
    },
    {
      label: "At least one special character",
      valid: hasSpecialCharacter,
    },
    {
      label: "12+ characters recommended",
      valid: hasRecommendedLength,
      optional: true,
    },
  ];

  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>

      <span className="relative">
        <input
          id={id}
          type={visible ? "text" : "password"}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          autoComplete={autoComplete}
          required={required}
          disabled={disabled}
          minLength={minLength}
          maxLength={128}
          className={`${inputClassName} pr-12`}
        />

        <button
          type="button"
          onClick={() => setVisible((current) => !current)}
          disabled={disabled}
          aria-label={visible ? "Hide password" : "Show password"}
          className="absolute inset-y-0 right-3 flex items-center text-[#747B8B] hover:text-[#00288E] dark:text-[#A3A3A3] dark:hover:text-[#93B4FF]"
        >
          <span className="material-symbols-outlined text-xl">
            {visible ? "visibility_off" : "visibility"}
          </span>
        </button>
      </span>

      {helperText && (
        <span className="text-xs text-[#747B8B] dark:text-[#A3A3A3]">
          {helperText}
        </span>
      )}

      {showStrength && (
        <div className="mt-1 space-y-3">
          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-xs font-medium text-[#747B8B] dark:text-[#A3A3A3]">
                Password strength
              </span>

              <span
                className={`text-xs font-semibold ${
                  strength === "Weak"
                    ? "text-red-600"
                    : strength === "Fair"
                      ? "text-amber-600"
                      : strength === "Good"
                        ? "text-teal-600"
                        : strength === "Strong"
                          ? "text-emerald-600"
                          : "text-[#747B8B]"
                }`}
              >
                {strength}
              </span>
            </div>

            <div
              className="grid grid-cols-4 gap-1.5"
              aria-label={`Password strength: ${strength}`}
            >
              {Array.from({ length: 4 }).map((_, index) => (
                <div
                  key={index}
                  className={`h-1.5 rounded-full transition-colors ${
                    index <= strengthIndex
                      ? activeStrengthColor
                      : "bg-[#E1E1F2] dark:bg-[#353535]"
                  }`}
                />
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {requirements.map((requirement) => (
              <div
                key={requirement.label}
                className="flex items-center gap-2 text-xs"
              >
                <span
                  className={`material-symbols-outlined text-base ${
                    requirement.valid
                      ? "text-teal-600 dark:text-teal-400"
                      : "text-[#A3A3A3]"
                  }`}
                >
                  {requirement.valid
                    ? "check_circle"
                    : "radio_button_unchecked"}
                </span>

                <span
                  className={
                    requirement.valid
                      ? "text-teal-700 dark:text-teal-300"
                      : "text-[#747B8B] dark:text-[#A3A3A3]"
                  }
                >
                  {requirement.label}
                  {requirement.optional ? " (optional)" : ""}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function FormError({
  message,
}: {
  message: string;
}) {
  if (!message) return null;

  return (
    <div
      role="alert"
      className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300"
    >
      {message}
    </div>
  );
}

export function FormSuccess({
  message,
}: {
  message: string;
}) {
  if (!message) return null;

  return (
    <div
      role="status"
      className="rounded-lg border border-teal-200 bg-teal-50 px-4 py-3 text-sm text-teal-800 dark:border-teal-900/60 dark:bg-teal-950/30 dark:text-teal-300"
    >
      {message}
    </div>
  );
}