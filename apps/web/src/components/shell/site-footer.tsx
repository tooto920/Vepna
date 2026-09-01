import Link from "next/link";
import { BrandLogo } from "@/components/brand/brand-logo";

export function SiteFooter() {
  const year = new Date().getFullYear();
  return (
    <footer className="border-t border-white/10 bg-ink-900 text-white">
      <div className="container-page">
        <div className="flex flex-col gap-8 py-12 md:flex-row md:items-start md:justify-between">
          <div className="max-w-sm">
            <BrandLogo surface="dark" className="h-10 w-auto" />
            <p className="mt-2 text-body-sm leading-relaxed text-white/50">
              Soukromá AI a výuka programování pro české školy.
            </p>
          </div>

          <nav aria-label="Patička">
            <ul className="flex flex-col gap-1">
              {[
                { href: "/#platforma", label: "Platforma" },
                { href: "/#pro-skoly", label: "Pro školy" },
                { href: "/#bezpecnost", label: "Bezpečnost" },
                { href: "/demo", label: "Živé demo" },
                { href: "/status", label: "Stav systému" },
              ].map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    className="inline-flex min-h-11 items-center text-body-sm text-white/50 transition-colors duration-(--duration-fast) ease-(--ease-swift) hover:text-white"
                  >
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        </div>

        <div className="flex flex-col gap-2 border-t border-white/10 py-6 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-caption text-white/35">
            © {year} Vepna. Všechna práva vyhrazena.
          </p>
          <p className="text-caption text-white/35">Navrženo a provozováno v Česku.</p>
        </div>
      </div>
    </footer>
  );
}
