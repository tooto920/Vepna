import { DEMO_COURSES, DEMO_EXERCISES, DEMO_LESSONS_BY_COURSE } from "@/lib/data/demo/courses";
import { demoStore } from "@/lib/data/demo-store";
import {
  ACHIEVEMENTS,
  RECENT_ACTIVITY,
  RECENT_SUBMISSIONS,
  SCHOOL_OVERVIEW,
  STRUGGLING_STUDENTS,
  STUDENT_PROGRESS,
  TEACHER_CLASSES,
  UPCOMING_TASKS,
} from "@/lib/data/demo/school";
import type {
  Achievement,
  ActivityItem,
  Course,
  CourseDetail,
  Exercise,
  Lesson,
  SchoolOverview,
  SchoolClassRow,
  StudentProgress,
  SubmissionRow,
  UpcomingTask,
} from "@/lib/data/types";
import { lessonStatus } from "@/lib/data/types";
import { DataServiceError, simulateLoad, type LoadScenario } from "@/lib/data/service-utils";

/* ------------------------------------------------------------------- courses */

export async function getCourses(scenario: LoadScenario = "ok"): Promise<Course[]> {
  return simulateLoad(scenario, () => (scenario === "empty" ? [] : structuredClone(DEMO_COURSES)));
}

export async function getCourseDetail(
  courseId: string,
  scenario: LoadScenario = "ok",
): Promise<CourseDetail> {
  return simulateLoad(scenario, () => {
    const base = DEMO_COURSES.find((c) => c.id === courseId);
    const lessons = DEMO_LESSONS_BY_COURSE[courseId];
    if (!base || !lessons) throw new DataServiceError("Kurz nebyl nalezen.");
    // Progress reflects live demo-store completions (mark-as-completed works).
    const visibleLessons = scenario === "empty" ? [] : lessons;
    const completed = visibleLessons.filter((l) => demoStore.completedLessonIds.has(l.id)).length;
    return {
      ...structuredClone(base),
      completedLessonCount: completed,
      progressPercent: visibleLessons.length ? Math.round((completed / visibleLessons.length) * 100) : 0,
      lessons: structuredClone(visibleLessons),
    };
  });
}

/* ---------------------------------------------------------------- exercises */

export async function getExercises(scenario: LoadScenario = "ok"): Promise<Exercise[]> {
  return simulateLoad(scenario, () => (scenario === "empty" ? [] : structuredClone(DEMO_EXERCISES)));
}

export async function getExercise(id: string, scenario: LoadScenario = "ok"): Promise<Exercise> {
  return simulateLoad(scenario, () => {
    const ex = DEMO_EXERCISES.find((e) => e.id === id);
    if (!ex) throw new DataServiceError("Úloha nebyla nalezena.");
    return structuredClone(ex);
  });
}

export function isExerciseAttempted(exerciseId: string): boolean {
  return demoStore.attemptedExerciseIds.has(exerciseId);
}

export function nextLessonForExercise(courseId: string): Lesson | null {
  const lessons = DEMO_LESSONS_BY_COURSE[courseId] ?? [];
  return (
    lessons.find((l) => lessonStatus(l, { lessons, completedLessonCount: countCompleted(lessons) }) === "current") ??
    null
  );
}

function countCompleted(lessons: Lesson[]): number {
  return lessons.filter((l) => demoStore.completedLessonIds.has(l.id)).length;
}

/* ---------------------------------------------------------------- dashboards */

export interface ContinueLearningItem {
  course: Course;
  nextLesson: Lesson | null;
}

export async function getStudentDashboard(scenario: LoadScenario = "ok"): Promise<{
  continueLearning: ContinueLearningItem[];
  overallPercent: number;
  activity: ActivityItem[];
  tasks: UpcomingTask[];
  achievements: Achievement[];
}> {
  return simulateLoad(scenario, () => {
    if (scenario === "empty") {
      return {
        continueLearning: [],
        overallPercent: 0,
        activity: [],
        tasks: [],
        achievements: [],
      };
    }
    const activeCourses = DEMO_COURSES.filter((c) => c.progressPercent >= 0 && c.progressPercent < 100);
    const continueLearning: ContinueLearningItem[] = activeCourses.map((course) => ({
      course,
      nextLesson:
        DEMO_LESSONS_BY_COURSE[course.id]?.find(
          (l) =>
            lessonStatus(l, { lessons: DEMO_LESSONS_BY_COURSE[course.id], completedLessonCount: countCompleted(DEMO_LESSONS_BY_COURSE[course.id]) }) ===
            "current",
        ) ?? null,
    }));
    return {
      continueLearning,
      overallPercent: STUDENT_PROGRESS.overallPercent,
      activity: RECENT_ACTIVITY,
      tasks: UPCOMING_TASKS,
      achievements: ACHIEVEMENTS,
    };
  });
}

export async function getTeacherDashboard(scenario: LoadScenario = "ok"): Promise<{
  classes: SchoolClassRow[];
  submissions: SubmissionRow[];
}> {
  return simulateLoad(scenario, () => ({
    classes: scenario === "empty" ? [] : Array.from(TEACHER_CLASSES),
    submissions: scenario === "empty" ? [] : structuredClone(RECENT_SUBMISSIONS),
  }));
}

export async function getSchoolOverview(scenario: LoadScenario = "ok"): Promise<SchoolOverview> {
  return simulateLoad(scenario, () =>
    scenario === "empty"
      ? {
          totalStudents: 0,
          activeStudentsThisWeek: 0,
          totalTeachers: 0,
          classCount: 0,
          averageProgress: 0,
          classes: [],
          engagementTrend: [],
          progressTrend: [],
          trendLabels: [],
          coursePerformance: [],
          recentActivity: [],
        }
      : structuredClone(SCHOOL_OVERVIEW),
  );
}

export async function getStrugglingStudents(scenario: LoadScenario = "ok") {
  return simulateLoad(scenario, () => (scenario === "empty" ? [] : structuredClone(STRUGGLING_STUDENTS)));
}

export async function getStudentProgress(scenario: LoadScenario = "ok"): Promise<StudentProgress> {
  return simulateLoad(scenario, () =>
    scenario === "empty"
      ? {
          overallPercent: 0,
          completedLessons: 0,
          totalLessons: 0,
          solvedExercises: 0,
          totalExercises: 0,
          currentStreakDays: 0,
          activityDays: [],
          skills: [],
        }
      : structuredClone(STUDENT_PROGRESS),
  );
}
