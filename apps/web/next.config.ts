import type { NextConfig } from "next";
import { fileURLToPath } from "node:url";

const appRoot = fileURLToPath(new URL(".", import.meta.url));

const nextConfig: NextConfig = {
  // Self-contained server bundle for the production container image.
  output: "standalone",
  // The repository is a monorepo with an intentionally separate web lockfile.
  // Pinning Turbopack's root keeps builds deterministic and avoids walking
  // outside the app when another lockfile exists above it.
  turbopack: {
    root: appRoot,
  },
};

export default nextConfig;
