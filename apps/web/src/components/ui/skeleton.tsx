import { cn } from "@/lib/cn";

/** Shimmer block used inside Suspense fallbacks. Honors reduced motion via globals. */
export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "skeleton-shimmer rounded-sm bg-surface-sunken",
        className,
      )}
    />
  );
}

/** Skeleton for a full content card region. */
export function SkeletonCard({ lines = 3 }: { lines?: number }) {
  return (
    <div className="rounded-md border border-line bg-surface p-6 shadow-xs">
      <Skeleton className="h-4 w-1/3" />
      <div className="mt-4 flex flex-col gap-2">
        {Array.from({ length: lines }, (_, i) => (
          <Skeleton key={i} className={i === lines - 1 ? "h-3 w-2/5" : "h-3 w-full"} />
        ))}
      </div>
    </div>
  );
}
