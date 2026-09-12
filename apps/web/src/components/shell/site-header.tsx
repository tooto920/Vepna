import Link from "next/link";
import { BrandLogo } from "@/components/brand/brand-logo";
import { MobileNav } from "@/components/shell/mobile-nav";
import { buttonStyles } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";

/** Single source of truth for top-level navigation. */
export const NAV_ITEMS = [
  { href: "/#platforma", label: "Platforma" },
  { href: "/#pro-skoly", label: "Pro školy" },
  { href: "/#bezpecnost", label: "Bezpečnost" },
  { href: "/demo", label: "Demo" },
  { href: "/status", label: "Stav systému" },
] as const;

/**
 * Application shell header.
 * This is the ONE sanctioned liquid-glass surface (sticky navigation must stay
 * legible over arbitrary content while scrolling). Everything else stays solid.
 */
export function SiteHeader() {
  return (
    <header className="surface-glass sticky top-0 z-(--z-sticky)">
      <div className="container-page">
        <div className="flex h-14 items-center justify-between gap-4 md:h-(--header-height)">
          <Link
            href="/"
            aria-label="Vepna — domovská stránka"
            className="-m-2 flex items-center rounded-sm p-2"
          >
            <BrandLogo priority className="h-9 w-auto md:h-10" />
          </Link>

          {/* Desktop navigation */}
          <nav aria-label="Hlavní navigace" className="hidden lg:block">
            <ul className="flex items-center gap-1">
              {NAV_ITEMS.map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    className="inline-flex h-11 items-center rounded-sm px-3 text-body-sm font-medium text-ink-600 transition-colors duration-(--duration-fast) ease-(--ease-swift) hover:bg-surface-sunken hover:text-ink-900"
                  >
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>

          <div className="flex items-center gap-2">
            <span className="hidden sm:block">
              <Link href="/login" className={buttonStyles({ variant: "ghost", size: "sm" })}>
                Přihlásit se
              </Link>
            </span>
            <span className="hidden sm:block">
              <Link href="/demo" className={buttonStyles({ variant: "dark", size: "sm", className: "group" })}>
                Vyzkoušet demo <Icon name="arrow" className="size-3.5 transition-transform group-hover:translate-x-0.5" />
              </Link>
            </span>
            <MobileNav />
          </div>
        </div>
      </div>
    </header>
  );
}
