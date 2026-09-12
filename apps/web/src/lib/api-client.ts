/** Typed browser client for the first real API workflow. */

export type ApiRole = "STUDENT" | "TEACHER" | "SCHOOL_ADMIN" | "PLATFORM_ADMIN";

export interface ApiActor {
  user_id: string;
  organization_id: string | null;
  role: ApiRole | null;
  expires_at: string | null;
  platform_operator: boolean;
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

export interface ApiTeacher extends ApiStudent {
  can_edit: boolean;
}

export interface ApiOrganizationMember {
  user_id: string;
  email: string;
  display_name: string;
  role: ApiRole;
}

export type ApiMemberStatus =
  | "PROVISIONED"
  | "INVITATION_SENT"
  | "INVITATION_EXPIRED"
  | "ACTIVE"
  | "DEACTIVATED";

export interface ApiMemberClass {
  id: string;
  name: string;
  assignment_type: "STUDENT" | "TEACHER";
}

export interface ApiAdminMember {
  user_id: string;
  email: string;
  display_name: string;
  role: ApiRole;
  status: ApiMemberStatus;
  created_at: string;
  activated_at: string | null;
  deactivated_at: string | null;
  active_session_count: number;
  classes: ApiMemberClass[];
  invitation_expires_at: string | null;
  invitation_delivery_status: "PENDING" | "ACCEPTED" | "FAILED" | null;
}

export interface ApiAdminMemberList {
  items: ApiAdminMember[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiProvisionedMember {
  member: ApiAdminMember;
  activation_token: string | null;
  activation_expires_at: string | null;
}

export interface ApiAccount {
  user_id: string;
  email: string;
  display_name: string;
  role: ApiRole | null;
}

export interface ApiSession {
  id: string;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  current: boolean;
  user_agent: string | null;
}

export interface ApiSessionAction {
  revoked_count: number;
}

export interface MemberFilters {
  q?: string;
  role?: "STUDENT" | "TEACHER" | "SCHOOL_ADMIN";
  status?: ApiMemberStatus;
  limit?: number;
  offset?: number;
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
  course_id: string;
  lesson_title: string;
  title: string;
  instructions: string;
  due_at: string | null;
  status: "DRAFT" | "PUBLISHED" | "ARCHIVED";
  published_at: string | null;
  student_state: "NOT_SUBMITTED" | "SUBMITTED" | "GRADED" | "RETURNED" | null;
  latest_submission: {
    id: string;
    attempt_no: number;
    status: "SUBMITTED" | "GRADED" | "RETURNED";
    score_percent: number | null;
    feedback: Record<string, unknown> | null;
    submitted_at: string;
  } | null;
}

export interface ApiProgressTotals {
  total_assignments: number;
  submitted_assignments: number;
  graded_assignments: number;
  awaiting_grading: number;
  returned_assignments: number;
  missing_assignments: number;
  completion_percent: number;
  average_score_percent: number | null;
}

export interface ApiCourseProgress extends ApiProgressTotals {
  course_id: string;
  course_title: string;
}

export interface ApiAssignmentProgress {
  assignment_id: string;
  class_id: string;
  course_id: string;
  course_title: string;
  lesson_title: string;
  title: string;
  due_at: string | null;
  state: "NOT_SUBMITTED" | "SUBMITTED" | "GRADED" | "RETURNED";
  score_percent: number | null;
  feedback: string | null;
  submitted_at: string | null;
}

export interface ApiStudentProgress {
  summary: ApiProgressTotals;
  courses: ApiCourseProgress[];
  courses_truncated: boolean;
  next_assignment: ApiAssignmentProgress | null;
  recent_results: ApiAssignmentProgress[];
}

export interface ApiStudentInsight extends ApiProgressTotals {
  student_user_id: string;
  student_name: string;
}

export interface ApiAssignmentInsight {
  assignment_id: string;
  title: string;
  course_id: string;
  course_title: string;
  due_at: string | null;
  student_count: number;
  submitted_count: number;
  graded_count: number;
  grading_backlog: number;
  missing_count: number;
  completion_percent: number;
}

export interface ApiClassInsights extends ApiProgressTotals {
  class_id: string;
  class_name: string;
  student_count: number;
  published_assignment_count: number;
  expected_submissions: number;
  courses: ApiCourseProgress[];
  assignments: ApiAssignmentInsight[];
  students: ApiStudentInsight[];
  courses_truncated: boolean;
  assignments_truncated: boolean;
  students_truncated: boolean;
}

export interface ApiClassSubmission {
  submission_id: string;
  assignment_id: string;
  assignment_title: string;
  course_id: string;
  course_title: string;
  student_user_id: string;
  student_name: string;
  attempt_no: number;
  status: "SUBMITTED" | "GRADED" | "RETURNED";
  score_percent: number | null;
  submitted_at: string;
  reviewed_at: string | null;
}

export interface AssignmentFilters {
  q?: string;
  courseId?: string;
  state?: "NOT_SUBMITTED" | "SUBMITTED" | "GRADED" | "RETURNED" | "DRAFT" | "PUBLISHED";
  sort?: "DUE" | "NEWEST" | "OLDEST" | "TITLE" | "STATUS";
}

function queryString(values: Record<string, string | number | undefined>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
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
  reviewed_by_user_id: string | null;
  reviewed_at: string | null;
}

export type ApiNotificationType =
  | "ASSIGNMENT_PUBLISHED"
  | "SUBMISSION_CREATED"
  | "SUBMISSION_GRADED";

export interface ApiNotification {
  id: string;
  type: ApiNotificationType;
  title: string;
  body: string;
  related_entity_type: "ASSIGNMENT" | null;
  related_entity_id: string | null;
  created_at: string;
  read_at: string | null;
}

export interface ApiUnreadCount {
  unread_count: number;
}

export type PlatformAccountState =
  | "ACTIVE"
  | "SUSPENDED"
  | "BLOCKED"
  | "DEACTIVATED"
  | "DELETION_PENDING";

export type PlatformActionType =
  | "SUSPEND_USER"
  | "REACTIVATE_USER"
  | "REVOKE_SESSIONS"
  | "BLOCK_USER"
  | "DEACTIVATE_USER"
  | "TERMINATE_MEMBERSHIP"
  | "REQUEST_DELETION"
  | "REQUIRE_PASSWORD_RESET";

export type PlatformMfaStatus = "DISABLED" | "PENDING" | "ENABLED";

export interface ApiPlatformAccess {
  user_id: string;
  elevated: boolean;
  elevated_until: string | null;
  mfa_status: PlatformMfaStatus;
  primary_verified: boolean;
  primary_verified_until: string | null;
  credential_count: number;
  bootstrap_eligible: boolean;
  device_authorized: boolean;
  development_access: boolean;
}

export interface ApiPlatformMfaStatus {
  status: PlatformMfaStatus;
  pending_expires_at: string | null;
  enabled_at: string | null;
}

export interface ApiPlatformMfaEnrollment extends ApiPlatformMfaStatus {
  secret: string;
  provisioning_uri: string;
}

export interface ApiPlatformRecoveryCodes extends ApiPlatformMfaStatus {
  recovery_codes: string[];
}

export interface ApiPlatformMembership {
  organization_id: string;
  organization_name: string;
  role: string;
  active: boolean;
}

export interface ApiPlatformUser {
  id: string;
  email: string;
  display_name: string;
  state: PlatformAccountState;
  state_reason: string | null;
  suspended_until: string | null;
  created_at: string;
  active_session_count: number;
  must_change_password: boolean;
  memberships: ApiPlatformMembership[];
}

export interface ApiPlatformUserList {
  items: ApiPlatformUser[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiPlatformOrganization {
  id: string;
  name: string;
  slug: string;
  status: string;
  created_at: string;
  member_count: number;
  active_member_count: number;
  class_count: number;
}

export interface ApiPlatformOrganizationList {
  items: ApiPlatformOrganization[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiPlatformAuditEvent {
  id: string;
  actor_user_id: string;
  action: string;
  target_type: string;
  target_id: string | null;
  target_organization_id: string | null;
  success: boolean;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface ApiPlatformSecuritySummary {
  restricted_accounts: Record<string, number>;
  failed_logins_24h: number;
  recent_platform_failures: number;
}

export interface ApiPlatformOverview {
  total_organizations: number;
  active_organizations: number;
  total_users: number;
  active_memberships: number;
  active_sessions: number;
  restricted_accounts: number;
  failed_logins_24h: number;
  recent_actions: { action: string; success: boolean; created_at: string }[];
}

export interface ApiPlatformInfrastructure {
  environment: string;
  api: { state: string; detail: string };
  web: { state: string; detail: string };
  database: { state: string; detail: string };
  redis: { state: string; detail: string };
  ai: Record<string, unknown>;
  email: { state: string; detail: string };
}

export interface ApiPlatformEmail {
  configured: boolean;
  provider: string;
  environment_label: string;
  accepted_attempts_24h: number;
  failed_attempts_24h: number;
  delivery_semantics: string;
}

export interface ApiPlatformSession {
  id: string;
  user_id: string;
  user_email: string;
  organization_id: string | null;
  organization_name: string | null;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  revoked_at: string | null;
  user_agent: string | null;
  current: boolean;
}

export interface ApiPlatformSessionList {
  items: ApiPlatformSession[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiPlatformCredential {
  id: string;
  name: string;
  device_type: string;
  backed_up: boolean;
  transports: string[];
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
  current: boolean;
}

export interface PlatformPendingAction {
  action: PlatformActionType;
  target_user_id: string;
  organization_id?: string;
  reason?: string;
  suspended_until?: string;
  confirmation?: string;
}

export interface ApiAiStatus {
  state: "online" | "model_unavailable" | "offline" | "degraded" | "disabled";
  available: boolean;
  message: string;
  provider: string | null;
  model: string | null;
  model_available: boolean | null;
  latency_ms: number | null;
  last_success_at: string | null;
}

export interface ApiTutorConversation {
  id: string;
  title: string;
  assignment_id: string | null;
  status: "ACTIVE" | "ARCHIVED";
  created_at: string;
  updated_at: string;
}

export interface ApiTutorMessage {
  id: string;
  conversation_id: string;
  role: "USER" | "ASSISTANT";
  content: string;
  created_at: string;
}

export interface TutorStreamCallbacks {
  onToken: (content: string) => void;
  onDone: (message: ApiTutorMessage, latencyMs: number) => void;
}

export class ApiClientError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string = "ApiError",
  ) {
    super(message);
    this.name = "ApiClientError";
  }
}

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

function getCsrfToken(): string | null {
  if (typeof document === "undefined") return null;
  const cookie = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith("vepna_csrf=") || part.startsWith("__Host-vepna_csrf="));
  if (!cookie) return null;
  const value = cookie.slice(cookie.indexOf("=") + 1);
  try {
    return decodeURIComponent(value);
  } catch {
    return null;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10_000);
  const method = (init?.method ?? "GET").toUpperCase();
  const csrfToken = UNSAFE_METHODS.has(method) ? getCsrfToken() : null;
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      credentials: "include",
      headers: {
        Accept: "application/json",
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
        ...init?.headers,
      },
      signal: controller.signal,
    });
    if (!response.ok) {
      throw await responseError(response);
    }
    if (response.status === 204) return undefined as T;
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

async function responseError(response: Response): Promise<ApiClientError> {
  let message = "Požadavek se nepodařilo dokončit.";
  let code = "ApiError";
  try {
    const body = (await response.json()) as { error?: { code?: string; message?: string } };
    if (typeof body.error?.message === "string") message = body.error.message;
    if (typeof body.error?.code === "string") code = body.error.code;
  } catch {
    // Keep the generic message when the backend did not return JSON.
  }
  return new ApiClientError(message, response.status, code);
}

/** Stream one authenticated tutor turn. Ollama remains behind the Vepna API. */
export async function streamTutorMessage(
  conversationId: string,
  content: string,
  callbacks: TutorStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort("timeout"), 90_000);
  const abort = () => controller.abort(signal?.reason ?? "cancelled");
  signal?.addEventListener("abort", abort, { once: true });
  const csrfToken = getCsrfToken();
  try {
    const response = await fetch(
      `${API_BASE_URL}/ai/conversations/${encodeURIComponent(conversationId)}/messages`,
      {
        method: "POST",
        credentials: "include",
        headers: {
          Accept: "text/event-stream",
          "Content-Type": "application/json",
          ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
        },
        body: JSON.stringify({ content }),
        signal: controller.signal,
      },
    );
    if (!response.ok) throw await responseError(response);
    if (!response.body) throw new ApiClientError("AI Tutor neposlal čitelnou odpověď.", 503);

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let completed = false;
    const streamCallbacks: TutorStreamCallbacks = {
      onToken: callbacks.onToken,
      onDone: (message, latencyMs) => {
        completed = true;
        callbacks.onDone(message, latencyMs);
      },
    };
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";
      for (const frame of frames) processTutorFrame(frame, streamCallbacks);
      if (done) {
        if (buffer.trim()) processTutorFrame(buffer, streamCallbacks);
        break;
      }
    }
    if (!completed) {
      throw new ApiClientError(
        "AI Tutor odpověď nedokončil.",
        503,
        "AiIncompleteResponse",
      );
    }
  } catch (error) {
    if (error instanceof ApiClientError) throw error;
    if (controller.signal.aborted) {
      const timedOut = controller.signal.reason === "timeout";
      throw new ApiClientError(
        timedOut ? "AI Tutor neodpověděl včas." : "Generování bylo zastaveno.",
        timedOut ? 408 : 499,
        timedOut ? "AiTimeout" : "AiCancelled",
      );
    }
    throw new ApiClientError("AI Tutor je momentálně nedostupný.", 503, "AiUnavailable");
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener("abort", abort);
  }
}

function processTutorFrame(frame: string, callbacks: TutorStreamCallbacks): void {
  const event = frame
    .split("\n")
    .find((line) => line.startsWith("event:"))
    ?.slice("event:".length)
    .trim();
  const data = frame
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice("data:".length).trim())
    .join("\n");
  if (!event || !data) return;

  let payload: unknown;
  try {
    payload = JSON.parse(data);
  } catch {
    throw new ApiClientError("AI Tutor poslal neplatnou odpověď.", 503, "AiMalformedResponse");
  }
  if (!payload || typeof payload !== "object") {
    throw new ApiClientError("AI Tutor poslal neplatnou odpověď.", 503, "AiMalformedResponse");
  }
  const record = payload as Record<string, unknown>;
  if (event === "token" && typeof record.content === "string") {
    callbacks.onToken(record.content);
    return;
  }
  if (event === "error") {
    throw new ApiClientError(
      typeof record.message === "string" ? record.message : "AI Tutor odpověď nedokončil.",
      record.code === "rate_limited" ? 429 : 503,
      typeof record.code === "string" ? record.code : "AiUnavailable",
    );
  }
  if (event === "done" && record.message && typeof record.message === "object") {
    callbacks.onDone(
      record.message as ApiTutorMessage,
      typeof record.latency_ms === "number" ? record.latency_ms : 0,
    );
  }
}

export const apiClient = {
  getMe: () => request<ApiActor>("/auth/me"),
  login: (input: { email: string; password: string; organization_slug: string | null }) =>
    request<ApiActor>("/auth/login", { method: "POST", body: JSON.stringify(input) }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  activateMember: (input: { organization_slug: string; token: string; password: string }) =>
    request<void>("/auth/activate", { method: "POST", body: JSON.stringify(input) }),
  requestPasswordReset: (email: string) =>
    request<{ message: string }>("/auth/password-reset/request", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  completePasswordReset: (input: {
    organization_slug: string;
    token: string;
    password: string;
  }) =>
    request<ApiSessionAction>("/auth/password-reset/complete", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  getAccount: () => request<ApiAccount>("/auth/account"),
  updateAccount: (displayName: string) =>
    request<ApiAccount>("/auth/account", {
      method: "PATCH",
      body: JSON.stringify({ display_name: displayName }),
    }),
  changePassword: (currentPassword: string, newPassword: string) =>
    request<ApiSessionAction>("/auth/password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),
  getSessions: () => request<ApiSession[]>("/auth/sessions"),
  revokeSession: (sessionId: string) =>
    request<void>(`/auth/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" }),
  revokeOtherSessions: () =>
    request<ApiSessionAction>("/auth/sessions/actions/revoke-others", { method: "POST" }),
  revokeAllSessions: () =>
    request<ApiSessionAction>("/auth/sessions/actions/revoke-all", { method: "POST" }),
  getOrganization: () => request<ApiOrganization>("/orgs/current"),
  getOrganizationMembers: () => request<ApiOrganizationMember[]>("/orgs/current/members"),
  getAdminMembers: (filters: MemberFilters = {}) =>
    request<ApiAdminMemberList>(
      `/admin/members${queryString({
        q: filters.q,
        role: filters.role,
        status: filters.status,
        limit: filters.limit,
        offset: filters.offset,
      })}`,
    ),
  provisionMember: (input: { email: string; display_name: string; role: "STUDENT" | "TEACHER" }) =>
    request<ApiProvisionedMember>("/admin/members", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  changeMemberRole: (userId: string, role: "STUDENT" | "TEACHER") =>
    request<ApiAdminMember>(`/admin/members/${encodeURIComponent(userId)}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }),
  deactivateMember: (userId: string) =>
    request<ApiAdminMember>(`/admin/members/${encodeURIComponent(userId)}/deactivate`, {
      method: "POST",
    }),
  reactivateMember: (userId: string) =>
    request<ApiAdminMember>(`/admin/members/${encodeURIComponent(userId)}/reactivate`, {
      method: "POST",
    }),
  revokeMemberSessions: (userId: string) =>
    request<{ action: string; affected_count: number }>(
      `/admin/members/${encodeURIComponent(userId)}/revoke-sessions`,
      { method: "POST" },
    ),
  reissueMemberActivation: (userId: string) =>
    request<ApiProvisionedMember>(`/admin/members/${encodeURIComponent(userId)}/activation`, {
      method: "POST",
    }),
  revokeMemberActivation: (userId: string) =>
    request<void>(`/admin/members/${encodeURIComponent(userId)}/activation`, {
      method: "DELETE",
    }),
  bulkMembers: (action: "DEACTIVATE" | "REACTIVATE", userIds: string[]) =>
    request<{ action: string; affected_count: number }>("/admin/members/bulk", {
      method: "POST",
      body: JSON.stringify({ action, user_ids: userIds }),
    }),
  getClasses: () => request<ApiClass[]>("/classes"),
  createClass: (input: { name: string; academic_year: string; student_user_ids?: string[] }) =>
    request<ApiClass>("/classes", { method: "POST", body: JSON.stringify(input) }),
  getClassStudents: (classId: string) => request<ApiStudent[]>(`/classes/${encodeURIComponent(classId)}/students`),
  addClassStudent: (classId: string, userId: string) =>
    request<ApiStudent>(`/classes/${encodeURIComponent(classId)}/students`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId }),
    }),
  getClassTeachers: (classId: string) =>
    request<ApiTeacher[]>(`/classes/${encodeURIComponent(classId)}/teachers`),
  addClassTeacher: (classId: string, userId: string) =>
    request<ApiTeacher>(`/classes/${encodeURIComponent(classId)}/teachers`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId, can_edit: true }),
    }),
  removeClassStudent: (classId: string, userId: string) =>
    request<void>(
      `/classes/${encodeURIComponent(classId)}/students/${encodeURIComponent(userId)}`,
      { method: "DELETE" },
    ),
  removeClassTeacher: (classId: string, userId: string) =>
    request<void>(
      `/classes/${encodeURIComponent(classId)}/teachers/${encodeURIComponent(userId)}`,
      { method: "DELETE" },
    ),
  bulkClassMembers: (
    classId: string,
    input: {
      action: "ADD" | "REMOVE";
      role: "STUDENT" | "TEACHER";
      user_ids: string[];
      can_edit?: boolean;
    },
  ) =>
    request<{ action: string; role: string; affected_count: number }>(
      `/classes/${encodeURIComponent(classId)}/members/bulk`,
      { method: "POST", body: JSON.stringify(input) },
    ),
  getCourses: () => request<ApiCourse[]>("/courses"),
  createCourse: (input: { title: string; description: string }) =>
    request<ApiCourse>("/courses", { method: "POST", body: JSON.stringify(input) }),
  getLessons: (courseId: string) => request<ApiLesson[]>(`/courses/${encodeURIComponent(courseId)}/lessons`),
  createLesson: (
    courseId: string,
    input: {
      position: number;
      title: string;
      summary: string;
      content: Record<string, unknown>;
      estimated_minutes: number;
    },
  ) =>
    request<ApiLesson>(`/courses/${encodeURIComponent(courseId)}/lessons`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  getAssignments: (classId: string, filters: AssignmentFilters = {}) =>
    request<ApiAssignment[]>(
      `/classes/${encodeURIComponent(classId)}/assignments${queryString({
        q: filters.q,
        course_id: filters.courseId,
        state: filters.state,
        sort: filters.sort,
      })}`,
    ),
  getMyProgress: () => request<ApiStudentProgress>("/progress/me"),
  getClassInsights: (classId: string) =>
    request<ApiClassInsights>(`/classes/${encodeURIComponent(classId)}/insights`),
  getClassSubmissions: (
    classId: string,
    filters: {
      q?: string;
      courseId?: string;
      assignmentId?: string;
      status?: "SUBMITTED" | "GRADED" | "RETURNED";
      sort?: "NEWEST" | "OLDEST" | "STUDENT" | "SCORE";
      limit?: number;
      offset?: number;
    } = {},
  ) =>
    request<ApiClassSubmission[]>(
      `/classes/${encodeURIComponent(classId)}/submissions${queryString({
        q: filters.q,
        course_id: filters.courseId,
        assignment_id: filters.assignmentId,
        status: filters.status,
        sort: filters.sort,
        limit: filters.limit,
        offset: filters.offset,
      })}`,
    ),
  createAssignment: (
    classId: string,
    input: { lesson_id: string; title: string; instructions: string; due_at: string | null },
  ) =>
    request<ApiAssignment>(`/classes/${encodeURIComponent(classId)}/assignments`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  publishAssignment: (assignmentId: string) =>
    request<ApiAssignment>(`/assignments/${encodeURIComponent(assignmentId)}/publish`, {
      method: "PATCH",
    }),
  getSubmissions: (assignmentId: string) =>
    request<ApiSubmission[]>(`/assignments/${encodeURIComponent(assignmentId)}/submissions`),
  submit: (assignmentId: string, code: string) =>
    request<ApiSubmission>(`/assignments/${encodeURIComponent(assignmentId)}/submissions`, {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
  reviewSubmission: (
    submissionId: string,
    input: { status: "GRADED" | "RETURNED"; score_percent: number | null; feedback: string },
  ) =>
    request<ApiSubmission>(`/submissions/${encodeURIComponent(submissionId)}/review`, {
      method: "PATCH",
      body: JSON.stringify(input),
    }),
  getNotifications: (limit = 20, offset = 0) =>
    request<ApiNotification[]>(
      `/notifications?limit=${encodeURIComponent(limit)}&offset=${encodeURIComponent(offset)}`,
    ),
  getNotificationUnreadCount: () =>
    request<ApiUnreadCount>("/notifications/unread-count"),
  markNotificationRead: (notificationId: string) =>
    request<ApiNotification>(
      `/notifications/${encodeURIComponent(notificationId)}/read`,
      { method: "PATCH" },
    ),
  markAllNotificationsRead: () =>
    request<void>("/notifications/read-all", { method: "POST" }),
  getPlatformAccess: () => request<ApiPlatformAccess>("/platform/access"),
  getPlatformOverview: () => request<ApiPlatformOverview>("/platform/overview"),
  getPlatformInfrastructure: () =>
    request<ApiPlatformInfrastructure>("/platform/infrastructure"),
  getPlatformEmail: () => request<ApiPlatformEmail>("/platform/email"),
  getPlatformSessions: (q?: string, limit = 30, offset = 0) =>
    request<ApiPlatformSessionList>(
      `/platform/sessions${queryString({ q, limit, offset })}`,
    ),
  getPlatformCredentials: () =>
    request<ApiPlatformCredential[]>("/platform/credentials"),
  getPlatformRegistrationOptions: () =>
    request<{ options: Record<string, unknown> }>("/platform/credentials/registration/options", {
      method: "POST",
    }),
  verifyPlatformRegistration: (name: string, credential: unknown) =>
    request<ApiPlatformCredential>("/platform/credentials/registration/verify", {
      method: "POST",
      body: JSON.stringify({ name, credential }),
    }),
  getPlatformAuthenticationOptions: () =>
    request<{ options: Record<string, unknown> }>(
      "/platform/credentials/authentication/options",
      { method: "POST" },
    ),
  verifyPlatformAuthentication: (credential: unknown) =>
    request<ApiPlatformCredential>("/platform/credentials/authentication/verify", {
      method: "POST",
      body: JSON.stringify({ credential }),
    }),
  renamePlatformCredential: (credentialId: string, name: string) =>
    request<ApiPlatformCredential>(
      `/platform/credentials/${encodeURIComponent(credentialId)}`,
      { method: "PATCH", body: JSON.stringify({ name }) },
    ),
  revokePlatformCredential: (credentialId: string) =>
    request<{ affected_count: number }>(
      `/platform/credentials/${encodeURIComponent(credentialId)}`,
      { method: "DELETE" },
    ),
  revokeOtherPlatformCredentials: () =>
    request<{ affected_count: number }>("/platform/credentials/actions/revoke-others", {
      method: "POST",
    }),
  elevatePlatformSession: (input: {
    current_password: string;
    totp_code?: string;
    recovery_code?: string;
  }) =>
    request<ApiPlatformAccess>("/platform/elevate", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  getPlatformMfa: () => request<ApiPlatformMfaStatus>("/platform/mfa"),
  startPlatformMfaEnrollment: () =>
    request<ApiPlatformMfaEnrollment>("/platform/mfa/enrollment", { method: "POST" }),
  verifyPlatformMfaEnrollment: (totpCode: string) =>
    request<ApiPlatformRecoveryCodes>("/platform/mfa/enrollment/verify", {
      method: "POST",
      body: JSON.stringify({ totp_code: totpCode }),
    }),
  regeneratePlatformRecoveryCodes: () =>
    request<ApiPlatformRecoveryCodes>("/platform/mfa/recovery-codes", { method: "POST" }),
  disablePlatformMfa: (proof: { totp_code?: string; recovery_code?: string }) =>
    request<ApiPlatformMfaStatus>("/platform/mfa", {
      method: "DELETE",
      body: JSON.stringify(proof),
    }),
  getPlatformUsers: (filters: {
    q?: string;
    status?: PlatformAccountState;
    limit?: number;
    offset?: number;
  } = {}) =>
    request<ApiPlatformUserList>(
      `/platform/users${queryString(filters)}`,
    ),
  getPlatformOrganizations: (q?: string, limit = 30, offset = 0) =>
    request<ApiPlatformOrganizationList>(
      `/platform/organizations${queryString({ q, limit, offset })}`,
    ),
  getPlatformSecurity: () =>
    request<ApiPlatformSecuritySummary>("/platform/security"),
  getPlatformAudit: (filters: {
    action?: string;
    actor_user_id?: string;
    target?: string;
    organization_id?: string;
    success?: "true" | "false";
    created_after?: string;
    created_before?: string;
    limit?: number;
    offset?: number;
  } = {}) =>
    request<ApiPlatformAuditEvent[]>(
      `/platform/audit${queryString({
        action: filters.action,
        actor_user_id: filters.actor_user_id,
        target: filters.target,
        organization_id: filters.organization_id,
        success: filters.success,
        created_after: filters.created_after,
        created_before: filters.created_before,
        limit: filters.limit ?? 50,
        offset: filters.offset,
      })}`,
    ),
  applyPlatformActions: (actions: PlatformPendingAction[]) =>
    request<{ applied_count: number; revoked_session_count: number }>(
      "/platform/actions/apply",
      { method: "POST", body: JSON.stringify({ actions }) },
    ),
  getAiStatus: () => request<ApiAiStatus>("/ai/status"),
  getTutorConversations: () => request<ApiTutorConversation[]>("/ai/conversations"),
  createTutorConversation: (input: { title?: string; assignment_id?: string | null }) =>
    request<ApiTutorConversation>("/ai/conversations", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  getTutorMessages: (conversationId: string) =>
    request<ApiTutorMessage[]>(
      `/ai/conversations/${encodeURIComponent(conversationId)}/messages`,
    ),
};
