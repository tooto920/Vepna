import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Button } from "@/components/ui/button";

describe("Button", () => {
  it("renders children and defaults to type=button", () => {
    render(<Button>Uložit</Button>);
    const button = screen.getByRole("button", { name: "Uložit" });
    expect(button).toHaveAttribute("type", "button");
  });

  it("fires onClick on activation", async () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Klik</Button>);
    await userEvent.click(screen.getByRole("button"));
    expect(onClick).toHaveBeenCalledOnce();
  });

  it("loading state: sets aria-busy, disables the control, suppresses clicks", async () => {
    const onClick = vi.fn();
    render(
      <Button loading onClick={onClick}>
        Odeslat
      </Button>,
    );
    const button = screen.getByRole("button", { name: /odeslat/i });
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(button).toBeDisabled();
    await userEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
  });
});
