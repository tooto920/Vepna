import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const { apiClientMock, ApiClientErrorMock, routerMock } = vi.hoisted(() => {
  class ApiClientErrorMock extends Error {
    constructor(message: string, readonly status: number) {
      super(message);
      this.name = "ApiClientError";
    }
  }

  return {
    ApiClientErrorMock,
    apiClientMock: {
      getMe: vi.fn(),
      getOrganization: vi.fn(),
      getOrganizationMembers: vi.fn(),
      getClasses: vi.fn(),
      createClass: vi.fn(),
      getCourses: vi.fn(),
      createCourse: vi.fn(),
      getClassStudents: vi.fn(),
      addClassStudent: vi.fn(),
      getClassTeachers: vi.fn(),
      addClassTeacher: vi.fn(),
      getAssignments: vi.fn(),
      createAssignment: vi.fn(),
      publishAssignment: vi.fn(),
      getLessons: vi.fn(),
      createLesson: vi.fn(),
      getSubmissions: vi.fn(),
      getMyProgress: vi.fn(),
      getClassInsights: vi.fn(),
      getClassSubmissions: vi.fn(),
      submit: vi.fn(),
      reviewSubmission: vi.fn(),
      logout: vi.fn(),
    },
    routerMock: { replace: vi.fn(), refresh: vi.fn() },
  };
});

vi.mock("next/navigation", () => ({
  useRouter: () => routerMock,
}));

vi.mock("@/lib/api-client", () => ({
  ApiClientError: ApiClientErrorMock,
  apiClient: apiClientMock,
}));

import { LearnView } from "@/components/learn/learn-view";

describe("LearnView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState({}, "", "/learn");
    apiClientMock.getMe.mockResolvedValue({
      user_id: "student-1",
      organization_id: "org-1",
      role: "STUDENT",
      expires_at: null,
    });
    apiClientMock.getOrganization.mockResolvedValue({
      id: "org-1",
      name: "ZŠ Komenského",
      slug: "school-a",
      status: "ACTIVE",
    });
    apiClientMock.getClasses.mockResolvedValue([
      { id: "class-1", name: "8.B", academic_year: "2026/2027", student_count: 1 },
    ]);
    apiClientMock.getCourses.mockResolvedValue([
      { id: "course-1", title: "Python základy", description: "", status: "PUBLISHED" },
    ]);
    apiClientMock.getClassStudents.mockResolvedValue([]);
    apiClientMock.getClassTeachers.mockResolvedValue([]);
    apiClientMock.getOrganizationMembers.mockResolvedValue([]);
    apiClientMock.getAssignments.mockResolvedValue([
      {
        id: "assignment-1",
        class_id: "class-1",
        lesson_id: "lesson-1",
        lesson_title: "První výpis",
        title: "Ahoj Vepno",
        instructions: "Vypiš pozdrav.",
        due_at: null,
        status: "PUBLISHED",
        published_at: "2026-08-28T08:00:00Z",
      },
    ]);
    apiClientMock.getLessons.mockResolvedValue([
      {
        id: "lesson-1",
        course_id: "course-1",
        position: 1,
        title: "První výpis",
        summary: "Použij print.",
        content: {},
        estimated_minutes: 10,
      },
    ]);
    apiClientMock.getSubmissions.mockResolvedValue([]);
    apiClientMock.getMyProgress.mockResolvedValue({
      summary: { total_assignments: 1, submitted_assignments: 0, graded_assignments: 0, awaiting_grading: 0, returned_assignments: 0, missing_assignments: 1, completion_percent: 0, average_score_percent: null },
      courses: [],
      courses_truncated: false,
      next_assignment: null,
      recent_results: [],
    });
    apiClientMock.getClassInsights.mockResolvedValue({
      class_id: "class-1", class_name: "8.B", student_count: 1, published_assignment_count: 1, expected_submissions: 1,
      total_assignments: 1, submitted_assignments: 0, graded_assignments: 0, awaiting_grading: 0, returned_assignments: 0, missing_assignments: 1, completion_percent: 0, average_score_percent: null,
      courses: [], assignments: [], students: [], courses_truncated: false, assignments_truncated: false, students_truncated: false,
    });
    apiClientMock.getClassSubmissions.mockResolvedValue([]);
    apiClientMock.submit.mockResolvedValue({
      id: "submission-1",
      assignment_id: "assignment-1",
      student_user_id: "student-1",
      student_name: "Eliška Novotná",
      attempt_no: 1,
      code: "print('Ahoj')",
      status: "SUBMITTED",
      score_percent: null,
      feedback: null,
      submitted_at: "2026-08-28T08:00:00Z",
      reviewed_by_user_id: null,
      reviewed_at: null,
    });
    apiClientMock.logout.mockResolvedValue(undefined);
  });

  it("loads the real workflow and submits a student solution", async () => {
    const user = userEvent.setup();
    render(<LearnView />);

    expect(await screen.findByRole("heading", { name: "Výukový prostor" })).toBeInTheDocument();
    expect(await screen.findByText("Ahoj Vepno")).toBeInTheDocument();

    await user.type(await screen.findByLabelText("Vaše řešení"), "print('Ahoj')");
    await user.click(screen.getByRole("button", { name: "Odevzdat řešení" }));

    await waitFor(() => expect(apiClientMock.submit).toHaveBeenCalledWith("assignment-1", "print('Ahoj')"));
    expect(await screen.findByText("Odevzdání č. 1 přijato")).toBeInTheDocument();
  });

  it("offers a login link for an expired or missing session", async () => {
    apiClientMock.getMe.mockRejectedValue(new ApiClientErrorMock("Libovolná bezpečná zpráva.", 401));
    render(<LearnView />);

    expect(await screen.findByText("Přihlášení je potřeba")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Přejít na přihlášení" })).toHaveAttribute("href", "/login");
  });

  it("revokes the server session before leaving the application", async () => {
    const user = userEvent.setup();
    render(<LearnView />);

    await user.click(await screen.findByRole("button", { name: "Odhlásit se" }));

    await waitFor(() => expect(apiClientMock.logout).toHaveBeenCalledOnce());
    expect(routerMock.replace).toHaveBeenCalledWith("/login?reason=logged-out");
    expect(routerMock.refresh).toHaveBeenCalledOnce();
  });

  it("lets a teacher create content, publish a draft and review a submission", async () => {
    const user = userEvent.setup();
    apiClientMock.getMe.mockResolvedValue({
      user_id: "teacher-1",
      organization_id: "org-1",
      role: "TEACHER",
      expires_at: null,
    });
    apiClientMock.getAssignments.mockResolvedValue([
      {
        id: "assignment-1",
        class_id: "class-1",
        lesson_id: "lesson-1",
        lesson_title: "První výpis",
        title: "Ahoj Vepno",
        instructions: "Vypiš pozdrav.",
        due_at: null,
        status: "DRAFT",
        published_at: null,
      },
    ]);
    apiClientMock.createCourse.mockResolvedValue({ id: "course-2", title: "Algoritmy", description: "", status: "PUBLISHED" });
    apiClientMock.publishAssignment.mockResolvedValue({
      id: "assignment-1",
      class_id: "class-1",
      lesson_id: "lesson-1",
      lesson_title: "První výpis",
      title: "Ahoj Vepno",
      instructions: "Vypiš pozdrav.",
      due_at: null,
      status: "PUBLISHED",
      published_at: "2026-08-28T08:00:00Z",
    });
    const submission = {
      id: "submission-1",
      assignment_id: "assignment-1",
      student_user_id: "student-1",
      student_name: "Eliška Novotná",
      attempt_no: 1,
      code: "print('Ahoj')",
      status: "SUBMITTED",
      score_percent: null,
      feedback: null,
      submitted_at: "2026-08-28T08:00:00Z",
      reviewed_by_user_id: null,
      reviewed_at: null,
    };
    apiClientMock.getSubmissions.mockResolvedValue([submission]);
    apiClientMock.reviewSubmission.mockResolvedValue({
      ...submission,
      status: "GRADED",
      score_percent: 95,
      feedback: { message: "Výborně." },
      reviewed_by_user_id: "teacher-1",
      reviewed_at: "2026-08-28T09:00:00Z",
    });

    render(<LearnView />);
    expect(await screen.findByTestId("teacher-tools")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Název kurzu"), "Algoritmy");
    await user.click(screen.getByRole("button", { name: "Vytvořit kurz" }));
    await waitFor(() => expect(apiClientMock.createCourse).toHaveBeenCalledWith({ title: "Algoritmy", description: "" }));

    await user.click(await screen.findByTestId("publish-assignment-1"));
    await waitFor(() => expect(apiClientMock.publishAssignment).toHaveBeenCalledWith("assignment-1"));
    await user.click(screen.getByRole("button", { name: "Načíst odevzdání" }));
    expect(await screen.findByText("Eliška Novotná")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Hodnocení v procentech"), "95");
    await user.type(screen.getByLabelText("Zpětná vazba"), "Výborně.");
    await user.click(screen.getByRole("button", { name: "Uložit hodnocení" }));
    await waitFor(() => expect(apiClientMock.reviewSubmission).toHaveBeenCalledWith("submission-1", {
      status: "GRADED",
      score_percent: 95,
      feedback: "Výborně.",
    }));
  });

  it("exposes organization-local class management only to the school admin", async () => {
    const user = userEvent.setup();
    apiClientMock.getMe.mockResolvedValue({
      user_id: "admin-1",
      organization_id: "org-1",
      role: "SCHOOL_ADMIN",
      expires_at: null,
    });
    apiClientMock.createClass.mockResolvedValue({ id: "class-2", name: "2.B", academic_year: "2026/2027", student_count: 0 });
    render(<LearnView />);

    expect(await screen.findByTestId("admin-tools")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Název třídy"), "2.B");
    await user.click(screen.getByRole("button", { name: "Vytvořit třídu" }));
    await waitFor(() => expect(apiClientMock.createClass).toHaveBeenCalledWith({ name: "2.B", academic_year: "2026/2027" }));
  });

  it("keeps assignment search, course, status and sort in a shareable safe URL", async () => {
    const user = userEvent.setup();
    render(<LearnView />);

    await user.type(await screen.findByLabelText("Hledat úlohu"), "pozdrav");
    await user.selectOptions(screen.getByLabelText("Kurz", { exact: true }), "course-1");
    await user.selectOptions(screen.getByLabelText("Stav", { exact: true }), "GRADED");
    await user.selectOptions(screen.getByLabelText("Řazení", { exact: true }), "NEWEST");

    await waitFor(() => {
      expect(window.location.search).toContain("assignment_q=pozdrav");
      expect(window.location.search).toContain("assignment_course=course-1");
      expect(window.location.search).toContain("assignment_state=GRADED");
      expect(window.location.search).toContain("assignment_sort=NEWEST");
    });
    expect(window.location.search).not.toContain("user_id");
    expect(window.location.search).not.toContain("organization_id");
  });
});
