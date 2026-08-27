/**
 * Vepna domain model (frontend).
 *
 * These types describe what the UI needs from the backend. Today they are
 * filled by the deterministic demo dataset in lib/data/demo/*; tomorrow the
 * same shapes come from REST endpoints (lib/api/client.ts). The UI never
 * imports demo data directly — only through lib/data/services/*.
 */

export type Role = "student" | "teacher" | "school_admin" | "platform_admin";

export interface DemoUser {
  id: string;
  name: string;
  /** Shown in the top bar / profile. */
  initials: string;
  role: Role;
  roleLabel: string;
  schoolName: string;
  /** Student's class / teacher's context line. */
  contextLine?: string;
}

/* ------------------------------------------------------------------ courses */

export type LessonStatus = "completed" | "current" | "locked" | "available";

export interface Course {
  id: string;
  name: string;
  description: string;
  /** 0–100; -1 signals "not started" without faking a number. */
  progressPercent: number;
  lessonCount: number;
  completedLessonCount: number;
  /** Deterministic estimate shown to the student ("~3 týdny"). */
  estimatedCompletion: string;
  difficultyLabel: "Začátečník" | "Střední" | "Pokročilý";
  accentInitial: string;
}

export type ContentBlock =
  | { kind: "p"; text: string }
  | { kind: "h"; text: string }
  | { kind: "code"; language: string; code: string }
  | { kind: "tip"; text: string }
  | { kind: "list"; items: string[] };

export interface Lesson {
  id: string;
  courseId: string;
  order: number;
  title: string;
  durationMin: number;
  summary: string;
  blocks: ContentBlock[];
  exerciseIds: string[];
}

export interface CourseDetail extends Course {
  lessons: Lesson[];
}

export function lessonStatus(
  lesson: Pick<Lesson, "order">,
  detail: Pick<CourseDetail, "lessons" | "completedLessonCount">,
): LessonStatus {
  const index = detail.lessons.findIndex((l) => l.order === lesson.order);
  if (index === -1) return "locked";
  if (index < detail.completedLessonCount) return "completed";
  if (index === detail.completedLessonCount) return "current";
  // Next-up lesson is available; everything after is locked until then.
  return index === detail.completedLessonCount + 1 ? "available" : "locked";
}

/* ---------------------------------------------------------------- exercises */

export type Difficulty = "lehka" | "stredni" | "tezka";

export const DIFFICULTY_LABELS: Record<Difficulty, string> = {
  lehka: "Lehká",
  stredni: "Střední",
  tezka: "Těžká",
};

export interface Exercise {
  id: string;
  courseId: string;
  courseName: string;
  title: string;
  description: string[];
  difficulty: Difficulty;
  estimatedMinutes: number;
  language: "python" | "html";
  starterCode: string;
  /**
   * Demo "execution" is a SAFE normalized string comparison against this
   * value — user code is never evaluated or executed anywhere.
   */
  expectedOutput: string;
  hints: [string, string, string];
}

/* ---------------------------------------------------------------- materials */

export type MaterialKind = "pdf" | "presentation" | "document" | "image" | "archive";

export const MATERIAL_KIND_META: Record<
  MaterialKind,
  { label: string; extension: string }
> = {
  pdf: { label: "PDF dokument", extension: ".pdf" },
  presentation: { label: "Prezentace", extension: ".pptx" },
  document: { label: "Dokument", extension: ".docx" },
  image: { label: "Obrázek", extension: ".png" },
  archive: { label: "Archiv", extension: ".zip" },
};

export interface Material {
  id: string;
  title: string;
  kind: MaterialKind;
  sizeBytes: number;
  uploadedAtIso: string;
  authorName: string;
  courseName: string;
  sharedWith: string;
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes >= 1_048_576) return `${(bytes / 1_048_576).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} kB`;
}

export function formatDateCs(iso: string): string {
  // Date-only values are calendar dates, not UTC instants; noon avoids a
  // previous-day shift in time zones west of UTC.
  const d = /^\d{4}-\d{2}-\d{2}$/.test(iso)
    ? new Date(`${iso}T12:00:00`)
    : new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("cs-CZ", {
    day: "numeric",
    month: "numeric",
    year: "numeric",
  });
}

/* ------------------------------------------------------------- dashboards */

export interface ActivityItem {
  id: string;
  icon: "check" | "code" | "trophy" | "book" | "upload";
  text: string;
  meta: string;
}

export interface Achievement {
  id: string;
  title: string;
  description: string;
  earned: boolean;
}

export interface UpcomingTask {
  id: string;
  title: string;
  courseName: string;
  dueLabel: string;
}

export interface SchoolClassRow {
  name: string;
  studentCount: number;
  averageProgress: number;
}

export interface SubmissionRow {
  id: string;
  studentName: string;
  className: string;
  exerciseTitle: string;
  submittedAtLabel: string;
  status: "graded" | "waiting" | "returned";
  scorePercent: number | null;
}

export const SUBMISSION_STATUS_LABELS: Record<SubmissionRow["status"], string> = {
  graded: "Ohodnoceno",
  waiting: "Čeká na opravu",
  returned: "Vráceno k opravě",
};

export interface SchoolOverview {
  totalStudents: number;
  activeStudentsThisWeek: number;
  totalTeachers: number;
  classCount: number;
  averageProgress: number;
  classes: SchoolClassRow[];
  /** Weekly engagement %, oldest → newest (12 weeks). */
  engagementTrend: number[];
  /** Average progress % over time, oldest → newest (8 months). */
  progressTrend: number[];
  trendLabels: string[];
  coursePerformance: { name: string; percent: number }[];
  recentActivity: ActivityItem[];
}

/* ------------------------------------------------------------ skill/progress */

export interface SkillProgress {
  skill: string;
  percent: number;
}

export interface StudentProgress {
  overallPercent: number;
  completedLessons: number;
  totalLessons: number;
  solvedExercises: number;
  totalExercises: number;
  currentStreakDays: number;
  /** Last 14 days, oldest → newest. */
  activityDays: boolean[];
  skills: SkillProgress[];
}
