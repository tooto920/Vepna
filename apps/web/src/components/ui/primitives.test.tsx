import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { cn } from "@/lib/cn";

describe("Badge", () => {
  it("always renders a visible text label (status never colour-alone)", () => {
    render(<Badge tone="danger">Nedostupné</Badge>);
    expect(screen.getByText("Nedostupné")).toBeInTheDocument();
  });

  it("adds the redundant dot cue for non-neutral tones by default", () => {
    const { container } = render(<Badge tone="success">Funkční</Badge>);
    const dots = container.querySelectorAll("span[aria-hidden='true']");
    expect(dots.length).toBe(1);
  });

  it("neutral tone has no dot unless requested", () => {
    const { container } = render(<Badge tone="neutral">Koncept</Badge>);
    expect(container.querySelector("span[aria-hidden='true']")).toBeNull();
  });

  it("applies semantic tint classes", () => {
    render(
      <Badge tone="warning" data-testid="badge">
        Pozor
      </Badge>,
    );
    expect(screen.getByTestId("badge")).toHaveClass("bg-warning-bg");
  });
});

describe("Card", () => {
  it("renders children with default padding and border", () => {
    render(
      <Card data-testid="card">
        <p>Obsah karty</p>
      </Card>,
    );
    const card = screen.getByTestId("card");
    expect(card).toHaveClass("rounded-md");
    expect(card).toHaveClass("border-line");
    expect(screen.getByText("Obsah karty")).toBeInTheDocument();
  });

  it("padding none removes inner spacing", () => {
    render(
      <Card padding="none" data-testid="bare">
        x
      </Card>,
    );
    expect(screen.getByTestId("bare")).not.toHaveClass("p-6");
  });

  it("CardHeader renders title and description", () => {
    render(
      <CardHeader
        title="Třída 7.B"
        description="24 studentů · 3 úkoly otevřené"
      />,
    );
    expect(
      screen.getByRole("heading", { name: "Třída 7.B" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/24 studentů/)).toBeInTheDocument();
  });
});

describe("cn", () => {
  it("joins truthy parts and skips falsy ones", () => {
    expect(cn("a", false, undefined, "b", null)).toBe("a b");
  });
});
