/** Typed browser client for the first real API workflow. */

export type ApiRole = "STUDENT" | "TEACHER" | "SCHOOL_ADMIN" | "PLATFORM_ADMIN";

export interface ApiActor {
  user_id: string;
  organization_id: string;
  role: ApiRole;
  expires_at: string | null;
}

export interface ApiOrganization {
  id: string;
  name: string;
  slug: string;
  status: string;
}

export interface ApiClass {
  id: string;
  name: string;
  academic_year: string;
  student_count: number;
}

export interface ApiStudent {
  id: string;
  email: string;
  display_name: string;
}

export interface ApiCourse {
  id: string;
  title: string;
  description: string;
  status: string;
}

export interface ApiLesson {
  id: string;
  course_id: string;
  position: number;
  title: string;
  summary: string;
  content: Record<string, unknown>;
  estimated_minutes: number;
}

export interface ApiAssignment {
  id: string;
  class_id: string;
  lesson_id: string;
  lesson_title: string;
  title: string;
  instructions: string;
  due_at: string | null;
}

export interface ApiSubmission {
  id: string;
  assignment_id: string;
  student_user_id: string;
  student_name: string;
  attempt_no: number;
  code: string;
  status: string;
  score_percent: number | null;
  feedback: Record<string, unknown> | null;
  submitted_at: string;
}

export class ApiClientError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiClientError";
  }
}

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10_000);
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      credentials: "include",
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
      signal: controller.signal,
    });
    if (!response.ok) {
      let message = "Požadavek se nepodařilo dokončit.";
      try {
        const body = (await response.json()) as { error?: { message?: string } };
        if (typeof body.error?.message === "string") message = body.error.message;
      } catch {
        // Keep the generic message when the backend did not return JSON.
      }
      throw new ApiClientError(message, response.status);
    }
    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiClientError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiClientError("Server neodpověděl včas.", 408);
    }
    throw new ApiClientError("API není dostupné. Zkuste to prosím znovu.", 503);
  } finally {
    clearTimeout(timeout);
  }
}

export const apiClient = {
  getMe: () => request<ApiActor>("/auth/me"),
  login: (input: { email: string; password: string; organization_slug: string }) =>
    request<ApiActor>("/auth/login", { method: "POST", body: JSON.stringify(input) }),
  getOrganization: () => request<ApiOrganization>("/orgs/current"),
  getClasses: () => request<ApiClass[]>("/classes"),
  getClassStudents: (classId: string) => request<ApiStudent[]>(`/classes/${encodeURIComponent(classId)}/students`),
  getCourses: () => request<ApiCourse[]>("/courses"),
  getLessons: (courseId: string) => request<ApiLesson[]>(`/courses/${encodeURIComponent(courseId)}/lessons`),
  getAssignments: (classId: string) =>
    request<ApiAssignment[]>(`/classes/${encodeURIComponent(classId)}/assignments`),
  getSubmissions: (assignmentId: string) =>
    request<ApiSubmission[]>(`/assignments/${encodeURIComponent(assignmentId)}/submissions`),
  submit: (assignmentId: string, code: string) =>
    request<ApiSubmission>(`/assignments/${encodeURIComponent(assignmentId)}/submissions`, {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
};
