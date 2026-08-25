import { afterEach } from "vitest";
import { expect } from "vitest";
import { cleanup } from "@testing-library/react";
import * as jestDomMatchers from "@testing-library/jest-dom/matchers";

// Explicit extension (no vitest globals): tests import describe/it/expect
// from "vitest" directly, keeping types precise without tsconfig globals.
expect.extend(jestDomMatchers);

// Without vitest globals, RTL cannot auto-register cleanup — do it here.
afterEach(() => {
  cleanup();
});
