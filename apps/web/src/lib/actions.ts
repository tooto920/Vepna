"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { isDemoRole } from "@/lib/data/demo/people";
import { markExerciseAttempted, markLessonCompleted } from "@/lib/data/demo-store";
import { MATERIAL_KIND_META, type MaterialKind } from "@/lib/data/types";
import { uploadMaterial } from "@/lib/data/services/materials-service";
import { DEMO_ROLE_COOKIE, getDemoSession, requireDemoSession } from "@/lib/session";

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
    secure: process.env.NODE_ENV === "production",
  });
  redirect("/dashboard");
}

export async function signOutDemo(): Promise<void> {
  const store = await cookies();
  store.delete(DEMO_ROLE_COOKIE);
  redirect("/login");
}

export async function switchDemoRole(formData: FormData): Promise<void> {
  await requireDemoSession();
  const role = formData.get("role");
  if (isDemoRole(role)) {
    const store = await cookies();
    store.set(DEMO_ROLE_COOKIE, role, {
      httpOnly: true,
      sameSite: "lax",
      path: "/",
      maxAge: 60 * 60 * 8,
      secure: process.env.NODE_ENV === "production",
    });
  }
  revalidateApp();
}

/** Marks a lesson complete in the in-memory demo store and refreshes the UI. */
export async function completeLessonAction(formData: FormData): Promise<void> {
  await requireDemoSession();
  const lessonId = String(formData.get("lessonId") ?? "");
  if (lessonId) markLessonCompleted(lessonId);
  revalidateApp();
}

/**
 * Records an exercise attempt. The safe "execution" itself (normalized string
 * compare) happens client-side; the server only remembers that it happened.
 */
export async function recordAttemptAction(exerciseId: string): Promise<void> {
  await requireDemoSession();
  if (exerciseId) markExerciseAttempted(exerciseId);
}

export async function createUploadAction(formData: FormData): Promise<
  { ok: true } | { ok: false; error: string }
> {
  const session = await getDemoSession();
  if (!session) return { ok: false, error: "Přihlášení vypršelo. Přihlaste se znovu." };
  if (session.role !== "teacher" && session.role !== "school_admin") {
    return { ok: false, error: "Nahrávat materiály mohou jen učitelé a správci školy." };
  }
  const title = String(formData.get("title") ?? "").trim();
  const rawKind = String(formData.get("kind") ?? "pdf");
  const kind = rawKind in MATERIAL_KIND_META ? (rawKind as MaterialKind) : null;
  const sizeBytes = Number(formData.get("sizeBytes") ?? 0);
  const courseName = String(formData.get("courseName") ?? "");
  const sharedWith = String(formData.get("sharedWith") ?? "");

  if (!title) return { ok: false, error: "Zadejte název materiálu." };
  if (title.length > 200) return { ok: false, error: "Název materiálu je příliš dlouhý." };
  if (!kind) return { ok: false, error: "Neplatný typ materiálu." };
  if (!Number.isFinite(sizeBytes) || sizeBytes < 0 || sizeBytes > 100 * 1024 * 1024) {
    return { ok: false, error: "Velikost materiálu není platná." };
  }

  try {
    await uploadMaterial({
      title,
      kind,
      sizeBytes: sizeBytes || 480_000,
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
