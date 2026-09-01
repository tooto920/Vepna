import type { ReactNode, SVGProps } from "react";
import { cn } from "@/lib/cn";

export type IconName =
  | "arrow"
  | "bell"
  | "book"
  | "brain"
  | "check"
  | "code"
  | "copy"
  | "grid"
  | "message"
  | "people"
  | "pulse"
  | "plus"
  | "refresh"
  | "school"
  | "shield"
  | "spark"
  | "stop"
  | "trend";

const paths: Record<IconName, ReactNode> = {
  arrow: <path d="M5 12h14m-5-5 5 5-5 5" />,
  bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9Z" /><path d="M10 21h4" /></>,
  book: <><path d="M5 4.5h10a2 2 0 0 1 2 2V20H7a2 2 0 0 1-2-2V4.5Z" /><path d="M7 17h10M9 8h4" /></>,
  brain: <><path d="M9.5 5.5A3.5 3.5 0 0 0 6 9v.3A3.5 3.5 0 0 0 7.5 16v.5A3.5 3.5 0 0 0 11 20V4a3 3 0 0 0-1.5 1.5Z" /><path d="M14.5 5.5A3.5 3.5 0 0 1 18 9v.3a3.5 3.5 0 0 1-1.5 6.7v.5A3.5 3.5 0 0 1 13 20V4a3 3 0 0 1 1.5 1.5ZM7 11h4m2 3h4" /></>,
  check: <path d="m5 12 4 4L19 6" />,
  code: <><path d="m8 8-4 4 4 4m8-8 4 4-4 4M14 5l-4 14" /></>,
  copy: <><rect x="8" y="8" width="11" height="11" rx="2" /><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" /></>,
  grid: <><rect x="4" y="4" width="6" height="6" rx="1" /><rect x="14" y="4" width="6" height="6" rx="1" /><rect x="4" y="14" width="6" height="6" rx="1" /><rect x="14" y="14" width="6" height="6" rx="1" /></>,
  message: <path d="M5 5.5h14v10H9l-4 3v-13Z" />,
  people: <><path d="M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm6-1a3 3 0 1 0 0-6M3.5 20v-2.5A3.5 3.5 0 0 1 7 14h4a3.5 3.5 0 0 1 3.5 3.5V20m1.5-6h1a3 3 0 0 1 3 3v2" /></>,
  pulse: <path d="M3 12h4l2-6 4 12 2-6h6" />,
  plus: <path d="M12 5v14M5 12h14" />,
  refresh: <><path d="M20 7v5h-5" /><path d="M4 17v-5h5" /><path d="M6.1 8a7 7 0 0 1 11.4-1.7L20 12M4 12l2.5 5.7A7 7 0 0 0 17.9 16" /></>,
  school: <><path d="m3 9 9-5 9 5-9 5-9-5Z" /><path d="M6 11v6c3 2 9 2 12 0v-6m3-2v7" /></>,
  shield: <><path d="M12 3 5 6v5c0 4.8 2.8 8 7 10 4.2-2 7-5.2 7-10V6l-7-3Z" /><path d="m9 12 2 2 4-5" /></>,
  spark: <><path d="m12 3 1.2 4.3L17 9l-3.8 1.7L12 15l-1.2-4.3L7 9l3.8-1.7L12 3Z" /><path d="m18.5 15 .6 2.1 1.9.9-1.9.9-.6 2.1-.6-2.1L16 18l1.9-.9.6-2.1Z" /></>,
  stop: <rect x="6" y="6" width="12" height="12" rx="2" />,
  trend: <><path d="M4 18V6m0 12h16" /><path d="m7 14 4-4 3 2 5-6" /></>,
};

export function Icon({ name, className, ...props }: { name: IconName } & SVGProps<SVGSVGElement>) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn("size-5 shrink-0", className)}
      {...props}
    >
      {paths[name]}
    </svg>
  );
}
