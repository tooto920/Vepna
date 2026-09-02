import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const { apiClientMock } = vi.hoisted(() => ({
  apiClientMock: {
    getPlatformAccess: vi.fn(),
    getPlatformUsers: vi.fn(),
    getPlatformOrganizations: vi.fn(),
    getPlatformSecurity: vi.fn(),
    getPlatformAudit: vi.fn(),
    elevatePlatformSession: vi.fn(),
    applyPlatformActions: vi.fn(),
  },
}));

vi.mock("@/lib/api-client", () => ({
  ApiClientError: class ApiClientError extends Error {
    constructor(message: string, readonly status: number) {
      super(message);
    }
  },
  apiClient: apiClientMock,
}));

import { PlatformControl } from "@/components/platform/platform-control";

const user = {
  id: "user-1",
  email: "teacher@demo.vepna.local",
  display_name: "Mgr. Petra Svobodová",
  state: "ACTIVE",
  state_reason: null,
  suspended_until: null,
  created_at: "2026-01-01T00:00:00Z",
  active_session_count: 2,
  memberships: [
    {
      organization_id: "org-1",
      organization_name: "Vepna Demo Gymnázium",
      role: "TEACHER",
      active: true,
    },
  ],
};

describe("PlatformControl", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiClientMock.getPlatformAccess.mockResolvedValue({
      user_id: "operator-1",
      elevated: false,
      elevated_until: null,
      mfa_status: "NOT_YET_COMPLETE",
    });
    apiClientMock.getPlatformUsers.mockResolvedValue({
      items: [user],
      total: 1,
      limit: 50,
      offset: 0,
    });
    apiClientMock.getPlatformOrganizations.mockResolvedValue({
      items: [
        {
          id: "org-1",
          name: "Vepna Demo Gymnázium",
          slug: "vepna-demo",
          status: "ACTIVE",
          created_at: "2026-01-01T00:00:00Z",
          member_count: 5,
          active_member_count: 5,
          class_count: 1,
        },
      ],
      total: 1,
      limit: 30,
      offset: 0,
    });
    apiClientMock.getPlatformSecurity.mockResolvedValue({
      restricted_accounts: {},
      failed_logins_24h: 0,
      recent_platform_failures: 0,
    });
    apiClientMock.getPlatformAudit.mockResolvedValue([]);
    apiClientMock.applyPlatformActions.mockResolvedValue({
      applied_count: 1,
      revoked_session_count: 2,
    });
    apiClientMock.elevatePlatformSession.mockResolvedValue({
      user_id: "operator-1",
      elevated: true,
      elevated_until: "2026-09-01T12:10:00Z",
      mfa_status: "NOT_YET_COMPLETE",
    });
  });

  it("does not render platform data when independent authorization fails", async () => {
    const failure = Object.assign(new Error("denied"), { status: 403 });
    apiClientMock.getPlatformAccess.mockRejectedValue(failure);
    render(<PlatformControl />);
    expect(
      within(await screen.findByRole("alert")).getByText("Platform Control není dostupný"),
    ).toBeInTheDocument();
    expect(screen.queryByText("Mgr. Petra Svobodová")).not.toBeInTheDocument();
  });

  it("stages a reversible action without executing it before Apply", async () => {
    render(<PlatformControl />);
    await screen.findByRole("heading", { name: "Řízení platformy Vepna" });
    await userEvent.click(screen.getByRole("tab", { name: "Uživatelé" }));
    await userEvent.click(await screen.findByRole("button", { name: "Řídit účet" }));
    await userEvent.click(screen.getByRole("button", { name: "Odvolat sessions" }));
    expect(screen.getByRole("heading", { name: "1 čekajících změn" })).toBeInTheDocument();
    expect(apiClientMock.applyPlatformActions).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Použít změny" }));
    await waitFor(() =>
      expect(apiClientMock.applyPlatformActions).toHaveBeenCalledWith([
        { action: "REVOKE_SESSIONS", target_user_id: "user-1" },
      ]),
    );
  });

  it("requires password re-authentication before applying a high-risk action", async () => {
    render(<PlatformControl />);
    await screen.findByRole("heading", { name: "Řízení platformy Vepna" });
    await userEvent.click(screen.getByRole("tab", { name: "Uživatelé" }));
    await userEvent.click(await screen.findByRole("button", { name: "Řídit účet" }));
    await userEvent.type(screen.getByLabelText("Důvod administrativní akce"), "Security incident");
    await userEvent.click(screen.getByRole("button", { name: "Blokovat" }));
    expect(apiClientMock.applyPlatformActions).not.toHaveBeenCalled();
    await userEvent.type(
      screen.getByLabelText("Současné heslo pro zvýšené oprávnění"),
      "operator-current-password",
    );
    await userEvent.click(screen.getByRole("button", { name: "Použít změny" }));
    await waitFor(() =>
      expect(apiClientMock.elevatePlatformSession).toHaveBeenCalledWith({
        current_password: "operator-current-password",
      }),
    );
    expect(apiClientMock.applyPlatformActions).toHaveBeenCalledWith([
      {
        action: "BLOCK_USER",
        target_user_id: "user-1",
        reason: "Security incident",
      },
    ]);
  });
});
