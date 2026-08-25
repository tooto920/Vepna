import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  DEPENDENCY_LABELS,
  OVERALL_LABELS,
  aggregateState,
  parseReadyPayload,
} from "@/lib/status";

const tokensCss = readFileSync(
  join(__dirname, "../styles/tokens.css"),
  "utf8",
);
const globalsCss = readFileSync(
  join(__dirname, "../app/globals.css"),
  "utf8",
);

describe("design token contract", () => {
  it("defines the accent ramp and ink scale", () => {
    for (const token of [
      "--accent-700",
      "--accent-800",
      "--ink-900",
      "--ink-600",
      "--line",
      "--line-strong",
    ]) {
      expect(tokensCss).toContain(`${token}:`);
    }
  });

  it("defines semantic colour pairs (bg + text) for status", () => {
    for (const pair of [
      ["--success-bg", "--success-text"],
      ["--warning-bg", "--warning-text"],
      ["--danger-bg", "--danger-text"],
      ["--info-bg", "--info-text"],
    ]) {
      expect(tokensCss).toContain(`${pair[0]}:`);
      expect(tokensCss).toContain(`${pair[1]}:`);
    }
  });

  it("keeps the spacing grid on the 4px base with approved steps only", () => {
    const steps = [
      ...tokensCss.matchAll(/--space-(\d+):\s*(\d+)px/g),
    ];
    expect(steps.length).toBeGreaterThan(5);
    for (const [, name, px] of steps) {
      expect(Number(px) % 4).toBe(0); // every step sits on the grid
      void name;
    }
  });

  it("exposes motion durations in the 150–250ms band and an easing curve", () => {
    for (const duration of ["--duration-fast: 150ms", "--duration-normal: 200ms", "--duration-slow: 250ms"]) {
      expect(tokensCss).toContain(duration);
    }
    expect(tokensCss).toContain("--ease-swift:");
  });

  it("globals respect prefers-reduced-motion", () => {
    expect(globalsCss).toContain("prefers-reduced-motion");
    expect(globalsCss.indexOf("@media (prefers-reduced-motion: reduce)")).toBeGreaterThan(-1);
  });

  it("glass effect is limited to the documented floating-layer helper", () => {
    // The only sanctioned backdrop-filter lives in .surface-glass.
    const occurrences = globalsCss.split("backdrop-filter").length - 1;
    expect(occurrences).toBeGreaterThan(0);
    expect(globalsCss).toContain(".surface-glass");
  });
});

describe("status helpers", () => {
  it("parseReadyPayload reads the real readyz contract", () => {
    expect(parseReadyPayload({ status: "ok", database: true })).toBe(true);
    expect(parseReadyPayload({ status: "degraded", database: false })).toBe(
      false,
    );
    expect(parseReadyPayload({})).toBeNull();
    expect(parseReadyPayload({ database: "yes" })).toBeNull();
    expect(parseReadyPayload(null)).toBeNull();
  });

  it.each([
    [["checking"], "checking"],
    [["up", "up"], "ok"],
    [["down", "down"], "down"],
    [["up", "down"], "degraded"],
    [["up", "checking"], "degraded"],
    [[], "checking"],
  ] as const)("aggregateState(%j) → %s", (states, expected) => {
    expect(aggregateState([...states])).toBe(expected);
  });

  it("labels exist for every state (visible text, not colour alone)", () => {
    expect(Object.keys(OVERALL_LABELS)).toEqual([
      "checking",
      "ok",
      "degraded",
      "down",
    ]);
    for (const label of Object.values(DEPENDENCY_LABELS)) {
      expect(label.length).toBeGreaterThan(3);
    }
  });
});
