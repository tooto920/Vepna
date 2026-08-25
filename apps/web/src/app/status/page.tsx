import type { Metadata } from "next";
import { StatusView } from "@/components/status/status-view";

export const metadata: Metadata = {
  title: "Stav systému",
  description:
    "Aktuální dostupnost služeb platformy Vepna — API a databáze.",
};

export default function StatusPage() {
  return (
    <div className="container-page max-w-3xl py-12 md:py-16">
      <header>
        <h1 className="text-h1 font-semibold text-ink-900">Stav systému</h1>
        <p className="mt-3 text-body text-ink-600">
          Přehled dostupnosti jednotlivých služeb platformy. Data pocházejí
          přímo z veřejných koncových bodů API.
        </p>
      </header>
      <div className="mt-10">
        <StatusView />
      </div>
    </div>
  );
}
