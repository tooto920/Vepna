import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const { apiClientMock } = vi.hoisted(() => ({
  apiClientMock: {
    getMyProgress: vi.fn(),
    getClassInsights: vi.fn(),
    getClassSubmissions: vi.fn(),
  },
}));

vi.mock("@/lib/api-client", () => ({
  ApiClientError: class ApiClientError extends Error {},
  apiClient: apiClientMock,
}));

import { ProgressOverview } from "@/components/learn/progress-overview";

const totals = {
  total_assignments: 4,
  submitted_assignments: 3,
  graded_assignments: 2,
  awaiting_grading: 1,
  returned_assignments: 0,
  missing_assignments: 1,
  completion_percent: 75,
  average_score_percent: 88,
};

describe("ProgressOverview", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiClientMock.getMyProgress.mockResolvedValue({
      summary: totals,
      courses: [{ course_id: "course-1", course_title: "Python", ...totals }],
      courses_truncated: false,
      next_assignment: {
        assignment_id: "assignment-1",
        class_id: "class-1",
        course_id: "course-1",
        course_title: "Python",
        lesson_title: "Podmínky",
        title: "Vstupenka do kina",
        due_at: "2026-09-01T12:00:00Z",
        state: "NOT_SUBMITTED",
        score_percent: null,
        feedback: null,
        submitted_at: null,
      },
      recent_results: [{
        assignment_id: "assignment-2",
        class_id: "class-1",
        course_id: "course-1",
        course_title: "Python",
        lesson_title: "Proměnné",
        title: "Výpočet obvodu",
        due_at: null,
        state: "GRADED",
        score_percent: 92,
        feedback: "Správné a čitelné řešení.",
        submitted_at: "2026-08-30T12:00:00Z",
      }],
    });
    apiClientMock.getClassInsights.mockResolvedValue({
      class_id: "class-1",
      class_name: "1.A",
      student_count: 2,
      published_assignment_count: 2,
      expected_submissions: 4,
      ...totals,
      courses: [{ course_id: "course-1", course_title: "Python", ...totals }],
      courses_truncated: false,
      assignments_truncated: false,
      students_truncated: false,
      assignments: [{
        assignment_id: "assignment-1",
        title: "Vstupenka do kina",
        course_id: "course-1",
        course_title: "Python",
        due_at: null,
        student_count: 2,
        submitted_count: 1,
        graded_count: 0,
        grading_backlog: 1,
        missing_count: 1,
        completion_percent: 50,
      }],
      students: [{ student_user_id: "student-1", student_name: "Eliška Novotná", ...totals }],
    });
    apiClientMock.getClassSubmissions.mockResolvedValue([{
      submission_id: "submission-1",
      assignment_id: "assignment-1",
      assignment_title: "Vstupenka do kina",
      course_id: "course-1",
      course_title: "Python",
      student_user_id: "student-1",
      student_name: "Eliška Novotná",
      attempt_no: 1,
      status: "SUBMITTED",
      score_percent: null,
      submitted_at: "2026-08-31T08:00:00Z",
      reviewed_at: null,
    }]);
  });

  it("shows persisted student completion, next work and recent result", async () => {
    render(<ProgressOverview role="STUDENT" classId="class-1" refreshKey={0} />);

    expect(await screen.findByRole("heading", { name: "Můj studijní pokrok" })).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Celkové dokončení úloh" })).toHaveAttribute("aria-valuenow", "75");
    expect(screen.getByText("Vstupenka do kina")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Otevřít úlohu" })).toHaveAttribute("href", "#assignment-assignment-1");
    expect(screen.getByText("92 %")).toBeInTheDocument();
  });

  it("has explicit empty states when a student has no assignments or grades", async () => {
    apiClientMock.getMyProgress.mockResolvedValue({
      summary: { ...totals, total_assignments: 0, submitted_assignments: 0, graded_assignments: 0, missing_assignments: 0, completion_percent: 0, average_score_percent: null },
      courses: [],
      courses_truncated: false,
      next_assignment: null,
      recent_results: [],
    });
    render(<ProgressOverview role="STUDENT" classId={null} refreshKey={0} />);

    expect(await screen.findByText("Vše je odevzdané")).toBeInTheDocument();
    expect(screen.getByText("Zatím bez hodnocení")).toBeInTheDocument();
  });

  it("shows a retryable error without replacing it with fabricated progress", async () => {
    apiClientMock.getMyProgress.mockRejectedValue(new Error("offline"));
    render(<ProgressOverview role="STUDENT" classId="class-1" refreshKey={0} />);

    expect(await screen.findByText("Pokrok se nepodařilo načíst")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zkusit znovu" })).toBeInTheDocument();
    expect(screen.queryByText("Můj studijní pokrok")).not.toBeInTheDocument();
  });

  it("renders a structural skeleton while progress is still loading", () => {
    apiClientMock.getMyProgress.mockReturnValue(new Promise(() => undefined));
    render(<ProgressOverview role="STUDENT" classId="class-1" refreshKey={0} />);

    expect(screen.getByLabelText("Načítání studijního pokroku")).toBeInTheDocument();
  });

  it("shows teacher insights and applies bounded server-side submission filters", async () => {
    const user = userEvent.setup();
    render(<ProgressOverview role="TEACHER" classId="class-1" refreshKey={0} />);

    expect(await screen.findByRole("heading", { name: "Přehled třídy 1.A" })).toBeInTheDocument();
    expect((await screen.findAllByText("Eliška Novotná")).length).toBeGreaterThan(0);
    await user.type(screen.getByLabelText("Student nebo úloha"), "kina");
    await user.selectOptions(screen.getByLabelText("Kurz"), "course-1");
    await user.selectOptions(screen.getByLabelText("Úloha"), "assignment-1");
    await user.selectOptions(screen.getByLabelText("Stav"), "SUBMITTED");
    await user.selectOptions(screen.getByLabelText("Řazení"), "OLDEST");

    await waitFor(() => expect(apiClientMock.getClassSubmissions).toHaveBeenLastCalledWith(
      "class-1",
      expect.objectContaining({
        q: "kina",
        courseId: "course-1",
        assignmentId: "assignment-1",
        status: "SUBMITTED",
        sort: "OLDEST",
        limit: 50,
      }),
    ));
  });

  it("does not request teacher data before a class is selected", () => {
    render(<ProgressOverview role="TEACHER" classId={null} refreshKey={0} />);
    expect(apiClientMock.getClassInsights).not.toHaveBeenCalled();
    expect(apiClientMock.getClassSubmissions).not.toHaveBeenCalled();
  });
});
