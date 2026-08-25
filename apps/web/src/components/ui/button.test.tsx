import { describe, expect, it } from "vitest";
import { buttonStyles, type ButtonSize } from "@/components/ui/button";

describe("buttonStyles", () => {
  it("primary md is the default style", () => {
    const styles = buttonStyles();
    expect(styles).toContain("bg-accent-700");
    expect(styles).toContain("text-white");
    expect(styles).toContain("h-11"); // 44px default touch target
  });

  it("applies requested variant and size", () => {
    expect(buttonStyles({ variant: "secondary" })).toContain(
      "border-line-strong",
    );
    expect(buttonStyles({ variant: "ghost", size: "sm" })).toContain("h-11");
    expect(buttonStyles({ variant: "danger", size: "lg" })).toContain("h-12");
  });

  it.each<ButtonSize>(["sm", "md", "lg", "icon"])(
    "size %s meets the 44px minimum hit-region contract",
    (size) => {
      const styles = buttonStyles({ size });
      const height = Number(styles.match(/h-(\d+)/)?.[1]);
      expect(height * 4).toBeGreaterThanOrEqual(44);
    },
  );

  it("icon size is a square 44px hit area", () => {
    const styles = buttonStyles({ size: "icon" });
    expect(styles).toContain("h-11");
    expect(styles).toContain("w-11");
  });

  it("keeps disabled affordance and fast transition tokens", () => {
    const styles = buttonStyles();
    expect(styles).toContain("disabled:opacity-50");
    expect(styles).toContain("duration-(--duration-fast)");
    expect(styles).toContain("rounded-sm");
  });
});
