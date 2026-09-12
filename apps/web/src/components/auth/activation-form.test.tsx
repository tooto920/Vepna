import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { apiClient } from "@/lib/api-client";
import { ActivationForm } from "@/components/auth/activation-form";

describe("ActivationForm", () => {
  it("activates with the opaque token and never asks for an admin-provided password", async () => {
    const activate = vi.spyOn(apiClient, "activateMember").mockResolvedValue();
    render(<ActivationForm organizationSlug="demo" token="opaque-token" />);
    await userEvent.type(screen.getByLabelText("Nové heslo", { exact: true }), "safe-password-123");
    await userEvent.type(screen.getByLabelText("Nové heslo znovu"), "safe-password-123");
    await userEvent.click(screen.getByRole("button", { name: "Aktivovat účet" }));
    expect(await screen.findByRole("heading", { name: "Účet je aktivní" })).toBeInTheDocument();
    expect(activate).toHaveBeenCalledWith({ organization_slug: "demo", token: "opaque-token", password: "safe-password-123" });
  });
});
