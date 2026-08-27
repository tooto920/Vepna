import { cn } from "@/lib/cn";

export interface ProgressBarProps {
  /** 0–100. */
  percent: number;
  label: string;
  size?: "sm" | "md";
  className?: string;
  tone?: "accent" | "success" | "neutral";
}

const toneStyles = {
  accent: "bg-accent-700",
  success: "bg-success",
  neutral: "bg-ink-400",
} as const;

/**
 * Determinate progress with a programmatic name — never colour-only meaning.
 * The percentage is rendered as text next to the bar.
 */
export function ProgressBar({
  percent,
  label,
  size = "md",
  className,
  tone = "accent",
}: ProgressBarProps) {
  const numericPercent = Number(percent);
  const notStarted = !Number.isFinite(numericPercent) || numericPercent < 0;
  const clamped = notStarted ? 0 : Math.max(0, Math.min(100, Math.round(numericPercent)));
  return (
    <div className={cn("flex items-center gap-3", className)}>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={notStarted ? 0 : clamped}
        className={cn(
          "w-full overflow-hidden rounded-full bg-surface-sunken",
          size === "md" ? "h-1.5" : "h-1",
        )}
      >
        <div
          className={cn("h-full rounded-full", toneStyles[tone])}
          style={{ width: `${clamped}%` }}
        />
      </div>
      <span className="tnum shrink-0 text-caption tabular-nums text-ink-600">
        {notStarted ? "—" : `${clamped} %`}
      </span>
    </div>
  );
}
