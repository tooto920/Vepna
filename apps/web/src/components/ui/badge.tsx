import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

export type BadgeTone =
  | "neutral"
  | "accent"
  | "success"
  | "warning"
  | "danger"
  | "info";

const toneStyles: Record<BadgeTone, string> = {
  neutral: "border-line bg-surface-muted text-ink-700",
  accent: "border-transparent bg-accent-100 text-accent-800",
  success: "border-transparent bg-success-bg text-success-text",
  warning: "border-transparent bg-warning-bg text-warning-text",
  danger: "border-transparent bg-danger-bg text-danger-text",
  info: "border-transparent bg-info-bg text-info-text",
};

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone;
  /** Leading status dot; rendered for every non-neutral tone by default. */
  showDot?: boolean;
  children: ReactNode;
}

/**
 * Compact status/label chip. Status is never communicated by colour alone —
 * every badge carries a visible text label, and non-neutral tones add a
 * redundant shape cue (the dot).
 */
export function Badge({
  tone = "neutral",
  showDot,
  className,
  children,
  ...rest
}: BadgeProps) {
  const dot = showDot ?? tone !== "neutral";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-1 text-caption font-medium",
        toneStyles[tone],
        className,
      )}
      {...rest}
    >
      {dot ? (
        <span
          aria-hidden="true"
          className="size-1.5 shrink-0 rounded-full bg-current"
        />
      ) : null}
      {children}
    </span>
  );
}

