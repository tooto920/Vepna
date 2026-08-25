"use client";

import { useId } from "react";
import type { InputHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

const controlStyles =
  "h-11 w-full rounded-sm border bg-surface px-3 text-body text-ink-900 " +
  "placeholder:text-ink-400 transition-colors duration-(--duration-fast) ease-(--ease-swift) " +
  "focus:border-accent-700 disabled:cursor-not-allowed disabled:bg-surface-muted";

/** Hover affordance only for healthy controls — an error border must survive hover. */
const restStateBorder = "border-line-strong hover:border-ink-400";
const errorStateBorder = "border-danger";

export interface TextFieldProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, "id" | "className"> {
  /** Visible label — always required; unlabelled inputs are an a11y defect. */
  label: string;
  /** Supporting hint shown below the control. */
  hint?: string;
  /** Validation message; switches the control to its error state. */
  error?: string;
  id?: string;
  className?: string;
}

/**
 * Text field with mandatory visible label and programmatic association
 * (label[for] ↔ input[id], aria-describedby → hint/error, aria-invalid).
 * The error state is conveyed by text + icon, never colour alone.
 */
export function TextField({
  label,
  hint,
  error,
  id,
  className,
  ...rest
}: TextFieldProps) {
  const autoId = useId();
  const inputId = id ?? autoId;
  const hintId = hint ? `${inputId}-hint` : undefined;
  const errorId = error ? `${inputId}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;

  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <label
        htmlFor={inputId}
        className="text-body-sm font-medium text-ink-700"
      >
        {label}
      </label>
      <div className="relative">
        <input
          id={inputId}
          className={cn(
            controlStyles,
            error ? errorStateBorder : restStateBorder,
          )}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          {...rest}
        />
      </div>
      {hint && !error ? (
        <p id={hintId} className="text-caption text-ink-500">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p
          id={errorId}
          className="flex items-center gap-1.5 text-caption font-medium text-danger"
        >
          <svg
            aria-hidden="true"
            viewBox="0 0 16 16"
            fill="currentColor"
            className="size-3.5 shrink-0"
          >
            <path
              fillRule="evenodd"
              d="M8 15A7 7 0 1 0 8 1a7 7 0 0 0 0 14Zm0-10.5a.75.75 0 0 1 .75.75v3.5a.75.75 0 0 1-1.5 0v-3.5A.75.75 0 0 1 8 4.5Zm0 7.25a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z"
              clipRule="evenodd"
            />
          </svg>
          {error}
        </p>
      ) : null}
    </div>
  );
}

export interface LabelProps {
  htmlFor: string;
  children: ReactNode;
  className?: string;
}

/** Standalone form label for custom controls (checkbox groups, selects…). */
export function Label({ htmlFor, children, className }: LabelProps) {
  return (
    <label
      htmlFor={htmlFor}
      className={cn("text-body-sm font-medium text-ink-700", className)}
    >
      {children}
    </label>
  );
}

