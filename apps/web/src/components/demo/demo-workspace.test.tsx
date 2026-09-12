import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DemoWorkspace } from "@/components/demo/demo-workspace";

describe("DemoWorkspace", () => {
  it("switches between realistic school roles", async () => {
    const user = userEvent.setup();
    render(<DemoWorkspace />);

    expect(screen.getByRole("heading", { name: "Dobré odpoledne, Eliško." })).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Učitel" }));
    expect(screen.getByRole("heading", { name: "Třída 8.B drží tempo." })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Student" })).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Vedení školy" }));
    expect(screen.getByRole("heading", { name: "Výuka je stabilní napříč školou." })).toBeInTheDocument();
  });

  it("lets a student ask the provider-backed tutor for another hint", async () => {
    const user = userEvent.setup();
    render(<DemoWorkspace />);

    await user.type(screen.getByLabelText("Zpráva pro AI tutora"), "Potřebuji další nápovědu");
    await user.click(screen.getByRole("button", { name: "Odeslat zprávu" }));

    expect(await screen.findByText(/Jsi blízko, Eliško/)).toBeInTheDocument();
  });

  it("supports arrow-key navigation between role tabs", async () => {
    const user = userEvent.setup();
    render(<DemoWorkspace />);

    const studentTab = screen.getByRole("tab", { name: "Student" });
    studentTab.focus();
    await user.keyboard("{ArrowRight}");

    expect(screen.getByRole("tab", { name: "Učitel" })).toHaveFocus();
    expect(screen.getByRole("tab", { name: "Učitel" })).toHaveAttribute("aria-selected", "true");
  });
});
