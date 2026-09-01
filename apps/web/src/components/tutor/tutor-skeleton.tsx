import { Skeleton } from "@/components/ui";

export function TutorSkeleton() {
  return (
    <div className="container-wide py-8 md:py-10" aria-label="Načítání AI Tutora">
      <div className="grid min-h-[42rem] overflow-hidden rounded-lg border border-line bg-surface shadow-sm lg:grid-cols-[18rem_minmax(0,1fr)]">
        <aside className="border-b border-line bg-surface-muted p-4 lg:border-b-0 lg:border-r">
          <Skeleton className="h-11 w-full" />
          <div className="mt-5 space-y-3">
            <Skeleton className="h-14 w-full" />
            <Skeleton className="h-14 w-full" />
            <Skeleton className="h-14 w-4/5" />
          </div>
        </aside>
        <section className="flex min-w-0 flex-col">
          <div className="border-b border-line p-5">
            <Skeleton className="h-5 w-40" />
            <Skeleton className="mt-2 h-3 w-64 max-w-full" />
          </div>
          <div className="flex-1 space-y-6 p-5 md:p-8">
            <Skeleton className="ml-auto h-16 w-3/5" />
            <Skeleton className="h-28 w-4/5" />
            <Skeleton className="ml-auto h-14 w-1/2" />
          </div>
          <div className="border-t border-line p-4">
            <Skeleton className="h-24 w-full" />
          </div>
        </section>
      </div>
    </div>
  );
}
