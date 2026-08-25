import type { TestingLibraryMatchers } from "@testing-library/jest-dom/matchers";

/**
 * Type-side wiring for @testing-library/jest-dom under Vitest.
 *
 * The package's own `declare module "vitest"` augmentation does not reach the
 * interface actually used by expect() — Vitest declares `Assertion` in
 * "@vitest/expect" and merely re-exports it from "vitest" (see
 * vitest/dist/index.d.ts, which augments "@vitest/expect" the same way).
 * Runtime extension happens in vitest.setup.ts via the /vitest entry.
 */
declare module "@vitest/expect" {
  interface Assertion<T = any>
    extends TestingLibraryMatchers<any, T> {}

  interface AsymmetricMatchersContaining
    extends TestingLibraryMatchers<any, any> {}
}
