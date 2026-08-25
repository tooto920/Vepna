import Link from "next/link";
import { buttonStyles } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

/* Hand-drawn 20px stroke icons — aria-hidden decoration next to visible text. */
function IconTutor() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="size-5"
    >
      <path d="M3 5.5A1.5 1.5 0 0 1 4.5 4h11A1.5 1.5 0 0 1 17 5.5v7a1.5 1.5 0 0 1-1.5 1.5H8l-3.5 3v-3h-.001A1.5 1.5 0 0 1 3 12.5v-7Z" />
      <path d="M7 8h6M7 11h3" />
    </svg>
  );
}

function IconLessons() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="size-5"
    >
      <path d="M6 3h8a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z" />
      <path d="M8 6.5h4M8 9.5h4M8 12.5h2" />
    </svg>
  );
}

function IconAnalytics() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="size-5"
    >
      <path d="M3 17V3" />
      <path d="M3 17h14" />
      <path d="m6.5 12 3-3.5 2.5 2L15.5 6" />
    </svg>
  );
}

const PLATFORM_FEATURES = [
  {
    icon: <IconTutor />,
    title: "AI tutor s nápovědami",
    body: "Tutor vede studenty nápovědami krok za krokem a řešení neprozradí předčasně. Když AI není dostupná, výuka pokračuje bez přerušení.",
  },
  {
    icon: <IconLessons />,
    title: "Lekce a automaticky hodnocené úlohy",
    body: "Interaktivní lekce a cvičení s okamžitým vyhodnocením kódu. Učitel vidí pokrok třídy v reálném čase.",
  },
  {
    icon: <IconAnalytics />,
    title: "Analýzy pro vedení školy",
    body: "Přehled aktivit tříd, pokroku studentů i využívání licence. Data agregovaná se zaměřením na soukromí.",
  },
] as const;

const ROLE_SECTIONS = [
  {
    role: "Student",
    description:
      "Jasná cesta lekcemi, okamžitá zpětná vazba a tutor, který pomáhá nápovědou místo hotového řešení.",
    points: [
      "Osobní postup a statistiky učení",
      "Lekce, úlohy a soutěže",
      "Úspěchy a motivace dlouhodobého růstu",
    ],
  },
  {
    role: "Učitel",
    description:
      "Každodenní nástroj pro přípravu, zadávání a kontrolu — navržený pro rychlost a přehlednost.",
    points: [
      "Třídy, studenty a zadání na jednom místě",
      "Materiály s řízeným sdílením",
      "Analytika pokroku celé třídy i jednotlivců",
    ],
  },
  {
    role: "Ředitel školy",
    description:
      "Shrnutí na úrovni školy: co funguje, kde je potřeba podpora a jak se využívá licence.",
    points: [
      "Školští statistiky a trendy",
      "Aktivita učitelů a tříd",
      "Přehled využití licenčních míst",
    ],
  },
] as const;

const SECURITY_POINTS = [
  "Izolace dat škol na úrovni databáze — škola A nikdy nevidí data školy B.",
  "Soukromí podle GDPR: minimalizace dat, stanovené doby uchovávání, export i výmaz na vyžádání.",
  "AI běží na infrastruktuře školy/projektu — obsah lekcí neodesíláme do veřejných služeb.",
  "Neměnný auditní log bezpečnostně relevantních událostí.",
] as const;

export default function HomePage() {
  return (
    <>
      {/* Hero */}
      <section className="border-b border-line">
        <div className="container-page py-16 md:py-20">
          <p className="text-caption font-semibold uppercase tracking-wider text-accent-700">
            Vzdělávací platforma pro školy
          </p>
          <h1 className="mt-3 max-w-3xl text-display font-bold text-ink-900">
            Výuka programování, na kterou se škola může spolehnout.
          </h1>
          <p className="mt-4 max-w-2xl text-body-lg text-ink-600">
            Vepna spojuje interaktivní lekce, automatické hodnocení úloh a AI
            tutora s rozmyslenými nápovědami. Učitelům přináší materiály a
            analytiku, vedení škol jasný přehled.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="#platforma" className={buttonStyles({ size: "lg" })}>
              Prozkoumat platformu
            </Link>
            <Link
              href="/status"
              className={buttonStyles({ variant: "secondary", size: "lg" })}
            >
              Stav systému
            </Link>
          </div>
        </div>
      </section>

      {/* Platform features */}
      <section id="platforma" aria-labelledby="platforma-title" className="scroll-mt-20">
        <div className="container-page py-16 md:py-20">
          <h2 id="platforma-title" className="text-h1 font-semibold text-ink-900">
            Co uvnitř platformy
          </h2>
          <p className="mt-3 max-w-2xl text-body-lg text-ink-600">
            Tři propojené části, které pokrývají výuku od hodiny až po rozhodování
            vedení školy.
          </p>
          <div className="mt-12 grid gap-4 md:grid-cols-3">
            {PLATFORM_FEATURES.map((feature) => (
              <Card key={feature.title}>
                <div className="flex size-10 items-center justify-center rounded-sm bg-accent-50 text-accent-700">
                  {feature.icon}
                </div>
                <h3 className="mt-4 text-h3 font-semibold text-ink-900">
                  {feature.title}
                </h3>
                <p className="mt-2 text-body-sm leading-relaxed text-ink-600">
                  {feature.body}
                </p>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* Roles */}
      <section
        id="pro-skoly"
        aria-labelledby="pro-skoly-title"
        className="scroll-mt-20 border-t border-line bg-surface-muted"
      >
        <div className="container-page py-16 md:py-20">
          <h2 id="pro-skoly-title" className="text-h1 font-semibold text-ink-900">
            Navrženo pro všechny role ve škole
          </h2>
          <p className="mt-3 max-w-2xl text-body-lg text-ink-600">
            Každá role vidí jen to své — rozhraní studenta, učitele i ředitele
            sdílí stejný designový základ.
          </p>
          <div className="mt-12 grid gap-4 lg:grid-cols-3">
            {ROLE_SECTIONS.map((section) => (
              <Card key={section.role} padding="md">
                <h3 className="text-h3 font-semibold text-ink-900">
                  {section.role}
                </h3>
                <p className="mt-2 text-body-sm text-ink-600">
                  {section.description}
                </p>
                <ul className="mt-4 flex flex-col gap-2.5">
                  {section.points.map((point) => (
                    <li
                      key={point}
                      className="flex items-start gap-2.5 text-body-sm text-ink-700"
                    >
                      <svg
                        aria-hidden="true"
                        viewBox="0 0 16 16"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="1.75"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        className="mt-1 size-4 shrink-0 text-accent-700"
                      >
                        <path d="m3.5 8.5 3 3 6-7" />
                      </svg>
                      {point}
                    </li>
                  ))}
                </ul>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* Security */}
      <section
        id="bezpecnost"
        aria-labelledby="bezpecnost-title"
        className="scroll-mt-20 border-t border-line"
      >
        <div className="container-page grid gap-6 py-16 md:grid-cols-2 md:py-20">
          <div>
            <h2 id="bezpecnost-title" className="text-h1 font-semibold text-ink-900">
              Bezpečnost a soukromí jako základ
            </h2>
            <p className="mt-4 max-w-xl text-body text-ink-600">
              Vepna je placená platforma pro školy — pracujeme s daty nezletilých
              studentů. Bezpečnost proto není funkce, ale podmínka.
            </p>
          </div>
          <ul className="flex flex-col divide-y divide-line rounded-md border border-line bg-surface shadow-xs">
            {SECURITY_POINTS.map((point) => (
              <li key={point} className="flex items-start gap-3 px-6 py-4">
                <span
                  aria-hidden="true"
                  className="mt-1.5 size-1.5 shrink-0 rounded-full bg-accent-700"
                />
                <span className="text-body-sm text-ink-700">{point}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* Closing band */}
      <section className="border-t border-line bg-surface-muted">
        <div className="container-page py-16 text-center md:py-20">
          <h2 className="text-h2 font-semibold text-ink-900">
            Chcete Vepnu na své škole?
          </h2>
          <p className="mx-auto mt-3 max-w-xl text-body text-ink-600">
            Pilotní provoz se připravuje ve spolupráci s prvními českými
            školami. Aktuální dostupnost systému sledujte na stránce stavu.
          </p>
          <div className="mt-8 flex justify-center">
            <Link
              href="/status"
              className={buttonStyles({ variant: "secondary", size: "lg" })}
            >
              Zobrazit stav systému
            </Link>
          </div>
        </div>
      </section>
    </>
  );
}
