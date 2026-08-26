import type { DemoUser, Role } from "@/lib/data/types";

/**
 * Deterministic demo identities for development / test hosting.
 * NOT authentication: real authorization stays a backend responsibility.
 * platform_admin is intentionally reserved without an account ("Připravujeme").
 */
export const DEMO_USERS: Record<Exclude<Role, "platform_admin">, DemoUser> = {
  student: {
    id: "demo-student",
    name: "Lukáš Novák",
    initials: "LN",
    role: "student",
    roleLabel: "Student",
    schoolName: "ZŠ Komenského, Praha 2",
    contextLine: "8.B",
  },
  teacher: {
    id: "demo-teacher",
    name: "Mgr. Petra Svobodová",
    initials: "PS",
    role: "teacher",
    roleLabel: "Učitelka",
    schoolName: "ZŠ Komenského, Praha 2",
    contextLine: "Informatika · 8.A, 8.B, 9.A",
  },
  school_admin: {
    id: "demo-admin",
    name: "Ing. Martin Dvořák",
    initials: "MD",
    role: "school_admin",
    roleLabel: "Ředitel školy",
    schoolName: "ZŠ Komenského, Praha 2",
    contextLine: "Přehled celé školy",
  },
};

export const DEMO_ROLE_ORDER = ["student", "teacher", "school_admin"] as const;

export function isDemoRole(value: unknown): value is Exclude<Role, "platform_admin"> {
  return (
    value === "student" || value === "teacher" || value === "school_admin"
  );
}
