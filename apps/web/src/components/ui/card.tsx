import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  /** Padding inside the card. Defaults to 24px; "none" for bare surfaces. */
  padding?: "none" | "md";
  children?: ReactNode;
}

/**
 * Base content surface: hairline border, controlled radius, minimal shadow.
 * Deliberately NOT glass — glass is reserved for functional floating layers
 * (navigation, dialogs), never for static content containers.
 */
export function Card({
  padding = "md",
  className,
  children,
  ...rest
}: CardProps) {
  return (
    <div
      className={cn(
        "rounded-md border border-line bg-surface shadow-xs",
        padding === "md" && "p-6",
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  );
}

export interface CardHeaderProps {
  title: ReactNode;
  description?: ReactNode;
  className?: string;
}

/** Consistent card heading block: 20px title, optional muted description. */
export function CardHeader({ title, description, className }: CardHeaderProps) {
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <h3 className="text-h3 font-semibold text-ink-900">{title}</h3>
      {description ? (
        <p className="text-body-sm text-ink-600">{description}</p>
      ) : null}
    </div>
  );
}
