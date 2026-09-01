import type { Metadata } from "next";
import Link from "next/link";
import { LoginForm } from "@/components/auth/login-form";
import { BrandLogo } from "@/components/brand/brand-logo";

export const metadata: Metadata = {
  title: "Přihlášení",
  description: "Přihlášení do platformy Vepna.",
};

export default function LoginPage() {
  return (
    <div className="container-page flex min-h-[calc(100dvh-8rem)] max-w-lg items-center py-12">
      <div className="w-full">
        <Link
          href="/"
          aria-label="Vepna — domovská stránka"
          className="-ml-2 mb-9 hidden rounded-sm p-2 md:inline-flex"
        >
          <BrandLogo priority className="h-11 w-auto" />
        </Link>
        <p className="text-caption font-semibold uppercase tracking-wider text-accent-700">
          Vepna pro školy
        </p>
        <h1 className="mt-3 text-h1 font-semibold text-ink-900">Přihlášení</h1>
        <p className="mt-3 text-body text-ink-600">
          Přihlaste se účtem školy. Organizace se zadává explicitně, aby byl
          každý požadavek bezpečně oddělený od ostatních škol.
        </p>
        <div className="mt-8">
          <LoginForm />
        </div>
        <aside className="mt-8 rounded-sm border border-line bg-surface-muted p-4 text-body-sm text-ink-600">
          <p className="font-medium text-ink-900">Lokální demonstrační účty</p>
          <p className="mt-2">admin@demo.vepna.local · teacher@demo.vepna.local · student@demo.vepna.local</p>
          <p className="mt-2 text-caption">Všechny používají heslo zadané při spuštění vývojového seedu. Žádné heslo není uloženo ve frontendu.</p>
        </aside>
      </div>
    </div>
  );
}
