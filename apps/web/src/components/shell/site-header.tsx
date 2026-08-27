import Link from "next/link";
import { MobileNav } from "@/components/shell/mobile-nav";
import { buttonStyles } from "@/components/ui/button";

/** Single source of truth for top-level navigation. */
export const NAV_ITEMS = [
  { href: "/#platforma", label: "Platforma" },
  { href: "/#pro-skoly", label: "Pro školy" },
  { href: "/#bezpecnost", label: "Bezpečnost" },
  { href: "/learn", label: "Výuka" },
  { href: "/status", label: "Stav systému" },
] as const;

function BrandMark() {
  return (
    <span className="flex items-center gap-2">
      <span
        aria-hidden="true"
        className="flex size-7 items-center justify-center rounded-sm bg-accent-700 text-body-sm font-bold text-white"
      >
        v
      </span>
      <span className="text-h3 font-semibold tracking-tight text-ink-900">
        vepna<span className="text-accent-600">.</span>
      </span>
    </span>
  );
}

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
            <BrandMark />
          </Link>

          {/* Desktop navigation */}
          <nav aria-label="Hlavní navigace" className="hidden md:block">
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
            <Link
              href="/login"
              className={buttonStyles({
                variant: "ghost",
                size: "sm",
                className: "hidden sm:inline-flex",
              })}
            >
              Přihlásit se
            </Link>
            <Link
              href="/status"
              className={buttonStyles({
                variant: "secondary",
                size: "sm",
                className: "hidden sm:inline-flex",
              })}
            >
              Stav systému
            </Link>
            <MobileNav />
          </div>
        </div>
      </div>
    </header>
  );
}
