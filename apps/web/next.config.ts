import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Self-contained server bundle for the production container image.
  output: "standalone",
};

export default nextConfig;
