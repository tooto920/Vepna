"use client";

import { FormEvent, type KeyboardEvent, useMemo, useRef, useState } from "react";
import { Icon, type IconName } from "@/components/ui/icon";
import { BrandLogo } from "@/components/brand/brand-logo";
import { getTutorProvider } from "@/lib/ai/tutor-provider";
import {
  CLASS_PROGRESS,
  DEMO_ACCOUNTS,
  NOTIFICATIONS,
  STUDENT_ASSIGNMENTS,
  TEACHER_SUBMISSIONS,
  WEEKLY_ACTIVITY,
  type DemoRole,
} from "@/lib/demo/product-demo";

const ROLE_ORDER: DemoRole[] = ["student", "teacher", "admin"];

const NAV_ITEMS: { icon: IconName; label: string }[] = [
  { icon: "grid", label: "Přehled" },
  { icon: "book", label: "Výuka" },
  { icon: "code", label: "Úlohy" },
  { icon: "message", label: "AI tutor" },
  { icon: "trend", label: "Pokrok" },
];

function RoleSwitcher({ role, onChange }: { role: DemoRole; onChange: (role: DemoRole) => void }) {
  const tabs = useRef<Array<HTMLButtonElement | null>>([]);

  function selectFromKeyboard(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let nextIndex: number | undefined;
    if (event.key === "ArrowRight") nextIndex = (index + 1) % ROLE_ORDER.length;
    if (event.key === "ArrowLeft") nextIndex = (index - 1 + ROLE_ORDER.length) % ROLE_ORDER.length;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = ROLE_ORDER.length - 1;
    if (nextIndex === undefined) return;
    event.preventDefault();
    onChange(ROLE_ORDER[nextIndex]);
    tabs.current[nextIndex]?.focus();
  }

  return (
    <div
      role="tablist"
      aria-label="Vybrat demo účet"
      className="inline-flex rounded-full border border-line bg-surface-sunken p-1"
    >
        {ROLE_ORDER.map((item, index) => (
        <button
          key={item}
          type="button"
          role="tab"
          aria-selected={role === item}
          tabIndex={role === item ? 0 : -1}
          ref={(element) => { tabs.current[index] = element; }}
          onClick={() => onChange(item)}
          onKeyDown={(event) => selectFromKeyboard(event, index)}
          className={`min-h-9 rounded-full px-3 text-caption font-semibold transition-all duration-(--duration-normal) ${
            role === item
              ? "bg-surface text-ink-900 shadow-sm"
              : "text-ink-500 hover:text-ink-900"
          }`}
        >
          {DEMO_ACCOUNTS[item].label}
        </button>
      ))}
    </div>
  );
}

function MetricStrip({ role }: { role: DemoRole }) {
  return (
    <div className="grid border-y border-line sm:grid-cols-3">
      {DEMO_ACCOUNTS[role].metrics.map((metric, index) => (
        <div
          key={metric.label}
          className={`px-5 py-4 ${index > 0 ? "border-t border-line sm:border-l sm:border-t-0" : ""}`}
        >
          <p className="text-caption font-medium text-ink-500">{metric.label}</p>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="tnum text-h2 font-semibold tracking-tight text-ink-900">{metric.value}</span>
            <span
              className={`text-caption ${
                metric.tone === "positive"
                  ? "text-success"
                  : metric.tone === "warning"
                    ? "text-warning-text"
                    : "text-ink-500"
              }`}
            >
              {metric.detail}
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}

function ActivityChart({ compact = false }: { compact?: boolean }) {
  const points = WEEKLY_ACTIVITY.map((value, index) => {
    const x = (index / (WEEKLY_ACTIVITY.length - 1)) * 100;
    const y = 100 - value;
    return `${x},${y}`;
  }).join(" ");

  return (
    <div className={compact ? "h-28" : "h-44"}>
      <svg
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        role="img"
        aria-label="Zapojení studentů za posledních dvanáct týdnů roste ze 42 na 93 procent"
        className="size-full overflow-visible"
      >
        <defs>
          <linearGradient id="activity-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="var(--accent-600)" stopOpacity="0.22" />
            <stop offset="1" stopColor="var(--accent-600)" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[20, 40, 60, 80].map((y) => (
          <line key={y} x1="0" y1={y} x2="100" y2={y} stroke="var(--line)" strokeWidth="0.7" />
        ))}
        <polygon points={`0,100 ${points} 100,100`} fill="url(#activity-fill)" />
        <polyline
          points={points}
          fill="none"
          stroke="var(--accent-700)"
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  );
}

function StudentDashboard() {
  const [message, setMessage] = useState("");
  const [reply, setReply] = useState(
    "Podívej se na řádek 4. Funkce výsledek vypočítá, ale zatím ho nepředává zpět. Co bys tam mohla doplnit?",
  );
  const [thinking, setThinking] = useState(false);

  async function askTutor(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!message.trim() || thinking) return;
    setThinking(true);
    const nextReply = await getTutorProvider().reply(message, {
      studentName: "Eliško",
      lessonTitle: "Funkce a návratové hodnoty",
      currentCode: "def obvod(a, b):\n    vysledek = 2 * (a + b)",
    });
    setReply(nextReply.text);
    setMessage("");
    setThinking(false);
  }

  return (
    <div className="grid gap-4 p-4 lg:grid-cols-[minmax(0,1.35fr)_minmax(16rem,0.65fr)] lg:p-5">
      <div className="space-y-4">
        <section className="overflow-hidden rounded-lg bg-ink-900 text-white shadow-md">
          <div className="grid gap-6 p-5 md:grid-cols-[1fr_auto] md:items-end">
            <div>
              <span className="inline-flex items-center gap-2 text-caption font-semibold text-accent-100">
                <span className="size-1.5 rounded-full bg-accent-600" /> Pokračovat v Pythonu
              </span>
              <h3 className="mt-3 text-h2 font-semibold">Funkce a návratové hodnoty</h3>
              <p className="mt-2 max-w-lg text-body-sm leading-relaxed text-white/65">
                Naučíš se rozdělit program na malé části, které můžeš znovu použít.
              </p>
            </div>
            <button type="button" className="inline-flex min-h-11 items-center justify-center gap-2 rounded-sm bg-white px-4 text-body-sm font-semibold text-ink-900 transition-transform hover:-translate-y-0.5">
              Pokračovat <Icon name="arrow" className="size-4" />
            </button>
          </div>
          <div className="h-1 bg-white/10"><div className="h-full w-[64%] bg-accent-600" /></div>
        </section>

        <section className="rounded-lg border border-line bg-surface p-5 shadow-xs">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="text-caption font-semibold uppercase tracking-wider text-ink-500">Tvoje tempo</p>
              <h3 className="mt-1 text-h3 font-semibold text-ink-900">Aktivita za 12 týdnů</h3>
            </div>
            <span className="rounded-full bg-success-bg px-2.5 py-1 text-caption font-semibold text-success-text">+18 %</span>
          </div>
          <div className="mt-5"><ActivityChart compact /></div>
        </section>

        <section aria-labelledby="student-tasks-title" className="rounded-lg border border-line bg-surface shadow-xs">
          <div className="flex items-center justify-between border-b border-line px-5 py-4">
            <h3 id="student-tasks-title" className="font-semibold text-ink-900">Nejbližší úlohy</h3>
            <button type="button" className="text-caption font-semibold text-accent-700 hover:text-accent-800">Všechny úlohy</button>
          </div>
          <ul className="divide-y divide-line">
            {STUDENT_ASSIGNMENTS.map((task) => (
              <li key={task.title} className="flex items-center gap-3 px-5 py-3.5">
                <span className="flex size-9 items-center justify-center rounded-sm bg-accent-50 text-accent-700"><Icon name="code" className="size-4" /></span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-body-sm font-semibold text-ink-900">{task.title}</span>
                  <span className="block text-caption text-ink-500">{task.course}</span>
                </span>
                <span className="text-right text-caption text-ink-600">{task.due}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <aside className="flex min-h-[32rem] flex-col overflow-hidden rounded-lg border border-line bg-surface shadow-sm">
        <div className="flex items-center gap-3 border-b border-line px-4 py-3.5">
          <span className="flex size-9 items-center justify-center rounded-sm bg-accent-700 text-white"><Icon name="spark" className="size-4" /></span>
          <div className="min-w-0 flex-1">
            <h3 className="text-body-sm font-semibold text-ink-900">Vepna tutor</h3>
            <p className="flex items-center gap-1.5 text-caption text-ink-500"><span className="size-1.5 rounded-full bg-success" /> Připraven pomoci</p>
          </div>
        </div>
        <div className="flex-1 space-y-4 bg-surface-muted/60 p-4">
          <div className="ml-auto max-w-[88%] rounded-lg rounded-br-sm bg-ink-900 px-3.5 py-3 text-body-sm leading-relaxed text-white">
            Proč mi funkce vrací None?
          </div>
          <div className="max-w-[92%] rounded-lg rounded-bl-sm border border-line bg-surface px-3.5 py-3 text-body-sm leading-relaxed text-ink-700 shadow-xs">
            {thinking ? <span className="inline-flex items-center gap-2 text-ink-500"><span className="size-2 animate-pulse rounded-full bg-accent-600" /> Přemýšlím nad nápovědou…</span> : reply}
          </div>
          <div className="rounded-md border border-accent-100 bg-accent-50 p-3">
            <p className="text-caption font-semibold text-accent-800">Kontext lekce</p>
            <pre className="mt-2 overflow-x-auto text-[12px] leading-5 text-ink-700"><code>{"def obvod(a, b):\n    vysledek = 2 * (a + b)"}</code></pre>
          </div>
        </div>
        <form onSubmit={askTutor} className="border-t border-line p-3">
          <label htmlFor="demo-tutor-message" className="sr-only">Zpráva pro AI tutora</label>
          <div className="flex items-end gap-2 rounded-md border border-line-strong bg-surface p-1.5 focus-within:border-accent-700">
            <textarea
              id="demo-tutor-message"
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              rows={2}
              maxLength={500}
              placeholder="Zeptej se na další nápovědu…"
              className="min-h-10 flex-1 resize-none bg-transparent px-2 py-1.5 text-body-sm text-ink-900 outline-none placeholder:text-ink-400"
            />
            <button type="submit" disabled={!message.trim() || thinking} aria-label="Odeslat zprávu" className="flex size-10 items-center justify-center rounded-sm bg-ink-900 text-white transition-colors hover:bg-accent-800 disabled:opacity-40"><Icon name="arrow" className="size-4" /></button>
          </div>
        </form>
      </aside>
    </div>
  );
}

function TeacherDashboard() {
  return (
    <div className="grid gap-4 p-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(15rem,0.6fr)] lg:p-5">
      <section className="overflow-hidden rounded-lg border border-line bg-surface shadow-xs">
        <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
          <div><p className="text-caption font-semibold uppercase tracking-wider text-ink-500">Živá fronta</p><h3 className="mt-1 text-h3 font-semibold text-ink-900">Poslední odevzdání</h3></div>
          <button type="button" className="rounded-sm border border-line-strong px-3 py-2 text-caption font-semibold text-ink-700 hover:bg-surface-muted">Otevřít hodnocení</button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[34rem] text-left text-body-sm">
            <thead className="bg-surface-muted text-caption font-semibold uppercase tracking-wide text-ink-500"><tr><th className="px-5 py-3">Student</th><th className="px-4 py-3">Úloha</th><th className="px-4 py-3">Čas</th><th className="px-5 py-3 text-right">Výsledek</th></tr></thead>
            <tbody className="divide-y divide-line">
              {TEACHER_SUBMISSIONS.map((row) => <tr key={`${row.student}-${row.task}`} className="transition-colors hover:bg-surface-muted"><td className="px-5 py-3.5 font-semibold text-ink-900">{row.student}</td><td className="px-4 py-3.5 text-ink-700">{row.task}</td><td className="px-4 py-3.5 text-ink-500">{row.time}</td><td className="px-5 py-3.5 text-right"><span className={`rounded-full px-2 py-1 text-caption font-semibold ${row.score === "Čeká" ? "bg-warning-bg text-warning-text" : "bg-success-bg text-success-text"}`}>{row.score}</span></td></tr>)}
            </tbody>
          </table>
        </div>
      </section>
      <aside className="space-y-4">
        <section className="rounded-lg border border-line bg-surface p-5 shadow-xs">
          <span className="flex size-9 items-center justify-center rounded-sm bg-warning-bg text-warning-text"><Icon name="pulse" className="size-4" /></span>
          <p className="mt-4 text-caption font-semibold uppercase tracking-wider text-ink-500">Signál k akci</p>
          <h3 className="mt-1 font-semibold text-ink-900">Pět studentů se zaseklo u cyklů</h3>
          <p className="mt-2 text-body-sm leading-relaxed text-ink-600">Ve třech pokusech opakují stejnou chybu. Doporučujeme krátké společné vysvětlení.</p>
          <button type="button" className="mt-4 inline-flex items-center gap-2 text-body-sm font-semibold text-accent-700">Zobrazit skupinu <Icon name="arrow" className="size-4" /></button>
        </section>
        <section className="rounded-lg border border-line bg-surface p-5 shadow-xs">
          <div className="flex items-center justify-between"><h3 className="font-semibold text-ink-900">Pokrok tříd</h3><span className="text-caption text-ink-500">Tento měsíc</span></div>
          <div className="mt-4 space-y-4">{CLASS_PROGRESS.slice(0, 3).map((item) => <div key={item.name}><div className="flex justify-between text-caption"><span className="font-semibold text-ink-700">{item.name}</span><span className="tnum text-ink-500">{item.progress} %</span></div><div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-sunken"><div className="h-full rounded-full bg-accent-700" style={{ width: `${item.progress}%` }} /></div></div>)}</div>
        </section>
      </aside>
    </div>
  );
}

function AdminDashboard() {
  return (
    <div className="grid gap-4 p-4 lg:grid-cols-[minmax(0,1.35fr)_minmax(16rem,0.65fr)] lg:p-5">
      <div className="space-y-4">
        <section className="rounded-lg border border-line bg-surface p-5 shadow-xs">
          <div className="flex items-start justify-between gap-4"><div><p className="text-caption font-semibold uppercase tracking-wider text-ink-500">Celá škola</p><h3 className="mt-1 text-h3 font-semibold text-ink-900">Týdenní zapojení</h3></div><div className="text-right"><p className="tnum text-h2 font-semibold text-ink-900">93 %</p><p className="text-caption text-success">+4,2 %</p></div></div>
          <div className="mt-5"><ActivityChart /></div>
          <div className="mt-2 flex justify-between text-caption text-ink-400"><span>Prosinec</span><span>Leden</span><span>Únor</span><span>Březen</span></div>
        </section>
        <section className="overflow-hidden rounded-lg border border-line bg-surface shadow-xs">
          <div className="border-b border-line px-5 py-4"><h3 className="font-semibold text-ink-900">Výkon tříd</h3></div>
          <div className="overflow-x-auto"><table className="w-full min-w-[30rem] text-left text-body-sm"><thead className="bg-surface-muted text-caption uppercase tracking-wide text-ink-500"><tr><th className="px-5 py-3">Třída</th><th className="px-4 py-3">Studentů</th><th className="px-4 py-3">Pokrok</th><th className="px-5 py-3 text-right">Aktivita</th></tr></thead><tbody className="divide-y divide-line">{CLASS_PROGRESS.map((item) => <tr key={item.name}><td className="px-5 py-3.5 font-semibold text-ink-900">{item.name}</td><td className="tnum px-4 py-3.5 text-ink-600">{item.students}</td><td className="px-4 py-3.5"><div className="flex items-center gap-3"><div className="h-1.5 w-24 overflow-hidden rounded-full bg-surface-sunken"><div className="h-full bg-accent-700" style={{ width: `${item.progress}%` }} /></div><span className="tnum text-caption text-ink-500">{item.progress} %</span></div></td><td className="tnum px-5 py-3.5 text-right font-semibold text-ink-700">{item.activity}</td></tr>)}</tbody></table></div>
        </section>
      </div>
      <aside className="space-y-4">
        <section className="rounded-lg border border-line bg-ink-900 p-5 text-white shadow-md">
          <div className="flex items-center justify-between"><span className="text-caption font-semibold uppercase tracking-wider text-white/50">Licence</span><Icon name="school" className="text-accent-100" /></div>
          <p className="mt-6 text-[2rem] font-semibold tracking-tight">234 / 300</p><p className="mt-1 text-body-sm text-white/60">aktivních licenčních míst</p>
          <div className="mt-5 h-2 overflow-hidden rounded-full bg-white/10"><div className="h-full w-[78%] rounded-full bg-accent-600" /></div>
          <p className="mt-3 text-caption text-white/50">Při současném tempu kapacita vystačí do září 2027.</p>
        </section>
        <section className="rounded-lg border border-line bg-surface shadow-xs">
          <div className="border-b border-line px-5 py-4"><h3 className="font-semibold text-ink-900">Co se děje ve škole</h3></div>
          <ul className="divide-y divide-line">{NOTIFICATIONS.map((item) => <li key={item.title} className="px-5 py-4"><div className="flex gap-3"><span className="mt-1.5 size-2 shrink-0 rounded-full bg-accent-600" /><div><p className="text-body-sm font-semibold text-ink-900">{item.title}</p><p className="mt-1 text-caption leading-relaxed text-ink-500">{item.detail}</p><p className="mt-2 text-[11px] font-medium uppercase tracking-wide text-ink-400">{item.time}</p></div></div></li>)}</ul>
        </section>
      </aside>
    </div>
  );
}

export function DemoWorkspace({ initialRole = "student", embedded = false }: { initialRole?: DemoRole; embedded?: boolean }) {
  const [role, setRole] = useState<DemoRole>(initialRole);
  const account = DEMO_ACCOUNTS[role];
  const dashboard = useMemo(() => {
    if (role === "teacher") return <TeacherDashboard />;
    if (role === "admin") return <AdminDashboard />;
    return <StudentDashboard />;
  }, [role]);

  return (
    <div className={`overflow-hidden border border-line bg-surface shadow-lg ${embedded ? "rounded-xl" : "min-h-[46rem] rounded-lg"}`}>
      <div className="flex min-h-[42rem]">
        <aside className="hidden w-16 shrink-0 flex-col items-center border-r border-white/10 bg-ink-900 py-4 text-white lg:flex">
          <span aria-label="Vepna" className="flex size-10 items-center justify-center">
            <BrandLogo variant="mark" surface="dark" className="h-9 w-auto" />
          </span>
          <nav aria-label="Demo navigace" className="mt-8 flex flex-1 flex-col gap-2">
            {NAV_ITEMS.map((item, index) => <button key={item.label} type="button" aria-label={item.label} className={`flex size-10 items-center justify-center rounded-sm transition-colors ${index === 0 ? "bg-white text-ink-900" : "text-white/50 hover:bg-white/10 hover:text-white"}`}><Icon name={item.icon} className="size-4" /></button>)}
          </nav>
          <button type="button" aria-label="Nastavení" className="flex size-10 items-center justify-center rounded-sm text-white/50 hover:bg-white/10 hover:text-white"><Icon name="school" className="size-4" /></button>
        </aside>

        <div className="min-w-0 flex-1 bg-surface-muted/70">
          <div className="flex min-h-16 flex-wrap items-center justify-between gap-3 border-b border-line bg-surface px-4 py-3 lg:px-5">
            <RoleSwitcher role={role} onChange={setRole} />
            <div className="flex items-center gap-3">
              <button type="button" aria-label="Oznámení, tři nové" className="relative flex size-10 items-center justify-center rounded-full border border-line text-ink-600 hover:bg-surface-muted"><Icon name="pulse" className="size-4" /><span className="absolute right-1.5 top-1.5 size-2 rounded-full border-2 border-white bg-danger" /></button>
              <div className="hidden text-right sm:block"><p className="text-caption font-semibold text-ink-900">{account.name}</p><p className="text-[11px] text-ink-500">{account.context}</p></div>
              <span className="flex size-9 items-center justify-center rounded-full bg-accent-100 text-caption font-bold text-accent-800">{account.initials}</span>
            </div>
          </div>

          <header className="bg-surface px-4 pb-5 pt-6 lg:px-5">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div><p className="text-caption font-semibold uppercase tracking-wider text-accent-700">Čtvrtek 27. srpna</p><h2 className="mt-2 text-h1 font-semibold tracking-tight text-ink-900">{account.headline}</h2><p className="mt-2 max-w-2xl text-body-sm text-ink-600">{account.subline}</p></div>
              {role !== "student" ? <button type="button" className="inline-flex min-h-10 items-center gap-2 rounded-sm bg-ink-900 px-4 text-body-sm font-semibold text-white hover:bg-accent-800"><Icon name={role === "teacher" ? "code" : "trend"} className="size-4" />{role === "teacher" ? "Nové zadání" : "Exportovat report"}</button> : null}
            </div>
          </header>
          <MetricStrip role={role} />
          {dashboard}
        </div>
      </div>
    </div>
  );
}
