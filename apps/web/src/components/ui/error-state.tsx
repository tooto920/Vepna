"use client";

/**
 * Segment error boundary content. Rendered by error.tsx files; `reset`
 * re-runs the failed server component render.
 */
export function ErrorState({
  title = "Něco se pokazilo",
  description = "Obsah se nepodařilo načíst. Zkuste to prosím znovu.",
  onRetry,
}: {
  title?: string;
  description?: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-3 rounded-md border border-danger-bg bg-danger-bg/40 px-6 py-8"
    >
      <div className="flex items-center gap-2">
        <svg aria-hidden="true" viewBox="0 0 20 20" className="size-5 text-danger" fill="currentColor">
          <path fillRule="evenodd" d="M18 10A8 8 0 1 1 2 10a8 8 0 0 1 16 0Zm-9-4a1 1 0 1 1 2 0v5a1 1 0 1 1-2 0V6Zm1 8.25a1.25 1.25 0 1 0 0-2.5 1.25 1.25 0 0 0 0 2.5Z" clipRule="evenodd" />
        </svg>
        <p className="font-medium text-body text-ink-900">{title}</p>
      </div>
      <p className="max-w-md text-body-sm text-ink-600">{description}</p>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex h-11 items-center rounded-sm border border-line-strong bg-surface px-4 text-body-sm font-medium text-ink-900 shadow-xs transition-colors hover:bg-surface-muted"
        >
          Zkusit znovu
        </button>
      ) : null}
    </div>
  );
}
