import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const { apiClientMock, webauthnMock } = vi.hoisted(() => ({
  apiClientMock: {
    getPlatformAccess: vi.fn(),
    getPlatformUsers: vi.fn(),
    getPlatformOrganizations: vi.fn(),
    getPlatformSecurity: vi.fn(),
    getPlatformAudit: vi.fn(),
    getPlatformOverview: vi.fn(),
    getPlatformInfrastructure: vi.fn(),
    getPlatformEmail: vi.fn(),
    getPlatformSessions: vi.fn(),
    getPlatformCredentials: vi.fn(),
    getPlatformAuthenticationOptions: vi.fn(),
    verifyPlatformAuthentication: vi.fn(),
    getPlatformRegistrationOptions: vi.fn(),
    verifyPlatformRegistration: vi.fn(),
    renamePlatformCredential: vi.fn(),
    revokePlatformCredential: vi.fn(),
    revokeOtherPlatformCredentials: vi.fn(),
    elevatePlatformSession: vi.fn(),
    applyPlatformActions: vi.fn(),
  },
  webauthnMock: {
    browserSupportsWebAuthn: vi.fn(),
    startAuthentication: vi.fn(),
    startRegistration: vi.fn(),
  },
}));

vi.mock("@simplewebauthn/browser", () => webauthnMock);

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
    webauthnMock.browserSupportsWebAuthn.mockReturnValue(true);
    webauthnMock.startAuthentication.mockResolvedValue({ id: "credential" });
    webauthnMock.startRegistration.mockResolvedValue({ id: "credential" });
    apiClientMock.getPlatformAccess.mockResolvedValue({
      user_id: "operator-1",
      elevated: true,
      elevated_until: "2099-09-01T12:10:00Z",
      mfa_status: "ENABLED",
      primary_verified: true,
      primary_verified_until: "2099-09-01T12:10:00Z",
      credential_count: 1,
      bootstrap_eligible: false,
      device_authorized: true,
      development_access: false,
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
    apiClientMock.getPlatformOverview.mockResolvedValue({
      total_organizations: 1,
      active_organizations: 1,
      total_users: 1,
      active_memberships: 1,
      active_sessions: 1,
      restricted_accounts: 0,
      failed_logins_24h: 0,
      recent_actions: [],
    });
    apiClientMock.getPlatformInfrastructure.mockResolvedValue({
      environment: "test",
      api: { state: "AVAILABLE", detail: "ok" },
      web: { state: "NOT_VERIFIED", detail: "not probed" },
      database: { state: "AVAILABLE", detail: "ok" },
      redis: { state: "AVAILABLE", detail: "ok" },
      ai: { state: "disabled" },
      email: { state: "CONFIGURED", detail: "memory" },
    });
    apiClientMock.getPlatformEmail.mockResolvedValue({
      configured: true,
      provider: "memory",
      environment_label: "TEST",
      accepted_attempts_24h: 0,
      failed_attempts_24h: 0,
      delivery_semantics: "accepted",
    });
    apiClientMock.getPlatformSessions.mockResolvedValue({ items: [], total: 0, limit: 30, offset: 0 });
    apiClientMock.getPlatformCredentials.mockResolvedValue([]);
    apiClientMock.applyPlatformActions.mockResolvedValue({
      applied_count: 1,
      revoked_session_count: 2,
    });
    apiClientMock.elevatePlatformSession.mockResolvedValue({
      user_id: "operator-1",
      elevated: false,
      elevated_until: "2099-09-01T12:10:00Z",
      mfa_status: "ENABLED",
      primary_verified: true,
      primary_verified_until: "2099-09-01T12:10:00Z",
      credential_count: 1,
      bootstrap_eligible: false,
      device_authorized: false,
      development_access: false,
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
    await screen.findByRole("heading", { name: "Provozní centrum Vepny" });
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

  it("clears operational data and locks when the elevation expires", async () => {
    apiClientMock.getPlatformAccess.mockResolvedValue({
      user_id: "operator-1",
      elevated: true,
      elevated_until: new Date(Date.now() + 500).toISOString(),
      mfa_status: "ENABLED",
      primary_verified: true,
      primary_verified_until: new Date(Date.now() + 60_000).toISOString(),
      credential_count: 1,
      bootstrap_eligible: false,
      device_authorized: true,
      development_access: false,
    });
    render(<PlatformControl />);
    await screen.findByRole("heading", { name: "Provozní centrum Vepny" });
    await userEvent.click(screen.getByRole("tab", { name: "Uživatelé" }));
    expect(await screen.findByText("Mgr. Petra Svobodová")).toBeInTheDocument();

    expect(
      await screen.findByRole("heading", { name: "Platformový vault je uzamčený" }, { timeout: 2_000 }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Mgr. Petra Svobodová")).not.toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Platnost přístupu");
  });

  it("does not request operational data while the platform vault is locked", async () => {
    apiClientMock.getPlatformAccess.mockResolvedValue({
      user_id: "operator-1",
      elevated: false,
      elevated_until: null,
      mfa_status: "ENABLED",
      primary_verified: false,
      primary_verified_until: null,
      credential_count: 1,
      bootstrap_eligible: false,
      device_authorized: false,
      development_access: false,
    });
    render(<PlatformControl />);
    expect(await screen.findByRole("heading", { name: "Platformový vault je uzamčený" })).toBeInTheDocument();
    expect(apiClientMock.getPlatformUsers).not.toHaveBeenCalled();
    expect(screen.queryByText("Mgr. Petra Svobodová")).not.toBeInTheDocument();
  });

  it("does not fall back when WebAuthn possession proof fails", async () => {
    apiClientMock.getPlatformAccess.mockResolvedValue({
      user_id: "operator-1",
      elevated: false,
      elevated_until: null,
      mfa_status: "ENABLED",
      primary_verified: true,
      primary_verified_until: "2026-09-01T12:10:00Z",
      credential_count: 1,
      bootstrap_eligible: false,
      device_authorized: false,
      development_access: false,
    });
    apiClientMock.getPlatformAuthenticationOptions.mockResolvedValue({ options: {} });
    webauthnMock.startAuthentication.mockRejectedValue(new Error("Authentikátor důkaz odmítl."));
    render(<PlatformControl />);

    await userEvent.click(
      await screen.findByRole("button", { name: "Odemknout pomocí passkey" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("Authentikátor důkaz odmítl.");
    expect(apiClientMock.verifyPlatformAuthentication).not.toHaveBeenCalled();
    expect(apiClientMock.getPlatformUsers).not.toHaveBeenCalled();
  });

  it("registers an explicitly bootstrapped first passkey", async () => {
    apiClientMock.getPlatformAccess.mockResolvedValue({
      user_id: "operator-1",
      elevated: false,
      elevated_until: null,
      mfa_status: "ENABLED",
      primary_verified: true,
      primary_verified_until: "2026-09-01T12:10:00Z",
      credential_count: 0,
      bootstrap_eligible: true,
      device_authorized: false,
      development_access: false,
    });
    apiClientMock.getPlatformRegistrationOptions.mockResolvedValue({ options: {} });
    apiClientMock.verifyPlatformRegistration.mockResolvedValue({ id: "passkey-1" });
    render(<PlatformControl />);

    await userEvent.type(await screen.findByLabelText("Název zařízení"), "Pracovní notebook");
    await userEvent.click(screen.getByRole("button", { name: "Zaregistrovat první passkey" }));
    await waitFor(() =>
      expect(apiClientMock.verifyPlatformRegistration).toHaveBeenCalledWith(
        "Pracovní notebook",
        { id: "credential" },
      ),
    );
    expect(apiClientMock.getPlatformUsers).not.toHaveBeenCalled();
  });
});
