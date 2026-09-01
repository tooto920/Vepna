import Link from "next/link";
import { BrandLogo } from "@/components/brand/brand-logo";
import { DemoWorkspace } from "@/components/demo/demo-workspace";
import { buttonStyles } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";

const TRUST_SIGNALS = [
  ["3 role", "jedna bezpečná platforma"],
  ["< 5 min", "od přihlášení k první lekci"],
  ["100 %", "tenantově oddělená data"],
  ["24 / 7", "výuka funguje i bez AI"],
] as const;

function HeroPreview() {
  const bars = [48, 66, 59, 72, 68, 82, 77, 91, 86, 94];
  return (
    <div className="hero-product-frame animate-enter-delay-2 relative mx-auto w-full max-w-[42rem] overflow-hidden rounded-xl border border-white/70 bg-white/90 shadow-[0_32px_90px_rgba(15,23,42,0.18)] backdrop-blur-sm">
      <div className="flex h-11 items-center justify-between border-b border-line px-4">
        <div className="flex items-center gap-1.5" aria-hidden="true"><span className="size-2.5 rounded-full bg-[#ff6b6b]" /><span className="size-2.5 rounded-full bg-[#f5c451]" /><span className="size-2.5 rounded-full bg-[#55b982]" /></div>
        <span className="rounded-full bg-surface-muted px-3 py-1 text-[10px] font-semibold text-ink-500">app.vepna.cz / přehled</span>
        <span className="flex items-center gap-1.5 text-[10px] font-semibold text-success"><span className="size-1.5 rounded-full bg-success" /> Vše v pořádku</span>
      </div>
      <div className="grid min-h-[29rem] grid-cols-[3.5rem_1fr] sm:grid-cols-[8.5rem_1fr]">
        <aside className="bg-ink-900 px-2 py-4 text-white">
          <div className="flex h-8 items-center px-1.5">
            <BrandLogo surface="dark" className="h-7 w-auto max-w-[6.75rem]" />
          </div>
          <div className="mt-8 space-y-1.5">{["Přehled", "Třídy", "Úlohy", "Analytika"].map((item, index) => <div key={item} className={`flex h-9 items-center gap-2 rounded-sm px-2 text-[11px] ${index === 0 ? "bg-white/12 text-white" : "text-white/45"}`}><Icon name={index === 0 ? "grid" : index === 1 ? "people" : index === 2 ? "code" : "trend"} className="size-3.5" /><span className="hidden sm:block">{item}</span></div>)}</div>
        </aside>
        <div className="min-w-0 bg-surface-muted/70 p-4 sm:p-5">
          <div className="flex items-start justify-between gap-3"><div><p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-accent-700">Třída 8.B</p><h2 className="mt-1 text-lg font-semibold tracking-tight text-ink-900">Dobré odpoledne, Petro.</h2><p className="mt-1 text-[11px] text-ink-500">Třída drží tempo. Tři práce čekají na kontrolu.</p></div><span className="flex size-8 items-center justify-center rounded-full bg-accent-100 text-[10px] font-bold text-accent-800">PS</span></div>
          <div className="mt-5 grid grid-cols-3 divide-x divide-line rounded-md border border-line bg-surface shadow-xs">{[["Aktivní", "27 / 29"], ["Pokrok", "74 %"], ["Ke kontrole", "3"]].map(([label, value]) => <div key={label} className="px-3 py-3"><p className="text-[9px] text-ink-400">{label}</p><p className="tnum mt-1 text-sm font-semibold text-ink-900">{value}</p></div>)}</div>
          <div className="mt-4 grid gap-3 sm:grid-cols-[1.25fr_0.75fr]">
            <div className="rounded-md border border-line bg-surface p-3 shadow-xs"><div className="flex items-center justify-between"><span className="text-[11px] font-semibold text-ink-900">Aktivita třídy</span><span className="text-[9px] font-semibold text-success">+8,4 %</span></div><div className="mt-5 flex h-24 items-end gap-1.5">{bars.map((height, index) => <div key={index} className="flex-1 rounded-t-[2px] bg-accent-100" style={{ height: `${height}%` }}><div className={`h-full w-full rounded-t-[2px] ${index > 6 ? "bg-accent-600" : "bg-accent-200"}`} /></div>)}</div><div className="mt-2 flex justify-between text-[8px] text-ink-400"><span>Po</span><span>St</span><span>Pá</span><span>Dnes</span></div></div>
            <div className="rounded-md bg-ink-900 p-3 text-white shadow-sm"><div className="flex items-center gap-2"><span className="flex size-7 items-center justify-center rounded-sm bg-accent-600"><Icon name="spark" className="size-3.5" /></span><div><p className="text-[10px] font-semibold">AI signál</p><p className="text-[8px] text-white/45">Právě teď</p></div></div><p className="mt-4 text-[11px] font-medium leading-relaxed">Pět studentů opakuje stejnou chybu u cyklu <code className="text-accent-100">for</code>.</p><div className="mt-4 h-px bg-white/10" /><p className="mt-3 text-[9px] leading-relaxed text-white/50">Doporučení: krátké společné vysvětlení před další úlohou.</p></div>
          </div>
          <div className="mt-3 flex items-center gap-3 rounded-md border border-line bg-surface p-3 shadow-xs"><span className="flex size-8 items-center justify-center rounded-sm bg-success-bg text-success-text"><Icon name="check" className="size-4" /></span><div className="min-w-0 flex-1"><p className="truncate text-[10px] font-semibold text-ink-900">Adam Král dokončil „Cyklus for v praxi“</p><p className="text-[9px] text-ink-400">92 % · před 8 minutami</p></div><span className="rounded-full bg-success-bg px-2 py-1 text-[8px] font-semibold text-success-text">Hotovo</span></div>
        </div>
      </div>
    </div>
  );
}

export default function HomePage() {
  return (
    <>
      <section className="hero-canvas relative isolate overflow-hidden border-b border-line">
        <div aria-hidden="true" className="hero-aura" />
        <div className="container-wide relative grid min-h-[calc(100svh-4rem)] items-center gap-12 py-16 lg:grid-cols-[0.82fr_1.18fr] lg:py-20">
          <div className="relative z-10 max-w-xl">
            <div className="animate-enter inline-flex items-center gap-2 rounded-full border border-accent-200 bg-white/70 px-3 py-1.5 text-caption font-semibold text-accent-800 shadow-xs backdrop-blur">
              <span className="relative flex size-2"><span className="absolute inline-flex size-full animate-ping rounded-full bg-accent-600 opacity-35" /><span className="relative size-2 rounded-full bg-accent-700" /></span>
              Soukromá AI pro české školy
            </div>
            <h1 className="animate-enter-delay-1 mt-6 text-[clamp(2.75rem,6vw,5.4rem)] font-semibold leading-[0.94] tracking-[-0.055em] text-ink-900">Výuka, která vidí <span className="text-accent-700">každého.</span></h1>
            <p className="animate-enter-delay-2 mt-7 max-w-lg text-body-lg leading-relaxed text-ink-600">Vepna propojuje interaktivní programování, citlivého AI tutora a data, ze kterých učitel pozná, kdy má zasáhnout.</p>
            <div className="animate-enter-delay-3 mt-8 flex flex-col gap-3 sm:flex-row"><Link href="/demo" className={buttonStyles({ variant: "dark", size: "lg", className: "group" })}>Otevřít živé demo <Icon name="arrow" className="size-4 transition-transform group-hover:translate-x-0.5" /></Link><Link href="#platforma" className={buttonStyles({ variant: "secondary", size: "lg" })}>Podívat se dovnitř</Link></div>
            <div className="animate-enter-delay-3 mt-10 flex items-center gap-4 text-caption text-ink-500"><div className="flex -space-x-2" aria-hidden="true">{["EN", "PS", "JD"].map((initials, index) => <span key={initials} className={`flex size-8 items-center justify-center rounded-full border-2 border-white text-[9px] font-bold ${index === 0 ? "bg-accent-100 text-accent-800" : index === 1 ? "bg-ink-900 text-white" : "bg-info-bg text-info-text"}`}>{initials}</span>)}</div><p><strong className="font-semibold text-ink-700">Student, učitel i vedení.</strong><br />Každý vidí přesně to, co potřebuje.</p></div>
          </div>
          <div className="relative lg:-mr-20 xl:-mr-28"><HeroPreview /><div aria-hidden="true" className="absolute -bottom-8 left-[12%] right-[8%] -z-10 h-24 rounded-full bg-accent-600/20 blur-3xl" /></div>
        </div>
      </section>

      <section aria-label="Hlavní vlastnosti platformy" className="border-b border-line bg-surface"><div className="container-wide grid divide-y divide-line sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-4">{TRUST_SIGNALS.map(([value, label]) => <div key={value} className="px-4 py-7 sm:px-6"><p className="tnum text-h2 font-semibold tracking-tight text-ink-900">{value}</p><p className="mt-1 text-caption text-ink-500">{label}</p></div>)}</div></section>

      <section id="platforma" aria-labelledby="platforma-title" className="scroll-mt-20 overflow-hidden py-20 md:py-28">
        <div className="container-wide">
          <div className="grid gap-10 lg:grid-cols-[0.7fr_1.3fr] lg:items-end"><div><p className="section-kicker">Ne popis. Skutečný produkt.</p><h2 id="platforma-title" className="mt-4 max-w-md text-[clamp(2rem,4vw,3.4rem)] font-semibold leading-[1.02] tracking-[-0.04em] text-ink-900">Tři pohledy. Jedna pravda o výuce.</h2></div><p className="max-w-xl text-body-lg leading-relaxed text-ink-600 lg:justify-self-end">Přepněte účet a projděte si prostředí, které už měsíce žije realistickou výukou na české škole. Žádné prázdné makety ani lorem ipsum.</p></div>
          <div className="content-auto mt-12 md:mt-16"><DemoWorkspace embedded /></div>
          <div className="mt-6 flex justify-end"><Link href="/demo" className="group inline-flex min-h-11 items-center gap-2 text-body-sm font-semibold text-accent-700 hover:text-accent-800">Otevřít demo na celou obrazovku <Icon name="arrow" className="size-4 transition-transform group-hover:translate-x-1" /></Link></div>
        </div>
      </section>

      <section id="pro-skoly" aria-labelledby="pro-skoly-title" className="scroll-mt-20 bg-ink-900 py-20 text-white md:py-28">
        <div className="container-wide grid gap-14 lg:grid-cols-[0.82fr_1.18fr] lg:items-center">
          <div className="max-w-lg"><span className="inline-flex size-11 items-center justify-center rounded-md border border-white/10 bg-white/5 text-accent-100"><Icon name="brain" /></span><p className="mt-8 text-caption font-semibold uppercase tracking-[0.18em] text-accent-100">Tutor, ne generátor odpovědí</p><h2 id="pro-skoly-title" className="mt-4 text-[clamp(2rem,4vw,3.5rem)] font-semibold leading-[1.02] tracking-[-0.04em]">Pomůže přemýšlet. Nepřemýšlí za studenta.</h2><p className="mt-6 text-body-lg leading-relaxed text-white/60">Vepna zná kontext lekce i dosavadní pokusy. Nabídne právě tolik pomoci, kolik student potřebuje—od otázky až po konkrétní nápovědu.</p><ul className="mt-8 space-y-4">{["Nápovědy se odkrývají postupně", "Učitel vidí témata, kde třída tápe", "Výuka pokračuje i při nedostupné AI"].map((item) => <li key={item} className="flex items-center gap-3 text-body-sm text-white/80"><span className="flex size-6 items-center justify-center rounded-full bg-accent-600/20 text-accent-100"><Icon name="check" className="size-3.5" /></span>{item}</li>)}</ul></div>
          <div className="relative overflow-hidden rounded-xl border border-white/10 bg-[#111820] shadow-2xl">
            <div className="flex items-center justify-between border-b border-white/10 px-5 py-4"><div className="flex items-center gap-3"><span className="flex size-9 items-center justify-center rounded-sm bg-accent-600"><Icon name="spark" className="size-4" /></span><div><p className="text-body-sm font-semibold">Vepna tutor</p><p className="text-caption text-white/40">Funkce · Python · 8.B</p></div></div><span className="rounded-full border border-success/30 bg-success/10 px-2.5 py-1 text-caption font-semibold text-[#7ee2b8]">Lokální model</span></div>
            <div className="grid md:grid-cols-[1fr_0.82fr]"><div className="border-b border-white/10 p-5 md:border-b-0 md:border-r"><div className="rounded-md bg-[#0b1016] p-4 font-mono text-[13px] leading-7 text-white/70"><p><span className="text-[#c792ea]">def</span> <span className="text-[#82aaff]">obvod</span>(a, b):</p><p className="pl-4">vysledek = <span className="text-[#f78c6c]">2</span> * (a + b)</p><p className="pl-4"><span className="inline-block w-0.5 animate-pulse bg-accent-600">&nbsp;</span></p></div><div className="mt-4 flex items-center justify-between text-caption text-white/40"><span>main.py</span><span>Řádek 3, sloupec 5</span></div></div><div className="space-y-4 bg-white/[0.025] p-5"><div className="ml-auto max-w-[88%] rounded-lg rounded-br-sm bg-accent-700 px-4 py-3 text-body-sm">Proč mi funkce vrací None?</div><div className="max-w-[95%] rounded-lg rounded-bl-sm border border-white/10 bg-white/5 px-4 py-3 text-body-sm leading-relaxed text-white/70">Výpočet máš správně. Ale Python zatím neví, že má hodnotu poslat ven z funkce. Které klíčové slovo se používá pro návrat výsledku?</div><button type="button" className="inline-flex min-h-10 items-center gap-2 rounded-sm border border-white/10 px-3 text-caption font-semibold text-white/70 hover:bg-white/5"><Icon name="spark" className="size-4 text-accent-100" /> Chci menší nápovědu</button></div></div>
          </div>
        </div>
      </section>

      <section id="bezpecnost" aria-labelledby="bezpecnost-title" className="scroll-mt-20 overflow-hidden py-20 md:py-28">
        <div className="container-wide grid gap-12 lg:grid-cols-[1.05fr_0.95fr] lg:items-start">
          <div className="relative min-h-[30rem] overflow-hidden rounded-xl bg-accent-50 p-6 md:p-10"><div aria-hidden="true" className="absolute -right-20 -top-20 size-72 rounded-full border-[48px] border-accent-100/70" /><div className="relative"><span className="flex size-12 items-center justify-center rounded-md bg-accent-700 text-white shadow-sm"><Icon name="shield" /></span><p className="mt-12 text-caption font-semibold uppercase tracking-[0.18em] text-accent-800">Izolace ve třech vrstvách</p><p className="mt-3 max-w-md text-h2 font-semibold leading-snug text-ink-900">Role v aplikaci. Tenantový kontext v API. Row-Level Security přímo v PostgreSQL.</p><div className="mt-10 space-y-3">{[["01", "Aplikace", "Každý objekt prochází explicitní autorizační politikou."], ["02", "API", "Organizace a role pochází ze session, nikdy z klienta."], ["03", "Databáze", "RLS odmítne cizí řádek, i kdyby selhala předchozí vrstva."]].map(([number, title, text]) => <div key={number} className="grid grid-cols-[2rem_1fr] gap-3 border-t border-accent-200 py-4"><span className="tnum text-caption font-semibold text-accent-700">{number}</span><div><p className="text-body-sm font-semibold text-ink-900">{title}</p><p className="mt-1 text-caption leading-relaxed text-ink-600">{text}</p></div></div>)}</div></div></div>
          <div className="pt-2 lg:pt-10"><p className="section-kicker">Důvěra není claim</p><h2 id="bezpecnost-title" className="mt-4 text-[clamp(2rem,4vw,3.5rem)] font-semibold leading-[1.02] tracking-[-0.04em] text-ink-900">Data dětí nejsou palivo pro cizí model.</h2><p className="mt-6 text-body-lg leading-relaxed text-ink-600">Vepna je navržená pro prostředí, kde je soukromí podmínkou. Školní data zůstávají oddělená, bezpečnostní události auditované a AI vrstva vyměnitelná.</p><div className="mt-10 border-l-2 border-accent-600 pl-6"><blockquote className="text-h3 font-medium leading-relaxed text-ink-700">„AI nikdy nerozhoduje, ke kterým datům má přístup. Kontext jí sestaví až autorizovaná aplikace.“</blockquote><p className="mt-3 text-caption font-semibold uppercase tracking-wider text-ink-500">Architektonický princip Vepny</p></div><Link href="/status" className="mt-10 inline-flex min-h-11 items-center gap-2 rounded-sm border border-line-strong px-4 text-body-sm font-semibold text-ink-900 hover:bg-surface-muted">Stav infrastruktury <Icon name="arrow" className="size-4" /></Link></div>
        </div>
      </section>

      <section className="border-t border-line bg-surface-muted py-20 md:py-24"><div className="container-wide"><div className="relative overflow-hidden rounded-xl bg-ink-900 px-6 py-12 text-white shadow-lg md:px-12 md:py-16"><div aria-hidden="true" className="absolute -right-24 -top-32 size-96 rounded-full bg-accent-600/25 blur-3xl" /><div className="relative grid gap-8 lg:grid-cols-[1fr_auto] lg:items-end"><div><p className="text-caption font-semibold uppercase tracking-[0.18em] text-accent-100">Vstupte do produktu</p><h2 className="mt-4 max-w-2xl text-[clamp(2rem,4vw,3.5rem)] font-semibold leading-[1.02] tracking-[-0.04em]">Nejlepší způsob, jak Vepnu pochopit, je chvíli ji používat.</h2><p className="mt-5 max-w-xl text-body text-white/55">Přepínejte mezi Eliškou, její učitelkou Petrou a ředitelem školy. Všechna data jsou syntetická, ale produktové situace reálné.</p></div><Link href="/demo" className={buttonStyles({ variant: "secondary", size: "lg", className: "group border-white/20 bg-white text-ink-900 hover:bg-accent-50" })}>Spustit demo <Icon name="arrow" className="size-4 transition-transform group-hover:translate-x-1" /></Link></div></div></div></section>
    </>
  );
}
