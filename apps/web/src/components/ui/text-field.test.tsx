import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TextField } from "@/components/ui/text-field";

describe("TextField", () => {
  it("associates the visible label with the input", () => {
    render(<TextField label="E-mail" />);
    expect(
      screen.getByLabelText("E-mail", { selector: "input" }),
    ).toBeInTheDocument();
  });

  it("wires hint via aria-describedby", () => {
    render(<TextField label="E-mail" hint="Použijte školní e-mail." />);
    const input = screen.getByLabelText("E-mail");
    expect(input).toHaveAccessibleDescription("Použijte školní e-mail.");
  });

  it("error state: message rendered, aria-invalid set, described-by points to it", async () => {
    render(<TextField label="E-mail" error="Zadejte platný e-mail." />);
    const input = screen.getByLabelText("E-mail");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Zadejte platný e-mail.")).toBeInTheDocument();
    const describedBy = input.getAttribute("aria-describedby") ?? "";
    expect(describedBy).not.toBe("");
    expect(document.getElementById(describedBy)).toHaveTextContent(
      "Zadejte platný e-mail.",
    );
    // Regression: the danger border must survive hover (no gray hover swap).
    expect(input).toHaveClass("border-danger");
    expect(input.className).not.toContain("hover:border-ink-400");
  });

  it("healthy state keeps the hover affordance on its border", () => {
    render(<TextField label="E-mail" />);
    const input = screen.getByLabelText("E-mail");
    expect(input).toHaveClass("hover:border-ink-400");
    expect(input).not.toHaveClass("border-danger");
  });

  it("accepts typing and forwards standard attributes", async () => {
    render(
      <TextField
        label="Jméno"
        placeholder="Jan Novák"
        autoComplete="name"
      />,
    );
    const input = screen.getByPlaceholderText("Jan Novák");
    await userEvent.type(input, "Lucie");
    expect(input).toHaveValue("Lucie");
    expect(input).toHaveAttribute("autocomplete", "name");
  });
});

