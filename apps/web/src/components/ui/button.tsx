import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

export type ButtonVariant = "primary" | "secondary" | "dark" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg" | "icon";

const baseStyles =
  "inline-flex select-none items-center justify-center gap-2 whitespace-nowrap rounded-sm font-medium " +
  "transition-[background-color,border-color,color,box-shadow,transform] duration-(--duration-fast) ease-(--ease-swift) " +
  "disabled:pointer-events-none disabled:opacity-50 active:scale-[0.98]";

const variantStyles: Record<ButtonVariant, string> = {
  primary:
    "bg-accent-700 text-white shadow-xs hover:bg-accent-800 active:bg-accent-800",
  secondary:
    "border border-line-strong bg-surface text-ink-900 shadow-xs hover:bg-surface-muted active:bg-surface-sunken",
  dark: "bg-ink-900 text-white shadow-sm hover:bg-accent-800 active:bg-accent-900",
  ghost: "text-ink-700 hover:bg-surface-sunken hover:text-ink-900",
  danger: "bg-danger text-white shadow-xs hover:bg-danger-800",
};

/**
 * Size contract:
 * - sm  → h-44px, dense contexts (header actions, tables): density via
 *         smaller type + tighter horizontal padding, never below 44px height
 * - md  → h-44px, default; satisfies the 44×44 touch-target rule
 * - lg  → h-48px, page-level calls to action
 * - icon→ square 44×44 hit area; visible glyph stays 20px
 *
 * Every interactive control meets the WCAG 2.5.5 / platform 44 px floor.
 */
const sizeStyles: Record<ButtonSize, string> = {
  sm: "h-11 px-3 text-caption",
  md: "h-11 px-4 text-body-sm",
  lg: "h-12 px-6 text-body",
  icon: "h-11 w-11 p-0",
};

interface StyleOptions {
  variant?: ButtonVariant;
  size?: ButtonSize;
  className?: string;
}

/** Shared style factory so `<Link>` can render as a button. */
export function buttonStyles({
  variant = "primary",
  size = "md",
  className,
}: StyleOptions = {}): string {
  return cn(baseStyles, variantStyles[variant], sizeStyles[size], className);
}

function Spinner() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      className="size-4 animate-spin"
      fill="none"
    >
      <circle
        cx="10"
        cy="10"
        r="8"
        stroke="currentColor"
        strokeOpacity="0.25"
        strokeWidth="2"
      />
      <path
        d="M18 10a8 8 0 0 0-8-8"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </svg>
  );
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  /** Shows a spinner and sets aria-busy; click is suppressed while loading. */
  loading?: boolean;
  children?: ReactNode;
}

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  className,
  type,
  onClick,
  disabled,
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type ?? "button"}
      className={buttonStyles({ variant, size, className })}
      aria-busy={loading || undefined}
      disabled={disabled || loading}
      onClick={(event) => {
        if (loading) {
          event.preventDefault();
          return;
        }
        onClick?.(event);
      }}
      {...rest}
    >
      {loading ? <Spinner /> : null}
      {children}
    </button>
  );
}
