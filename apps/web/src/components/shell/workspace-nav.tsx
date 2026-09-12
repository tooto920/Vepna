import Link from "next/link";
import { NotificationCenter } from "@/components/shell/notification-center";
import { Icon } from "@/components/ui";
import { cn } from "@/lib/cn";

const ITEMS = [
  { href: "/learn", label: "Výukový prostor", icon: "book" as const, tenantOnly: true },
  { href: "/tutor", label: "AI Tutor", icon: "spark" as const, tenantOnly: true },
  { href: "/admin", label: "Správa školy", icon: "people" as const, adminOnly: true },
  { href: "/platform", label: "Operations HQ", icon: "shield" as const, platformOnly: true },
  { href: "/settings", label: "Můj účet", icon: "shield" as const },
  { href: "/status", label: "Stav systému", icon: "pulse" as const },
] as const;

export function WorkspaceNav({
  active,
  role,
  platformOperator = false,
}: {
  active: "learn" | "tutor" | "admin" | "settings" | "status" | "platform";
  role?: string | null;
  platformOperator?: boolean;
}) {
  return (
    <div className="relative flex items-stretch border-b border-line">
      <nav aria-label="Navigace aplikace" className="min-w-0 flex-1 overflow-x-auto">
        <ul className="flex min-w-max items-center gap-1 py-2">
          {ITEMS.filter(
            (item) =>
              (!("adminOnly" in item) || role === "SCHOOL_ADMIN") &&
              (!("platformOnly" in item) || platformOperator) &&
              (!("tenantOnly" in item) || Boolean(role)),
          ).map((item) => {
            const isActive = item.href === `/${active}`;
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={isActive ? "page" : undefined}
                  className={cn(
                    "inline-flex min-h-11 items-center gap-2 rounded-sm px-3 text-body-sm font-medium transition-colors duration-(--duration-fast)",
                    isActive
                      ? "bg-ink-900 text-white"
                      : "text-ink-600 hover:bg-surface-sunken hover:text-ink-900",
                  )}
                >
                  <Icon name={item.icon} className="size-4" />
                  {item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      {role ? <NotificationCenter /> : null}
    </div>
  );
}
