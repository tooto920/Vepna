import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BrandLogo } from "@/components/brand/brand-logo";

describe("BrandLogo", () => {
  it("uses the dark wordmark on light surfaces", () => {
    render(<BrandLogo />);
    expect(screen.getByRole("img", { name: "Vepna" })).toHaveAttribute(
      "src",
      expect.stringContaining("vepna-logo-dark.png"),
    );
  });

  it("uses the light wordmark on dark surfaces", () => {
    render(<BrandLogo surface="dark" />);
    expect(screen.getByRole("img", { name: "Vepna" })).toHaveAttribute(
      "src",
      expect.stringContaining("vepna-logo-light.png"),
    );
  });

  it("renders the standalone brand mark for compact application chrome", () => {
    render(<BrandLogo variant="mark" />);
    expect(screen.getByRole("img", { name: "Vepna" })).toHaveAttribute(
      "src",
      expect.stringContaining("vepna-mark.png"),
    );
  });
});
