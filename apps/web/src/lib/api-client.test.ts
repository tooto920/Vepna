import { afterEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";

describe("apiClient", () => {
  afterEach(() => {
    vi.restoreAllMocks();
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
        new Response(JSON.stringify({ error: { message: "Přihlášení je potřeba." } }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(apiClient.getMe()).rejects.toMatchObject({
      message: "Přihlášení je potřeba.",
      status: 401,
    });
  });

  it("encodes resource identifiers and submits JSON", async () => {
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
        headers: expect.objectContaining({ "Content-Type": "application/json" }),
      }),
    );
  });
});
