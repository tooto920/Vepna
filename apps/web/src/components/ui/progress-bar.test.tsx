import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { ProgressBar } from "@/components/ui/progress-bar";

describe("ProgressBar", () => {
  it("clamps finite values and exposes the same value to assistive tech", () => {
    render(<ProgressBar percent={140} label="Kurz" />);
    expect(screen.getByRole("progressbar", { name: "Kurz" })).toHaveAttribute(
      "aria-valuenow",
      "100",
    );
    expect(screen.getByText("100 %")).toBeInTheDocument();
  });

  it("renders an explicit not-started state for invalid or negative values", () => {
    render(<ProgressBar percent={Number.NaN} label="Kurz" />);
    expect(screen.getByRole("progressbar", { name: "Kurz" })).toHaveAttribute(
      "aria-valuenow",
      "0",
    );
    expect(screen.getByText("—")).toBeInTheDocument();
  });
});
