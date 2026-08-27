import type { Metadata } from "next";
import { LoginForm } from "@/components/auth/login-form";

export const metadata: Metadata = {
  title: "Přihlášení",
  description: "Přihlášení do platformy Vepna.",
};

export default function LoginPage() {
  return (
    <div className="container-page flex min-h-[calc(100dvh-8rem)] max-w-lg items-center py-12">
      <div className="w-full">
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
      </div>
    </div>
  );
}
