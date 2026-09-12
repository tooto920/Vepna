import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/components/shell/notification-center", () => ({
  NotificationCenter: () => <button>Oznámení</button>,
}));

import { WorkspaceNav } from "@/components/shell/workspace-nav";

describe("WorkspaceNav", () => {
  it("shows Operations HQ only from the server-derived operator flag", () => {
    const { rerender } = render(<WorkspaceNav active="learn" role="SCHOOL_ADMIN" />);
    expect(screen.queryByRole("link", { name: "Operations HQ" })).not.toBeInTheDocument();

    rerender(<WorkspaceNav active="learn" role="SCHOOL_ADMIN" platformOperator />);
    expect(screen.getByRole("link", { name: "Operations HQ" })).toBeInTheDocument();
  });

  it("keeps a membership-free operator out of tenant navigation", () => {
    render(<WorkspaceNav active="platform" role={null} platformOperator />);
    expect(screen.getByRole("link", { name: "Operations HQ" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Můj účet" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Výukový prostor" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "AI Tutor" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Oznámení" })).not.toBeInTheDocument();
  });
});
