import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

const { login, push, refresh } = vi.hoisted(() => ({
  login: vi.fn(),
  push: vi.fn(),
  refresh: vi.fn(),
}));

vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }) }));
vi.mock("@/lib/api-client", () => ({
  ApiClientError: class ApiClientError extends Error {},
  apiClient: { login },
}));

import { LoginForm } from "@/components/auth/login-form";

describe("LoginForm", () => {
  it("requests a membership-free session only when the school selector is blank", async () => {
    login.mockResolvedValue({
      user_id: "operator-1",
      organization_id: null,
      role: null,
      platform_operator: true,
    });
    render(<LoginForm />);
    await userEvent.type(screen.getByLabelText("E-mail"), "operator@example.test");
    await userEvent.type(screen.getByLabelText("Heslo"), "local-test-password");
    await userEvent.clear(screen.getByLabelText("Identifikátor školy"));
    await userEvent.click(screen.getByRole("button", { name: "Přihlásit se" }));

    await waitFor(() =>
      expect(login).toHaveBeenCalledWith({
        email: "operator@example.test",
        password: "local-test-password",
        organization_slug: null,
      }),
    );
    expect(push).toHaveBeenCalledWith("/platform");
    expect(refresh).toHaveBeenCalled();
  });
});
