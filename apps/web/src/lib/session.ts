import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { DEMO_USERS, isDemoRole } from "@/lib/data/demo/people";
import type { DemoUser, Role } from "@/lib/data/types";

/**
 * DEMO SESSION — UX only.
 *
 * A signed-out user cannot see app pages, so the product feels real. This is
 * NOT authentication: no passwords exist here and the cookie grants nothing on
 * the backend. Real auth will replace this module without touching pages.
 */

// The __Host- prefix prevents subdomain/path cookie shadowing in production.
// Local development keeps an unprefixed cookie because browsers reject
// __Host- cookies over plain HTTP.
export const DEMO_ROLE_COOKIE =
  process.env.NODE_ENV === "production" ? "__Host-vepna_demo_role" : "vepna_demo_role";

export async function getDemoSession(): Promise<DemoUser | null> {
  const store = await cookies();
  const value = store.get(DEMO_ROLE_COOKIE)?.value;
  if (!isDemoRole(value)) return null;
  return DEMO_USERS[value];
}

/** Guard for every page in the (app) group — redirects to /login when signed out. */
export async function requireDemoSession(): Promise<DemoUser> {
  const session = await getDemoSession();
  if (!session) redirect("/login");
  return session;
}

export function roleHomePath(role: Role): string {
  // Role-aware entry point; all roles share /dashboard which adapts by role.
  void role;
  return "/dashboard";
}
