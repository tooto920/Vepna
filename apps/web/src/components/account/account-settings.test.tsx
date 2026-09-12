import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const { apiClientMock } = vi.hoisted(() => ({
  apiClientMock: {
    getMe: vi.fn(),
    getAccount: vi.fn(),
    getSessions: vi.fn(),
    updateAccount: vi.fn(),
    changePassword: vi.fn(),
    revokeSession: vi.fn(),
    revokeOtherSessions: vi.fn(),
    revokeAllSessions: vi.fn(),
  },
}));

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn(), refresh: vi.fn() }) }));
vi.mock("@/components/shell/workspace-nav", () => ({ WorkspaceNav: () => <nav>Test nav</nav> }));
vi.mock("@/lib/api-client", () => ({
  ApiClientError: class ApiClientError extends Error {},
  apiClient: apiClientMock,
}));

import { AccountSettings } from "@/components/account/account-settings";

describe("AccountSettings", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiClientMock.getMe.mockResolvedValue({
      user_id: "user-1",
      organization_id: "org-1",
      role: "STUDENT",
      platform_operator: false,
    });
    apiClientMock.getAccount.mockResolvedValue({ user_id: "user-1", email: "student@example.test", display_name: "Eliška", role: "STUDENT" });
    apiClientMock.getSessions.mockResolvedValue([{ id: "session-1", created_at: "2026-01-01T00:00:00Z", last_seen_at: "2026-09-01T09:00:00Z", expires_at: "2026-09-01T21:00:00Z", current: true, user_agent: "Firefox" }]);
    apiClientMock.updateAccount.mockResolvedValue({ user_id: "user-1", email: "student@example.test", display_name: "Eliška Novotná", role: "STUDENT" });
    apiClientMock.revokeOtherSessions.mockResolvedValue({ revoked_count: 2 });
  });

  it("shows safe session metadata and updates the display name", async () => {
    render(<AccountSettings />);
    expect(await screen.findByRole("heading", { name: "Můj účet" })).toBeInTheDocument();
    expect(screen.getByText("Firefox")).toBeInTheDocument();
    const name = screen.getByLabelText("Zobrazované jméno");
    await userEvent.clear(name);
    await userEvent.type(name, "Eliška Novotná");
    await userEvent.click(screen.getByRole("button", { name: "Uložit profil" }));
    await waitFor(() => expect(apiClientMock.updateAccount).toHaveBeenCalledWith("Eliška Novotná"));
  });

  it("rejects mismatched passwords before calling the API", async () => {
    render(<AccountSettings />);
    await screen.findByRole("heading", { name: "Můj účet" });
    await userEvent.type(screen.getByLabelText("Současné heslo"), "current-password");
    await userEvent.type(screen.getByLabelText("Nové heslo", { exact: true }), "new-password-123");
    await userEvent.type(screen.getByLabelText("Nové heslo znovu"), "different-password-456");
    await userEvent.click(screen.getByRole("button", { name: "Změnit heslo" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nová hesla se neshodují");
    expect(apiClientMock.changePassword).not.toHaveBeenCalled();
  });
});
