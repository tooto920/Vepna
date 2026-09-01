import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const { apiClientMock, streamTutorMessageMock, routerMock, ApiClientErrorMock } = vi.hoisted(() => {
  class ApiClientErrorMock extends Error {
    constructor(
      message: string,
      readonly status: number,
      readonly code = "ApiError",
    ) {
      super(message);
      this.name = "ApiClientError";
    }
  }
  return {
    ApiClientErrorMock,
    routerMock: { replace: vi.fn() },
    streamTutorMessageMock: vi.fn(),
    apiClientMock: {
      getMe: vi.fn(),
      getAiStatus: vi.fn(),
      getTutorConversations: vi.fn(),
      getClasses: vi.fn(),
      getAssignments: vi.fn(),
      getTutorMessages: vi.fn(),
      createTutorConversation: vi.fn(),
    },
  };
});

vi.mock("next/navigation", () => ({
  useRouter: () => routerMock,
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/lib/api-client", () => ({
  ApiClientError: ApiClientErrorMock,
  apiClient: apiClientMock,
  streamTutorMessage: streamTutorMessageMock,
}));

import { TutorView } from "@/components/tutor/tutor-view";

const conversation = {
  id: "conversation-1",
  title: "Cykly v Pythonu",
  assignment_id: "assignment-1",
  status: "ACTIVE",
  created_at: "2026-08-28T08:00:00Z",
  updated_at: "2026-08-28T08:00:00Z",
};

describe("TutorView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiClientMock.getMe.mockResolvedValue({
      user_id: "student-1",
      organization_id: "org-1",
      role: "STUDENT",
      expires_at: null,
    });
    apiClientMock.getAiStatus.mockResolvedValue({
      state: "online",
      available: true,
      message: "AI Tutor je připravený.",
      provider: null,
      model: null,
      model_available: null,
      latency_ms: null,
      last_success_at: null,
    });
    apiClientMock.getTutorConversations.mockResolvedValue([conversation]);
    apiClientMock.getClasses.mockResolvedValue([
      { id: "class-1", name: "1.A", academic_year: "2026/2027", student_count: 3 },
    ]);
    apiClientMock.getAssignments.mockResolvedValue([
      {
        id: "assignment-1",
        class_id: "class-1",
        lesson_id: "lesson-1",
        lesson_title: "Cykly",
        title: "Počítadlo sudých čísel",
        instructions: "Použij cyklus for.",
        due_at: null,
        status: "PUBLISHED",
        published_at: "2026-08-28T08:00:00Z",
      },
    ]);
    apiClientMock.getTutorMessages.mockResolvedValue([]);
    apiClientMock.createTutorConversation.mockResolvedValue(conversation);
    streamTutorMessageMock.mockImplementation(
      async (_conversationId: string, _content: string, callbacks: { onToken: (token: string) => void; onDone: (message: object) => void }) => {
        callbacks.onToken("Začni tím, že si vytvoříš počítadlo.");
        callbacks.onDone({
          id: "assistant-1",
          conversation_id: "conversation-1",
          role: "ASSISTANT",
          content: "Začni tím, že si vytvoříš počítadlo.",
          created_at: "2026-08-28T08:01:00Z",
        });
      },
    );
  });

  it("loads persisted context and streams a real API-backed turn", async () => {
    const user = userEvent.setup();
    render(<TutorView />);

    expect(await screen.findByRole("heading", { name: "AI Tutor" })).toBeInTheDocument();
    await waitFor(() => expect(apiClientMock.getTutorMessages).toHaveBeenCalledWith("conversation-1"));
    await user.type(screen.getByLabelText("Zpráva pro AI Tutora"), "Nevím, jak začít.");
    await user.click(screen.getByRole("button", { name: /Odeslat/ }));

    await waitFor(() => {
      expect(streamTutorMessageMock).toHaveBeenCalledWith(
        "conversation-1",
        "Nevím, jak začít.",
        expect.any(Object),
        expect.any(AbortSignal),
      );
    });
    expect(await screen.findByText("Začni tím, že si vytvoříš počítadlo.")).toBeInTheDocument();
  });

  it("keeps learning available and disables sending when the model is unavailable", async () => {
    apiClientMock.getAiStatus.mockResolvedValue({
      state: "model_unavailable",
      available: false,
      message: "AI server běží, ale nakonfigurovaný model není připravený.",
    });
    render(<TutorView />);

    expect(await screen.findByText("AI server běží, ale nakonfigurovaný model není připravený.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Odeslat/ })).toBeDisabled();
    expect(screen.getByRole("link", { name: "výukový prostor" })).toHaveAttribute("href", "/learn");
  });

  it("announces a successful copy action through the accessible button name", async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    apiClientMock.getTutorMessages.mockResolvedValue([
      {
        id: "assistant-1",
        conversation_id: "conversation-1",
        role: "ASSISTANT",
        content: "Nejdřív si vytvoř počítadlo.",
        created_at: "2026-08-28T08:01:00Z",
      },
    ]);
    render(<TutorView />);

    const copyButton = await screen.findByRole("button", { name: "Kopírovat odpověď" });
    await user.click(copyButton);

    expect(writeText).toHaveBeenCalledWith("Nejdřív si vytvoř počítadlo.");
    expect(
      await screen.findByRole("button", { name: "Odpověď zkopírována" }),
    ).toHaveTextContent("Zkopírováno");
  });

  it("redirects an expired authenticated session without showing tutor data", async () => {
    apiClientMock.getMe.mockRejectedValue(new ApiClientErrorMock("Přihlášení vypršelo.", 401));
    render(<TutorView />);

    await waitFor(() => expect(routerMock.replace).toHaveBeenCalledWith("/login?reason=expired"));
    expect(screen.queryByText("Cykly v Pythonu")).not.toBeInTheDocument();
  });
});
