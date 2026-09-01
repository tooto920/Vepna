import { afterEach, describe, expect, it, vi } from "vitest";
import { apiClient, streamTutorMessage } from "@/lib/api-client";

describe("apiClient", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.cookie = "vepna_csrf=; Max-Age=0; Path=/";
    document.cookie = "__Host-vepna_csrf=; Max-Age=0; Path=/";
  });

  it("sends credentials and returns typed JSON for authenticated reads", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify([{ id: "class-1", name: "8.B", academic_year: "2025/2026", student_count: 2 }]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiClient.getClasses()).resolves.toEqual([
      { id: "class-1", name: "8.B", academic_year: "2025/2026", student_count: 2 },
    ]);
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/classes",
      expect.objectContaining({
        credentials: "include",
        headers: expect.objectContaining({ Accept: "application/json" }),
      }),
    );
  });

  it("maps structured API errors without exposing response parsing details", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: { code: "AuthenticationError", message: "Přihlášení je potřeba." },
          }),
          {
          status: 401,
          headers: { "Content-Type": "application/json" },
          },
        ),
      ),
    );

    await expect(apiClient.getMe()).rejects.toMatchObject({
      message: "Přihlášení je potřeba.",
      status: 401,
      code: "AuthenticationError",
    });
  });

  it("encodes resource identifiers and submits JSON", async () => {
    document.cookie = "vepna_csrf=csrf-test-token-with-more-than-32-characters; Path=/";
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "submission-1" }), { status: 201 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await apiClient.submit("assignment/with spaces", "print('ok')");

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/assignments/assignment%2Fwith%20spaces/submissions",
      expect.objectContaining({
        method: "POST",
        credentials: "include",
        body: JSON.stringify({ code: "print('ok')" }),
        headers: expect.objectContaining({
          "Content-Type": "application/json",
          "X-CSRF-Token": "csrf-test-token-with-more-than-32-characters",
        }),
      }),
    );
  });

  it("does not add a CSRF header to safe reads", async () => {
    document.cookie = "vepna_csrf=csrf-test-token-with-more-than-32-characters; Path=/";
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    ));
    vi.stubGlobal("fetch", fetchMock);

    await apiClient.getClasses();

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/classes",
      expect.objectContaining({
        headers: expect.not.objectContaining({ "X-CSRF-Token": expect.anything() }),
      }),
    );
  });

  it("handles an empty logout response", async () => {
    document.cookie = "vepna_csrf=csrf-test-token-with-more-than-32-characters; Path=/";
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));

    await expect(apiClient.logout()).resolves.toBeUndefined();
  });

  it("sends CSRF-protected review mutations without client identity fields", async () => {
    document.cookie = "vepna_csrf=csrf-test-token-with-more-than-32-characters; Path=/";
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "submission-1", status: "GRADED" }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await apiClient.reviewSubmission("submission-1", {
      status: "GRADED",
      score_percent: 95,
      feedback: "Výborně.",
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/submissions/submission-1/review",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ status: "GRADED", score_percent: 95, feedback: "Výborně." }),
        headers: expect.objectContaining({
          "X-CSRF-Token": "csrf-test-token-with-more-than-32-characters",
        }),
      }),
    );
  });

  it("uses bounded notification reads and CSRF-protected read mutations", async () => {
    document.cookie = "vepna_csrf=csrf-test-token-with-more-than-32-characters; Path=/";
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: "notification-1", read_at: "now" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    await apiClient.getNotifications(20, 0);
    await apiClient.markNotificationRead("notification/1");

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/notifications?limit=20&offset=0",
      expect.objectContaining({ credentials: "include" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/notifications/notification%2F1/read",
      expect.objectContaining({
        method: "PATCH",
        headers: expect.objectContaining({
          "X-CSRF-Token": "csrf-test-token-with-more-than-32-characters",
        }),
      }),
    );
  });

  it("encodes progress search, filters and pagination without identity selectors", async () => {
    const fetchMock = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await apiClient.getAssignments("class/1", {
      q: "cyklus for",
      courseId: "course/1",
      state: "SUBMITTED",
      sort: "NEWEST",
    });
    await apiClient.getClassSubmissions("class/1", {
      q: "Eliška",
      status: "GRADED",
      limit: 50,
      offset: 0,
    });

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/classes/class%2F1/assignments?q=cyklus+for&course_id=course%2F1&state=SUBMITTED&sort=NEWEST",
    );
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8000/classes/class%2F1/submissions?q=Eli%C5%A1ka&status=GRADED&limit=50&offset=0",
    );
  });

  it("parses authenticated tutor SSE tokens and completion", async () => {
    document.cookie = "vepna_csrf=csrf-test-token-with-more-than-32-characters; Path=/";
    const doneMessage = {
      id: "message-2",
      conversation_id: "conversation-1",
      role: "ASSISTANT",
      content: "Zkus nejdřív popsat podmínku.",
      created_at: "2026-08-28T10:00:00Z",
    };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        `event: token\ndata: {"content":"Zkus "}\n\nevent: token\ndata: {"content":"podmínku."}\n\nevent: done\ndata: ${JSON.stringify({ message: doneMessage, latency_ms: 42 })}\n\n`,
        { status: 200, headers: { "Content-Type": "text/event-stream" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    const onToken = vi.fn();
    const onDone = vi.fn();

    await streamTutorMessage(
      "conversation-1",
      "Nevím, jak začít.",
      { onToken, onDone },
    );

    expect(onToken.mock.calls.flat()).toEqual(["Zkus ", "podmínku."]);
    expect(onDone).toHaveBeenCalledWith(doneMessage, 42);
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/ai/conversations/conversation-1/messages",
      expect.objectContaining({
        method: "POST",
        credentials: "include",
        headers: expect.objectContaining({
          "X-CSRF-Token": "csrf-test-token-with-more-than-32-characters",
        }),
        body: JSON.stringify({ content: "Nevím, jak začít." }),
      }),
    );
  });

  it("rejects a tutor stream that closes without a completion event", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response('event: token\ndata: {"content":"Nedokončeno"}\n\n', {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        }),
      ),
    );

    await expect(
      streamTutorMessage("conversation-1", "Dotaz", {
        onToken: vi.fn(),
        onDone: vi.fn(),
      }),
    ).rejects.toMatchObject({ code: "AiIncompleteResponse", status: 503 });
  });
});
