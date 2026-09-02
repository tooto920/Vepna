import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ForgotPasswordForm } from "@/components/auth/forgot-password-form";
import { ResetPasswordForm } from "@/components/auth/reset-password-form";
import { apiClient } from "@/lib/api-client";

afterEach(() => window.history.replaceState({}, "", "/"));

describe("password recovery", () => {
  it("shows the same privacy-preserving request result", async () => {
    const request = vi.spyOn(apiClient, "requestPasswordReset").mockResolvedValue({
      message: "Pokud způsobilý účet existuje, poslali jsme pokyny pro změnu hesla.",
    });
    render(<ForgotPasswordForm />);
    await userEvent.type(screen.getByLabelText("E-mail"), "unknown@example.test");
    await userEvent.click(screen.getByRole("button", { name: "Poslat bezpečný odkaz" }));
    expect(await screen.findByRole("heading", { name: "Zkontrolujte e-mail" })).toBeInTheDocument();
    expect(request).toHaveBeenCalledWith("unknown@example.test");
    expect(screen.getByText(/chránili soukromí účtů/)).toBeInTheDocument();
  });

  it("consumes fragment credentials and removes them from the visible URL", async () => {
    window.history.replaceState({}, "", "/reset-password#org=demo&token=opaque-reset-token-value");
    const complete = vi.spyOn(apiClient, "completePasswordReset").mockResolvedValue({
      revoked_count: 2,
    });
    render(<ResetPasswordForm />);
    await screen.findByRole("heading", { name: "Nastavte nové heslo" });
    expect(window.location.hash).toBe("");
    await userEvent.type(screen.getByLabelText("Nové heslo", { exact: true }), "new-safe-password-123");
    await userEvent.type(screen.getByLabelText("Nové heslo znovu"), "new-safe-password-123");
    await userEvent.click(screen.getByRole("button", { name: "Změnit heslo" }));
    expect(await screen.findByRole("heading", { name: "Heslo je změněné" })).toBeInTheDocument();
    expect(complete).toHaveBeenCalledWith({
      organization_slug: "demo",
      token: "opaque-reset-token-value",
      password: "new-safe-password-123",
    });
  });
});
