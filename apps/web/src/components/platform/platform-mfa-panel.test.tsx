import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { PlatformMfaPanel } from "@/components/platform/platform-mfa-panel";
import { apiClient } from "@/lib/api-client";

describe("PlatformMfaPanel", () => {
  it("enables MFA only after proving a TOTP and shows recovery codes once", async () => {
    vi.spyOn(apiClient, "getPlatformMfa").mockResolvedValue({
      status: "DISABLED",
      pending_expires_at: null,
      enabled_at: null,
    });
    vi.spyOn(apiClient, "startPlatformMfaEnrollment").mockResolvedValue({
      status: "PENDING",
      pending_expires_at: "2026-09-01T12:15:00Z",
      enabled_at: null,
      secret: "JBSWY3DPEHPK3PXP",
      provisioning_uri: "otpauth://totp/Vepna%20Platform:test",
    });
    const verify = vi.spyOn(apiClient, "verifyPlatformMfaEnrollment").mockResolvedValue({
      status: "ENABLED",
      pending_expires_at: null,
      enabled_at: "2026-09-01T12:01:00Z",
      recovery_codes: ["AAAA-BBBB-CCCC", "DDDD-EEEE-FFFF"],
    });
    const onAccess = vi.fn();
    render(
      <PlatformMfaPanel
        access={{
          user_id: "operator",
          elevated: true,
          elevated_until: "2026-09-01T12:10:00Z",
          mfa_status: "DISABLED",
          primary_verified: true,
          primary_verified_until: "2026-09-01T12:10:00Z",
          credential_count: 0,
          bootstrap_eligible: true,
          device_authorized: false,
          development_access: false,
        }}
        onAccess={onAccess}
      />,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Zahájit bezpečné nastavení" }));
    expect(await screen.findByTestId("mfa-secret")).toHaveTextContent("JBSWY3DPEHPK3PXP");
    await userEvent.type(screen.getByLabelText("První šestimístný kód"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Ověřit a zapnout MFA" }));
    expect(verify).toHaveBeenCalledWith("123456");
    expect(await screen.findByText("AAAA-BBBB-CCCC")).toBeInTheDocument();
    expect(screen.getByText(/zobrazují právě jednou/)).toBeInTheDocument();
    expect(onAccess).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "Potvrzuji bezpečné uložení" }));
    expect(onAccess).toHaveBeenCalledWith(
      expect.objectContaining({
        elevated: false,
        elevated_until: null,
        mfa_status: "ENABLED",
      }),
    );
  });

  it("accepts a one-time recovery code for elevated access", async () => {
    vi.spyOn(apiClient, "getPlatformMfa").mockResolvedValue({
      status: "ENABLED",
      pending_expires_at: null,
      enabled_at: "2026-09-01T12:01:00Z",
    });
    const elevate = vi.spyOn(apiClient, "elevatePlatformSession").mockResolvedValue({
      user_id: "operator",
      elevated: true,
      elevated_until: "2026-09-01T12:10:00Z",
      mfa_status: "ENABLED",
      primary_verified: true,
      primary_verified_until: "2026-09-01T12:10:00Z",
      credential_count: 1,
      bootstrap_eligible: false,
      device_authorized: false,
      development_access: false,
    });
    render(
      <PlatformMfaPanel
        access={{
          user_id: "operator",
          elevated: false,
          elevated_until: null,
          mfa_status: "ENABLED",
          primary_verified: false,
          primary_verified_until: null,
          credential_count: 1,
          bootstrap_eligible: false,
          device_authorized: false,
          development_access: false,
        }}
        onAccess={vi.fn()}
      />,
    );
    await userEvent.type(screen.getByLabelText("Současné heslo"), "Correct-password-123!");
    await userEvent.type(screen.getByLabelText("TOTP nebo recovery kód"), "AAAA-BBBB-CCCC");
    await userEvent.click(screen.getByRole("button", { name: "Ověřit" }));
    expect(elevate).toHaveBeenCalledWith({
      current_password: "Correct-password-123!",
      recovery_code: "AAAA-BBBB-CCCC",
    });
  });
});
