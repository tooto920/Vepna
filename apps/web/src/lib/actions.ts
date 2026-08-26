"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { isDemoRole } from "@/lib/data/demo/people";
import { demoStore, markExerciseAttempted, markLessonCompleted } from "@/lib/data/demo-store";
import { uploadMaterial } from "@/lib/data/services/materials-service";
import { DEMO_ROLE_COOKIE } from "@/lib/session";

/**
 * Demo session server actions. Cookie values are validated against the fixed
 * allow-list — nothing here grants real authorization.
 */

export async function signInAsDemo(formData: FormData): Promise<void> {
  const role = formData.get("role");
  if (!isDemoRole(role)) redirect("/login?error=unknown-role");
  const store = await cookies();
  store.set(DEMO_ROLE_COOKIE, role, {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 8, // 8 h — a school day
  });
  redirect("/dashboard");
}

export async function signOutDemo(): Promise<void> {
  const store = await cookies();
  store.delete(DEMO_ROLE_COOKIE);
  redirect("/login");
}

export async function switchDemoRole(formData: FormData): Promise<void> {
  const role = formData.get("role");
  if (isDemoRole(role)) {
    const store = await cookies();
    store.set(DEMO_ROLE_COOKIE, role, {
      httpOnly: true,
      sameSite: "lax",
      path: "/",
      maxAge: 60 * 60 * 8,
    });
  }
  revalidateApp();
}

/** Marks a lesson complete in the in-memory demo store and refreshes the UI. */
export async function completeLessonAction(formData: FormData): Promise<void> {
  const lessonId = String(formData.get("lessonId") ?? "");
  if (lessonId) markLessonCompleted(lessonId);
  revalidateApp();
}

/**
 * Records an exercise attempt. The safe "execution" itself (normalized string
 * compare) happens client-side; the server only remembers that it happened.
 */
export async function recordAttemptAction(exerciseId: string): Promise<void> {
  if (exerciseId) markExerciseAttempted(exerciseId);
}

export async function createUploadAction(formData: FormData): Promise<
  { ok: true } | { ok: false; error: string }
> {
  const title = String(formData.get("title") ?? "").trim();
  const kind = String(formData.get("kind") ?? "pdf") as Parameters<typeof uploadMaterial>[0]["kind"];
  const sizeBytes = Number(formData.get("sizeBytes") ?? 0) || 480_000;
  const courseName = String(formData.get("courseName") ?? "");
  const sharedWith = String(formData.get("sharedWith") ?? "");

  if (!title) return { ok: false, error: "Zadejte název materiálu." };

  try {
    await uploadMaterial({
      title,
      kind,
      sizeBytes,
      authorName: "Mgr. Petra Svobodová", // demo identity of the uploader
      courseName,
      sharedWith,
      fail: formData.get("simulateFailure") === "1",
    });
  } catch {
    return { ok: false, error: "Nahrávání se nepodařilo. Zkuste to znovu." };
  }
  revalidateApp();
  return { ok: true };
}

function revalidateApp(): void {
  for (const path of ["/dashboard", "/courses", "/progress", "/materials", "/exercises"]) {
    revalidatePath(path);
  }
}

