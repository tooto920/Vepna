import type { ReactNode } from "react";

export interface EmptyStateProps {
  title: string;
  description: string;
  icon?: ReactNode;
  action?: ReactNode;
}

/** Zero-data state — always explains WHY it is empty and what to do next. */
export function EmptyState({ title, description, icon, action }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-md border border-dashed border-line-strong bg-surface-muted px-6 py-12 text-center">
      {icon ? <div className="text-ink-400">{icon}</div> : null}
      <p className="mt-1 font-medium text-body text-ink-900">{title}</p>
      <p className="max-w-sm text-body-sm text-ink-600">{description}</p>
      {action ? <div className="mt-3">{action}</div> : null}
    </div>
  );
}

/* Shared inline icons for the common empty cases (stroke, 24px). */
export function InboxIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-8" fill="none" stroke="currentColor" strokeWidth="1.5">
      <path d="M3 13h4l2 3h6l2-3h4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M5 6h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z" />
    </svg>
  );
}
