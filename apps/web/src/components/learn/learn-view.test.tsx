import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const { apiClientMock, ApiClientErrorMock } = vi.hoisted(() => {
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
      getClasses: vi.fn(),
      getCourses: vi.fn(),
      getClassStudents: vi.fn(),
      getAssignments: vi.fn(),
      getLessons: vi.fn(),
      getSubmissions: vi.fn(),
      submit: vi.fn(),
    },
  };
});

vi.mock("@/lib/api-client", () => ({
  ApiClientError: ApiClientErrorMock,
  apiClient: apiClientMock,
}));

import { LearnView } from "@/components/learn/learn-view";

describe("LearnView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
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
    apiClientMock.getAssignments.mockResolvedValue([
      {
        id: "assignment-1",
        class_id: "class-1",
        lesson_id: "lesson-1",
        lesson_title: "První výpis",
        title: "Ahoj Vepno",
        instructions: "Vypiš pozdrav.",
        due_at: null,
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
    apiClientMock.submit.mockResolvedValue({ attempt_no: 1 });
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
    apiClientMock.getMe.mockRejectedValue(new ApiClientErrorMock("Neplatné přihlašovací údaje.", 401));
    render(<LearnView />);

    expect(await screen.findByText("Přihlášení je potřeba")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Přejít na přihlášení" })).toHaveAttribute("href", "/login");
  });
});
