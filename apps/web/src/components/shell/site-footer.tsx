import Link from "next/link";

export function SiteFooter() {
  const year = new Date().getFullYear();
  return (
    <footer className="border-t border-line bg-surface-muted">
      <div className="container-page">
        <div className="flex flex-col gap-8 py-12 md:flex-row md:items-start md:justify-between">
          <div className="max-w-sm">
            <p className="text-h3 font-semibold tracking-tight text-ink-900">
              vepna<span className="text-accent-600">.</span>
            </p>
            <p className="mt-2 text-body-sm text-ink-600">
              Vzdělávací platforma pro výuku programování na českých školách.
            </p>
          </div>

          <nav aria-label="Patička">
            <ul className="flex flex-col gap-1">
              {[
                { href: "/#platforma", label: "Platforma" },
                { href: "/#pro-skoly", label: "Pro školy" },
                { href: "/#bezpecnost", label: "Bezpečnost" },
                { href: "/status", label: "Stav systému" },
              ].map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    className="inline-flex min-h-11 items-center text-body-sm text-ink-600 transition-colors duration-(--duration-fast) ease-(--ease-swift) hover:text-ink-900"
                  >
                    {item.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        </div>

        <div className="border-t border-line py-6">
          <p className="text-caption text-ink-500">
            © {year} Vepna. Všechna práva vyhrazena.
          </p>
        </div>
      </div>
    </footer>
  );
}
