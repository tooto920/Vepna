import type {
  Achievement,
  ActivityItem,
  Material,
  SchoolOverview,
  StudentProgress,
  SubmissionRow,
  UpcomingTask,
} from "@/lib/data/types";

/**
 * Deterministic demo datasets for dashboards, progress and materials.
 * All series are fixed constants — charts never re-randomize on render.
 */

/* ---------------------------------------------------------------- student */

export const STUDENT_OVERALL_PERCENT = 68;

export const RECENT_ACTIVITY: ActivityItem[] = [
  { id: "a1", icon: "check", text: "Dokončil lekci Podmínky (if / else)", meta: "Python · včera" },
  { id: "a2", icon: "code", text: "Vyřešil úlohu Známka a podmínka", meta: "Python · včera" },
  { id: "a3", icon: "trophy", text: "Získal odznak „Tři dny v řadě“", meta: "Před 2 dny" },
  { id: "a4", icon: "book", text: "Dokončil lekci Box model", meta: "Web Development · před 3 dny" },
  { id: "a5", icon: "code", text: "Vyřešil úlohu Nadpis a odstavec", meta: "Web Development · před 3 dny" },
];

export const UPCOMING_TASKS: UpcomingTask[] = [
  { id: "t1", title: "Funkce — cvičení do hodiny", courseName: "Python", dueLabel: "Zítra" },
  { id: "t2", title: "Vlastní web — osnova", courseName: "Web Development", dueLabel: "Čtvrtek" },
  { id: "t3", title: "Render scény s osvětlením", courseName: "3D / Blender", dueLabel: "Příští týden" },
];

export const ACHIEVEMENTS: Achievement[] = [
  { id: "ach1", title: "První lekce", description: "Dokonči svou první lekci", earned: true },
  { id: "ach2", title: "Tři dny v řadě", description: "Uč se 3 dny za sebou", earned: true },
  { id: "ach3", title: "Mistr smyček", description: "Dokonči kapitolu o smyčkách", earned: false },
  { id: "ach4", title: "Stříbrný kódér", description: "Vyřeš 25 úloh", earned: true },
  { id: "ach5", title: "Týden v řadě", description: "Uč se 7 dní za sebou", earned: false },
];

export const STUDENT_PROGRESS: StudentProgress = {
  overallPercent: 68,
  completedLessons: 22,
  totalLessons: 43,
  solvedExercises: 17,
  totalExercises: 31,
  currentStreakDays: 6,
  activityDays: [true, true, false, true, true, true, false, true, true, true, true, false, true, true],
  skills: [
    { skill: "Proměnné a výrazy", percent: 88 },
    { skill: "Podmínky", percent: 81 },
    { skill: "HTML & CSS", percent: 84 },
    { skill: "Funkce", percent: 72 },
    { skill: "Smyčky", percent: 65 },
    { skill: "3D modelování", percent: 41 },
  ],
};

/* ---------------------------------------------------------------- teacher */

export const TEACHER_CLASSES = [
  { name: "8.A", studentCount: 28, averageProgress: 67 },
  { name: "8.B", studentCount: 26, averageProgress: 74 },
  { name: "9.A", studentCount: 24, averageProgress: 58 },
] as const;

export const RECENT_SUBMISSIONS: SubmissionRow[] = [
  { id: "s1", studentName: "Ana Krásná", className: "8.A", exerciseTitle: "Známka a podmínka", submittedAtLabel: "8:14", status: "waiting", scorePercent: null },
  { id: "s2", studentName: "Ben Nový", className: "8.B", exerciseTitle: "Obvod obdélníku", submittedAtLabel: "7:52", status: "graded", scorePercent: 92 },
  { id: "s3", studentName: "Cilka Malá", className: "8.A", exerciseTitle: "Jméno a věk v proměnných", submittedAtLabel: "7:30", status: "graded", scorePercent: 100 },
  { id: "s4", studentName: "David Šik", className: "9.A", exerciseTitle: "Nadpis a odstavec", submittedAtLabel: "Včera", status: "returned", scorePercent: 45 },
  { id: "s5", studentName: "Ela Vavrová", className: "8.B", exerciseTitle: "Známka a podmínka", submittedAtLabel: "Včera", status: "waiting", scorePercent: null },
  { id: "s6", studentName: "Filip Dostál", className: "9.A", exerciseTitle: "První výpis do konzole", submittedAtLabel: "Včera", status: "graded", scorePercent: 88 },
];

export const STRUGGLING_STUDENTS = [
  { name: "David Šik", className: "9.A", courseName: "Web Development", progressPercent: 32, lastActiveLabel: "před 5 dny" },
  { name: "Gita Horáková", className: "8.A", courseName: "Python", progressPercent: 38, lastActiveLabel: "před 4 dny" },
  { name: "Hanuš Trávníček", className: "9.A", courseName: "Python", progressPercent: 41, lastActiveLabel: "včera" },
] as const;

/* ------------------------------------------------------------ school admin */

export const SCHOOL_OVERVIEW: SchoolOverview = {
  totalStudents: 428,
  activeStudentsThisWeek: 391,
  totalTeachers: 31,
  classCount: 19,
  averageProgress: 71,
  classes: [
    { name: "6.A", studentCount: 24, averageProgress: 63 },
    { name: "6.B", studentCount: 25, averageProgress: 66 },
    { name: "7.A", studentCount: 22, averageProgress: 69 },
    { name: "7.B", studentCount: 23, averageProgress: 64 },
    { name: "8.A", studentCount: 28, averageProgress: 67 },
    { name: "8.B", studentCount: 26, averageProgress: 74 },
    { name: "9.A", studentCount: 24, averageProgress: 58 },
    { name: "9.B", studentCount: 21, averageProgress: 77 },
  ],
  engagementTrend: [62, 64, 61, 66, 69, 67, 71, 70, 73, 74, 72, 75],
  progressTrend: [55, 58, 57, 61, 63, 66, 69, 71],
  trendLabels: ["Zář", "Říj", "Lis", "Pro", "Led", "Úno", "Bře", "Dub"],
  coursePerformance: [
    { name: "Python", percent: 78 },
    { name: "Web Development", percent: 69 },
    { name: "3D / Blender", percent: 61 },
    { name: "Game Development", percent: 44 },
  ],
  recentActivity: [
    { id: "sa1", icon: "upload", text: "Mgr. Svobodová nahrála materiál „Základy CSS“", meta: "dnes" },
    { id: "sa2", icon: "check", text: "Třída 8.B dokončila lekci Funkce", meta: "dnes" },
    { id: "sa3", icon: "trophy", text: "Nejaktivnější třída týdne: 8.B (91 %)", meta: "tento týden" },
    { id: "sa4", icon: "book", text: "Do kurzu Game Development bylo zapsáno 12 žáků", meta: "včera" },
  ],
};

/* --------------------------------------------------------------- materials */

export const DEMO_MATERIALS: Material[] = [
  { id: "m1", title: "Základy CSS — přehled vlastností", kind: "pdf", sizeBytes: 1_240_000, uploadedAtIso: "2026-03-02", authorName: "Mgr. Petra Svobodová", courseName: "Web Development", sharedWith: "8.A, 8.B" },
  { id: "m2", title: "Funkce v Pythonu — prezentace do hodiny", kind: "presentation", sizeBytes: 3_480_000, uploadedAtIso: "2026-03-01", authorName: "Mgr. Petra Svobodová", courseName: "Python", sharedWith: "8.A, 8.B, 9.A" },
  { id: "m3", title: "Cvičení — pracovní list k podmínkám", kind: "document", sizeBytes: 420_000, uploadedAtIso: "2026-02-27", authorName: "Mgr. Petr Malý", courseName: "Python", sharedWith: "8.B" },
  { id: "m4", title: "Blender — klávesové zkratky (plakát)", kind: "image", sizeBytes: 2_150_000, uploadedAtIso: "2026-02-25", authorName: "Mgr. Jana Kufová", courseName: "3D / Blender", sharedWith: "7.A, 7.B" },
  { id: "m5", title: "Zdrojové soubory projektu Web", kind: "archive", sizeBytes: 860_000, uploadedAtIso: "2026-02-21", authorName: "Mgr. Petra Svobodová", courseName: "Web Development", sharedWith: "8.A" },
  { id: "m6", title: "Pygame — instalační příručka", kind: "pdf", sizeBytes: 310_000, uploadedAtIso: "2026-02-18", authorName: "Mgr. Petr Malý", courseName: "Game Development", sharedWith: "Volitelný seminář" },
];
