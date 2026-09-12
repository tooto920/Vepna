import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const { apiClientMock } = vi.hoisted(() => ({
  apiClientMock: {
    getMe: vi.fn(),
    getOrganization: vi.fn(),
    getClasses: vi.fn(),
    getAdminMembers: vi.fn(),
    provisionMember: vi.fn(),
    deactivateMember: vi.fn(),
    reactivateMember: vi.fn(),
    bulkMembers: vi.fn(),
    changeMemberRole: vi.fn(),
    revokeMemberSessions: vi.fn(),
    reissueMemberActivation: vi.fn(),
    bulkClassMembers: vi.fn(),
    removeClassStudent: vi.fn(),
    removeClassTeacher: vi.fn(),
  },
}));

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/components/shell/workspace-nav", () => ({ WorkspaceNav: () => <nav>Test nav</nav> }));
vi.mock("@/lib/api-client", () => ({
  ApiClientError: class ApiClientError extends Error {},
  apiClient: apiClientMock,
}));

import { MemberManagement } from "@/components/admin/member-management";

const member = {
  user_id: "user-1",
  email: "eliska@example.test",
  display_name: "Eliška Novotná",
  role: "STUDENT",
  status: "ACTIVE",
  created_at: "2026-01-01T00:00:00Z",
  activated_at: "2026-01-01T00:00:00Z",
  deactivated_at: null,
  active_session_count: 1,
  classes: [{ id: "class-1", name: "1.A", assignment_type: "STUDENT" }],
};

describe("MemberManagement", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiClientMock.getMe.mockResolvedValue({ role: "SCHOOL_ADMIN" });
    apiClientMock.getOrganization.mockResolvedValue({ id: "org-1", name: "Demo škola", slug: "demo", status: "ACTIVE" });
    apiClientMock.getClasses.mockResolvedValue([{ id: "class-1", name: "1.A", academic_year: "2026/2027", student_count: 1 }]);
    apiClientMock.getAdminMembers.mockResolvedValue({ items: [member], total: 1, limit: 30, offset: 0 });
    apiClientMock.deactivateMember.mockResolvedValue({ ...member, status: "DEACTIVATED", classes: [] });
  });

  it("shows real member state and applies server-side search filters", async () => {
    render(<MemberManagement />);
    expect(await screen.findByRole("heading", { name: "Členové školy" })).toBeInTheDocument();
    expect(screen.getByText("Eliška Novotná")).toBeInTheDocument();
    expect(screen.getAllByText("Aktivní").length).toBeGreaterThan(0);
    await userEvent.type(screen.getByLabelText("Jméno nebo e-mail"), "Eli");
    await waitFor(() => expect(apiClientMock.getAdminMembers).toHaveBeenLastCalledWith(expect.objectContaining({ q: "Eli", limit: 30 })));
  });

  it("shows a one-time activation link without a plaintext password", async () => {
    apiClientMock.provisionMember.mockResolvedValue({
      member: { ...member, user_id: "user-2", status: "PROVISIONED", classes: [] },
      activation_token: "opaque-activation-token-value-that-is-long-enough",
      activation_expires_at: "2026-09-02T00:00:00Z",
    });
    render(<MemberManagement />);
    await screen.findByText("Eliška Novotná");
    await userEvent.type(screen.getByLabelText("Jméno a příjmení"), "Anna Nová");
    await userEvent.type(screen.getByLabelText("E-mail"), "anna@example.test");
    await userEvent.click(screen.getByRole("button", { name: "Bezpečně založit účet" }));
    expect(await screen.findByTestId("activation-url")).toHaveTextContent("/activate#org=demo&token=");
    expect(screen.queryByText(/heslo:/i)).not.toBeInTheDocument();
  });

  it("requires confirmation before deactivation", async () => {
    render(<MemberManagement />);
    await screen.findByText("Eliška Novotná");
    const rowAction = screen
      .getAllByRole("button", { name: /^Deaktivovat$/ })
      .find((button) => !button.hasAttribute("disabled"));
    expect(rowAction).toBeDefined();
    await userEvent.click(rowAction!);
    const dialog = screen.getByRole("dialog", { name: "Deaktivovat člena?" });
    expect(dialog).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Deaktivovat" }));
    await waitFor(() => expect(apiClientMock.deactivateMember).toHaveBeenCalledWith("user-1"));
  });
});
