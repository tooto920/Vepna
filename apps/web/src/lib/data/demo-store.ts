import { DEMO_LESSONS_BY_COURSE } from "@/lib/data/demo/courses";

/**
 * In-process mutable demo state. Lives only for the lifetime of one server
 * instance — exactly what a prototype needs, and deliberately NOT a database.
 * Server Actions mutate it; revalidatePath() refreshes affected routes.
 *
 * Seeded from the deterministic dataset so first render is always identical.
 */
const seededCompleted = new Set<string>(
  Object.values(DEMO_LESSONS_BY_COURSE)
    .flat()
    .filter((l) =>
      // Seed: python 1–8, web 1–10, blender 1–4 completed (matches courses).
      (l.courseId === "python" && l.order <= 8) ||
      (l.courseId === "web" && l.order <= 10) ||
      (l.courseId === "blender3d" && l.order <= 4)
        ? true
        : false,
    )
    .map((l) => l.id),
);

export const demoStore = {
  completedLessonIds: seededCompleted,
  attemptedExerciseIds: new Set<string>(["ex-py-01", "ex-py-02", "ex-py-03", "ex-web-01"]),
};

export function markLessonCompleted(lessonId: string): void {
  demoStore.completedLessonIds.add(lessonId);
}

export function markExerciseAttempted(exerciseId: string): void {
  demoStore.attemptedExerciseIds.add(exerciseId);
}
