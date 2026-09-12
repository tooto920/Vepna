import type { Metadata } from "next";
import { Suspense } from "react";
import { TutorView } from "@/components/tutor/tutor-view";
import { TutorSkeleton } from "@/components/tutor/tutor-skeleton";

export const metadata: Metadata = {
  title: "AI Tutor",
  description: "Bezpečný pedagogický AI Tutor s kontextem výuky.",
};

export default function TutorPage() {
  return (
    <Suspense fallback={<TutorSkeleton />}>
      <TutorView />
    </Suspense>
  );
}
