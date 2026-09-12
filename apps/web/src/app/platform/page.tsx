import type { Metadata } from "next";
import { PlatformControl } from "@/components/platform/platform-control";

export const metadata: Metadata = {
  title: "Platform Control",
  robots: { index: false, follow: false },
};

export default function PlatformPage() {
  return <PlatformControl />;
}
