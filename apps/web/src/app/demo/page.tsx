import type { Metadata } from "next";
import { DemoWorkspace } from "@/components/demo/demo-workspace";

export const metadata: Metadata = {
  title: "Živé demo",
  description: "Interaktivní ukázka studentského, učitelského a školního prostředí Vepna.",
};

export default function DemoPage() {
  return (
    <div className="demo-page-bg min-h-[calc(100svh-4rem)] py-8 md:py-12">
      <div className="container-wide">
        <header className="mb-8 grid gap-4 md:grid-cols-[1fr_auto] md:items-end">
          <div><p className="section-kicker">Interaktivní produktové demo</p><h1 className="mt-3 text-h1 font-semibold tracking-tight text-ink-900">Tři účty. Jedna škola v pohybu.</h1><p className="mt-2 max-w-2xl text-body text-ink-600">Přepínejte role přímo v aplikaci. Data jsou syntetická a bezpečná, ale odpovídají několika měsícům skutečného školního provozu.</p></div>
          <p className="max-w-xs rounded-md border border-accent-200 bg-accent-50 px-4 py-3 text-caption leading-relaxed text-accent-800"><strong className="font-semibold">Demo režim:</strong> žádná změna se neukládá a kód se nespouští.</p>
        </header>
        <DemoWorkspace />
      </div>
    </div>
  );
}
