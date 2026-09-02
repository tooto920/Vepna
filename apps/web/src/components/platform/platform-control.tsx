"use client";

import { FormEvent, useCallback, useDeferredValue, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Badge, Button, ErrorState, SkeletonCard, TextField, buttonStyles } from "@/components/ui";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PlatformMfaPanel } from "@/components/platform/platform-mfa-panel";
import type {
  ApiPlatformAccess,
  ApiPlatformAuditEvent,
  ApiPlatformOrganization,
  ApiPlatformSecuritySummary,
  ApiPlatformUser,
  PlatformAccountState,
  PlatformActionType,
  PlatformPendingAction,
} from "@/lib/api-client";

type View = "overview" | "users" | "organizations" | "security" | "mfa" | "audit";
const USER_PAGE_SIZE = 50;

interface StagedAction extends PlatformPendingAction {
  id: string;
  targetLabel: string;
  targetEmail: string;
}

const VIEWS: { id: View; label: string }[] = [
  { id: "overview", label: "Přehled" },
  { id: "users", label: "Uživatelé" },
  { id: "organizations", label: "Organizace" },
  { id: "security", label: "Bezpečnost" },
  { id: "mfa", label: "MFA" },
  { id: "audit", label: "Audit" },
];

const STATE_LABELS: Record<PlatformAccountState, string> = {
  ACTIVE: "Aktivní",
  SUSPENDED: "Pozastavený",
  BLOCKED: "Blokovaný",
  DEACTIVATED: "Deaktivovaný",
  DELETION_PENDING: "Čeká na výmaz",
};

const ACTION_LABELS: Record<PlatformActionType, string> = {
  SUSPEND_USER: "Pozastavit účet",
  REACTIVATE_USER: "Reaktivovat účet",
  REVOKE_SESSIONS: "Odvolat sessions",
  BLOCK_USER: "Blokovat účet",
  DEACTIVATE_USER: "Deaktivovat účet",
  TERMINATE_MEMBERSHIP: "Ukončit členství",
  REQUEST_DELETION: "Vyžádat výmaz",
  REQUIRE_PASSWORD_RESET: "Vyžádat změnu hesla",
};

const HIGH_RISK = new Set<PlatformActionType>([
  "BLOCK_USER",
  "DEACTIVATE_USER",
  "TERMINATE_MEMBERSHIP",
  "REQUEST_DELETION",
  "REACTIVATE_USER",
  "REQUIRE_PASSWORD_RESET",
]);

function message(error: unknown): string {
  if (error instanceof ApiClientError) {
    if (error.status === 401) return "Session vypršela. Přihlaste se znovu.";
    if (error.status === 403) return "Tento účet nemá platformové oprávnění.";
    return error.message;
  }
  return "Platform Control se nepodařilo načíst.";
}

function stateTone(state: PlatformAccountState): "success" | "warning" | "danger" | "neutral" {
  if (state === "ACTIVE") return "success";
  if (state === "SUSPENDED") return "warning";
  if (state === "BLOCKED" || state === "DELETION_PENDING") return "danger";
  return "neutral";
}

function formatTime(value: string | null): string {
  return value ? new Date(value).toLocaleString("cs-CZ") : "—";
}

export function PlatformControl() {
  const [view, setView] = useState<View>("overview");
  const [access, setAccess] = useState<ApiPlatformAccess | null>(null);
  const [users, setUsers] = useState<ApiPlatformUser[]>([]);
  const [organizations, setOrganizations] = useState<ApiPlatformOrganization[]>([]);
  const [security, setSecurity] = useState<ApiPlatformSecuritySummary | null>(null);
  const [audit, setAudit] = useState<ApiPlatformAuditEvent[]>([]);
  const [totalUsers, setTotalUsers] = useState(0);
  const [totalOrganizations, setTotalOrganizations] = useState(0);
  const [userOffset, setUserOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search.trim());
  const [status, setStatus] = useState<PlatformAccountState | "">("");
  const [selected, setSelected] = useState<ApiPlatformUser | null>(null);
  const [reason, setReason] = useState("");
  const [suspendUntil, setSuspendUntil] = useState("");
  const [deleteConfirmation, setDeleteConfirmation] = useState("");
  const [pending, setPending] = useState<StagedAction[]>([]);
  const [reauthPassword, setReauthPassword] = useState("");
  const [reauthTotp, setReauthTotp] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const verified = await apiClient.getPlatformAccess();
      setAccess(verified);
      const [userResult, organizationResult, securityResult, auditResult] = await Promise.all([
        apiClient.getPlatformUsers({
          q: deferredSearch || undefined,
          status: status || undefined,
          limit: USER_PAGE_SIZE,
          offset: userOffset,
        }),
        apiClient.getPlatformOrganizations(),
        apiClient.getPlatformSecurity(),
        apiClient.getPlatformAudit(),
      ]);
      setUsers(userResult.items);
      setTotalUsers(userResult.total);
      setOrganizations(organizationResult.items);
      setTotalOrganizations(organizationResult.total);
      setSecurity(securityResult);
      setAudit(auditResult);
      setSelected((current) =>
        current ? userResult.items.find((item) => item.id === current.id) ?? null : null,
      );
    } catch (requestError) {
      setError(message(requestError));
    } finally {
      setLoading(false);
    }
  }, [deferredSearch, status, userOffset]);

  useEffect(() => {
    void load();
  }, [load]);

  const pendingSummary = useMemo(() => {
    const counts = new Map<PlatformActionType, number>();
    for (const item of pending) counts.set(item.action, (counts.get(item.action) ?? 0) + 1);
    return [...counts.entries()];
  }, [pending]);

  function stage(action: PlatformActionType, organizationId?: string) {
    if (!selected) return;
    const needsReason = action === "SUSPEND_USER" || HIGH_RISK.has(action);
    if (needsReason && reason.trim().length < 3) {
      setError("Pro tuto akci uveďte konkrétní důvod (alespoň 3 znaky).");
      return;
    }
    if (action === "REQUEST_DELETION" && deleteConfirmation !== selected.email) {
      setError("Pro žádost o výmaz přesně opište e-mail cílového účtu.");
      return;
    }
    const id = `${action}:${selected.id}:${organizationId ?? "global"}`;
    if (pending.some((item) => item.id === id)) {
      setError("Stejná změna už čeká na použití.");
      return;
    }
    const item: StagedAction = {
      id,
      action,
      target_user_id: selected.id,
      targetLabel: selected.display_name,
      targetEmail: selected.email,
      ...(organizationId ? { organization_id: organizationId } : {}),
      ...(reason.trim() ? { reason: reason.trim() } : {}),
      ...(action === "SUSPEND_USER" && suspendUntil
        ? { suspended_until: new Date(suspendUntil).toISOString() }
        : {}),
      ...(action === "REQUEST_DELETION" ? { confirmation: selected.email } : {}),
    };
    setPending((current) => [...current, item]);
    setReason("");
    setSuspendUntil("");
    setDeleteConfirmation("");
    setError(null);
    setAnnouncement(`${ACTION_LABELS[action]} byla přidána do čekajících změn.`);
  }

  async function applyChanges(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!pending.length) return;
    setBusy(true);
    setError(null);
    try {
      const needsElevation = pending.some((item) => HIGH_RISK.has(item.action));
      if (needsElevation && !access?.elevated) {
        if (!reauthPassword) {
          setError("Vysoce rizikové změny vyžadují nové ověření současným heslem.");
          return;
        }
        const elevatedAccess = await apiClient.elevatePlatformSession({
          current_password: reauthPassword,
          ...(access?.mfa_status === "ENABLED" ? { totp_code: reauthTotp } : {}),
        });
        setAccess(elevatedAccess);
      }
      const result = await apiClient.applyPlatformActions(
        pending.map((item) => ({
          action: item.action,
          target_user_id: item.target_user_id,
          ...(item.organization_id ? { organization_id: item.organization_id } : {}),
          ...(item.reason ? { reason: item.reason } : {}),
          ...(item.suspended_until ? { suspended_until: item.suspended_until } : {}),
          ...(item.confirmation ? { confirmation: item.confirmation } : {}),
        })),
      );
      setPending([]);
      setReauthPassword("");
      setReauthTotp("");
      setAnnouncement(
        `Použito změn: ${result.applied_count}. Odvoláno sessions: ${result.revoked_session_count}.`,
      );
      setSelected(null);
      await load();
    } catch (requestError) {
      setError(message(requestError));
    } finally {
      setBusy(false);
    }
  }

  if (loading && !access) {
    return <div className="container-wide py-10"><SkeletonCard lines={6} /><div className="mt-6"><SkeletonCard lines={8} /></div></div>;
  }

  if (!access) {
    return (
      <div className="container-page py-16">
        <ErrorState
          title="Platform Control není dostupný"
          description={error ?? "Vyžaduje samostatné platformové oprávnění."}
          onRetry={() => void load()}
        />
        <Link href="/learn" className={buttonStyles({ variant: "secondary", className: "mt-4" })}>Zpět do aplikace</Link>
      </div>
    );
  }

  return (
    <div className="min-h-[calc(100dvh-var(--header-height))] bg-ink-900 text-white">
      <div className="container-wide py-6 md:py-8">
        <header className="border-b border-white/15 pb-6">
          <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
            <div>
              <p className="text-caption font-bold tracking-[0.18em] text-accent-200">PLATFORM CONTROL</p>
              <h1 className="mt-3 text-h1 font-semibold">Řízení platformy Vepna</h1>
              <p className="mt-2 max-w-2xl text-body-sm text-white/65">Interní provozní rozhraní. Každé oprávnění se ověřuje na serveru; změny se provedou až po výslovném použití dávky.</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={access.elevated ? "success" : "neutral"}>{access.elevated ? `Zvýšené oprávnění do ${formatTime(access.elevated_until)}` : "Standardní operátorská session"}</Badge>
              <Link href="/learn" className={buttonStyles({ variant: "secondary" })}>Opustit konzoli</Link>
            </div>
          </div>
          <nav aria-label="Sekce Platform Control" className="mt-6 overflow-x-auto">
            <div role="tablist" className="flex min-w-max gap-1">
              {VIEWS.map((item) => (
                <button
                  key={item.id}
                  role="tab"
                  aria-selected={view === item.id}
                  className={`min-h-11 rounded-sm px-3 text-body-sm font-medium transition-colors ${view === item.id ? "bg-white text-ink-900" : "text-white/70 hover:bg-white/10 hover:text-white"}`}
                  onClick={() => setView(item.id)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </nav>
        </header>

        <p aria-live="polite" className="sr-only">{announcement}</p>
        {announcement ? <div role="status" className="mt-5 rounded-sm border border-success/50 bg-success-text/35 px-4 py-3 text-body-sm">{announcement}</div> : null}
        {error ? <div role="alert" className="mt-5 rounded-sm border border-danger bg-danger-text/35 px-4 py-3 text-body-sm">{error}</div> : null}

        <div className="py-6 md:py-8">
          {view === "overview" ? (
            <section aria-labelledby="overview-title">
              <h2 id="overview-title" className="text-h2 font-semibold">Provozní přehled</h2>
              <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <ControlMetric label="Uživatelé" value={totalUsers} detail="Stránkovaný globální adresář" />
                <ControlMetric label="Organizace" value={totalOrganizations} detail="Skutečná tenant data" />
                <ControlMetric label="Omezené účty" value={Object.values(security?.restricted_accounts ?? {}).reduce((sum, value) => sum + value, 0)} detail="Pozastavené, blokované a deaktivované" />
                <ControlMetric label="Neúspěšná přihlášení / 24 h" value={security?.failed_logins_24h ?? 0} detail="Z tenant auditů" />
              </div>
              <div className="mt-6 grid gap-5 lg:grid-cols-[1.4fr_1fr]">
                <DarkPanel title="Bezpečnostní hranice">
                  <ul className="space-y-3 text-body-sm text-white/75">
                    <li>Platformový operátor je samostatný databázový grant, nikoli role školy.</li>
                    <li>Vysoce rizikové akce vyžadují znovuzadání hesla, a při zapnutém MFA také čerstvý TOTP kód.</li>
                    <li>Omezení účtu okamžitě odvolá aktivní sessions a platí při každém requestu.</li>
                    <li>Databázové RLS zůstává aktivní; platformové cesty jsou úzce omezené.</li>
                  </ul>
                </DarkPanel>
                <DarkPanel title="Známé hranice">
                  <dl className="space-y-4 text-body-sm">
                    <div><dt className="font-semibold text-warning-bg">PLATFORM MFA</dt><dd className="mt-1 text-white/65">{access.mfa_status === "ENABLED" ? "Zapnuté; zvýšení oprávnění vyžaduje TOTP nebo jednorázový recovery kód." : "Dostupné v samostatné sekci MFA."}</dd></div>
                    <div><dt className="font-semibold">Výmaz účtu</dt><dd className="mt-1 text-white/65">Pouze žádost DELETION_PENDING. Fyzické smazání není tlačítko v konzoli.</dd></div>
                    <div><dt className="font-semibold">Reset hesla</dt><dd className="mt-1 text-white/65">Operátor může pouze vynutit bezpečný recovery tok; nikdy negeneruje náhradní heslo.</dd></div>
                  </dl>
                </DarkPanel>
              </div>
            </section>
          ) : null}

          {view === "users" ? (
            <section aria-labelledby="users-title">
              <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
                <div><h2 id="users-title" className="text-h2 font-semibold">Uživatelé</h2><p className="mt-1 text-body-sm text-white/60">Maximálně 50 záznamů na stránku. Hesla ani tokeny se nikdy nezobrazují.</p></div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <TextField label="Hledat jméno nebo e-mail" value={search} onChange={(event) => { setSearch(event.target.value); setUserOffset(0); }} className="[&_label]:text-white/75" />
                  <label className="flex flex-col gap-2 text-body-sm font-medium text-white/75">Stav účtu<select value={status} onChange={(event) => { setStatus(event.target.value as PlatformAccountState | ""); setUserOffset(0); }} className="h-11 rounded-sm border border-white/20 bg-ink-900 px-3 text-white"><option value="">Všechny stavy</option>{Object.entries(STATE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
                </div>
              </div>
              <div className="mt-5 overflow-x-auto rounded-md border border-white/15">
                <table className="w-full min-w-[780px] text-left text-body-sm">
                  <thead className="bg-white/5 text-caption uppercase tracking-wide text-white/55"><tr><th className="px-4 py-3">Uživatel</th><th className="px-4 py-3">Stav</th><th className="px-4 py-3">Členství</th><th className="px-4 py-3">Sessions</th><th className="px-4 py-3 text-right">Akce</th></tr></thead>
                  <tbody className="divide-y divide-white/10">
                    {users.map((user) => <tr key={user.id} className="hover:bg-white/[0.04]"><td className="px-4 py-4"><p className="font-semibold">{user.display_name}</p><p className="mt-1 text-caption text-white/55">{user.email}</p></td><td className="px-4 py-4"><Badge tone={stateTone(user.state)}>{STATE_LABELS[user.state]}</Badge></td><td aria-label={`${user.memberships.length} členství`} className="px-4 py-4"><span aria-hidden="true" className="font-mono tnum">{user.memberships.length}</span></td><td className="px-4 py-4 font-mono tnum">{user.active_session_count}</td><td className="px-4 py-4 text-right"><Button size="sm" variant="secondary" onClick={() => setSelected(user)}>Řídit účet</Button></td></tr>)}
                  </tbody>
                </table>
                {!users.length ? <p className="px-4 py-10 text-center text-white/60">Žádný účet neodpovídá filtru.</p> : null}
              </div>
              <div className="mt-4 flex flex-col gap-3 text-body-sm text-white/60 sm:flex-row sm:items-center sm:justify-between"><p>Zobrazeno {totalUsers ? userOffset + 1 : 0}–{Math.min(userOffset + users.length, totalUsers)} z {totalUsers}</p><div className="flex gap-2"><Button variant="secondary" size="sm" disabled={userOffset === 0 || loading} onClick={() => setUserOffset((current) => Math.max(0, current - USER_PAGE_SIZE))}>Předchozí</Button><Button variant="secondary" size="sm" disabled={userOffset + users.length >= totalUsers || loading} onClick={() => setUserOffset((current) => current + USER_PAGE_SIZE)}>Další</Button></div></div>
              {selected ? <UserActionPanel user={selected} reason={reason} setReason={setReason} suspendUntil={suspendUntil} setSuspendUntil={setSuspendUntil} deleteConfirmation={deleteConfirmation} setDeleteConfirmation={setDeleteConfirmation} onStage={stage} onClose={() => setSelected(null)} /> : null}
            </section>
          ) : null}

          {view === "organizations" ? <OrganizationsView organizations={organizations} /> : null}
          {view === "security" ? <SecurityView security={security} /> : null}
          {view === "mfa" ? <PlatformMfaPanel access={access} onAccess={setAccess} /> : null}
          {view === "audit" ? <AuditView events={audit} /> : null}
        </div>
      </div>

      {pending.length ? (
        <form onSubmit={(event) => void applyChanges(event)} className="fixed inset-x-3 bottom-3 z-(--z-sticky) max-h-[70dvh] overflow-y-auto rounded-lg border border-line bg-surface p-4 text-ink-900 shadow-lg md:left-auto md:right-6 md:w-[30rem]">
          <div className="flex items-start justify-between gap-3"><div><p className="section-kicker">PENDING CHANGES</p><h2 className="mt-1 text-h3 font-semibold">{pending.length} čekajících změn</h2></div><Button type="button" size="sm" variant="ghost" onClick={() => setPending([])}>Vyprázdnit</Button></div>
          <ul className="mt-3 space-y-2 text-body-sm">{pendingSummary.map(([action, count]) => <li key={action} className="flex justify-between"><span>{ACTION_LABELS[action]}</span><span className="font-mono tnum">{count}</span></li>)}</ul>
          <ul className="mt-4 max-h-36 space-y-2 overflow-y-auto border-y border-line py-3">{pending.map((item) => <li key={item.id} className="flex items-center justify-between gap-3 text-caption"><span className="min-w-0 truncate"><strong>{item.targetLabel}</strong> · {ACTION_LABELS[item.action]}</span><button type="button" className="min-h-11 shrink-0 px-2 text-danger underline" onClick={() => setPending((current) => current.filter((candidate) => candidate.id !== item.id))}>Odebrat</button></li>)}</ul>
          {pending.some((item) => HIGH_RISK.has(item.action)) && !access.elevated ? <><TextField label="Současné heslo pro zvýšené oprávnění" type="password" autoComplete="current-password" value={reauthPassword} onChange={(event) => setReauthPassword(event.target.value)} className="mt-4" required />{access.mfa_status === "ENABLED" ? <TextField label="TOTP kód" inputMode="numeric" autoComplete="one-time-code" minLength={6} maxLength={6} value={reauthTotp} onChange={(event) => setReauthTotp(event.target.value)} className="mt-3" required /> : null}</> : null}
          <p className="mt-4 text-caption text-ink-600">Server znovu ověří oprávnění i každý cíl. Pokud jediná položka selže, transakce neprovede nic.</p>
          <Button type="submit" variant={pending.some((item) => HIGH_RISK.has(item.action)) ? "danger" : "dark"} loading={busy} className="mt-4 w-full">Použít změny</Button>
        </form>
      ) : null}
    </div>
  );
}

function ControlMetric({ label, value, detail }: { label: string; value: number; detail: string }) {
  return <div className="rounded-md border border-white/15 bg-white/[0.04] p-5"><p className="text-caption uppercase tracking-wide text-white/50">{label}</p><p className="mt-3 font-mono text-h1 font-semibold tnum">{value}</p><p className="mt-2 text-caption text-white/50">{detail}</p></div>;
}

function DarkPanel({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="rounded-md border border-white/15 bg-white/[0.04] p-5"><h3 className="text-h3 font-semibold">{title}</h3><div className="mt-4">{children}</div></section>;
}

function UserActionPanel({ user, reason, setReason, suspendUntil, setSuspendUntil, deleteConfirmation, setDeleteConfirmation, onStage, onClose }: { user: ApiPlatformUser; reason: string; setReason: (value: string) => void; suspendUntil: string; setSuspendUntil: (value: string) => void; deleteConfirmation: string; setDeleteConfirmation: (value: string) => void; onStage: (action: PlatformActionType, organizationId?: string) => void; onClose: () => void }) {
  return <aside aria-labelledby="account-actions-title" className="mt-5 rounded-md border border-white/20 bg-white/[0.05] p-5"><div className="flex items-start justify-between gap-4"><div><p className="text-caption text-white/55">PŘESNÝ CÍL</p><h3 id="account-actions-title" className="mt-1 text-h3 font-semibold">{user.display_name}</h3><p className="mt-1 font-mono text-caption text-white/60">{user.email} · {user.id}</p></div><Button variant="secondary" size="sm" onClick={onClose}>Zavřít</Button></div><div className="mt-5 grid gap-4 lg:grid-cols-2"><TextField label="Důvod administrativní akce" value={reason} maxLength={1000} onChange={(event) => setReason(event.target.value)} className="[&_label]:text-white/75" /><TextField label="Pozastavit do (volitelné)" type="datetime-local" value={suspendUntil} onChange={(event) => setSuspendUntil(event.target.value)} className="[&_label]:text-white/75" /></div><div className="mt-4 flex flex-wrap gap-2"><Button variant="secondary" onClick={() => onStage("REVOKE_SESSIONS")}>Odvolat sessions</Button><Button variant="secondary" disabled={user.must_change_password} onClick={() => onStage("REQUIRE_PASSWORD_RESET")}>{user.must_change_password ? "Změna hesla už vyžadována" : "Vyžádat změnu hesla"}</Button>{user.state === "ACTIVE" ? <Button variant="secondary" onClick={() => onStage("SUSPEND_USER")}>Pozastavit</Button> : <Button variant="secondary" onClick={() => onStage("REACTIVATE_USER")}>Reaktivovat</Button>}<Button variant="danger" onClick={() => onStage("BLOCK_USER")}>Blokovat</Button><Button variant="danger" onClick={() => onStage("DEACTIVATE_USER")}>Deaktivovat</Button></div>{user.memberships.length ? <div className="mt-5 border-t border-white/15 pt-4"><h4 className="font-semibold">Členství</h4><ul className="mt-2 space-y-2">{user.memberships.map((membership) => <li key={membership.organization_id} className="flex flex-col gap-2 rounded-sm bg-black/15 p-3 sm:flex-row sm:items-center sm:justify-between"><span className="text-body-sm">{membership.organization_name} · {membership.role} · {membership.active ? "aktivní" : "ukončené"}</span>{membership.active ? <Button size="sm" variant="danger" onClick={() => onStage("TERMINATE_MEMBERSHIP", membership.organization_id)}>Ukončit členství</Button> : null}</li>)}</ul></div> : null}<div className="mt-5 border-t border-danger/60 pt-4"><h4 className="font-semibold text-danger-bg">Žádost o výmaz — extrémní riziko</h4><p className="mt-1 text-caption text-white/60">Fyzická data se nemažou. Účet přejde do DELETION_PENDING a čeká na řízené právní/datové posouzení.</p><TextField label={`Pro potvrzení opište ${user.email}`} value={deleteConfirmation} onChange={(event) => setDeleteConfirmation(event.target.value)} className="mt-3 [&_label]:text-white/75" /><Button variant="danger" className="mt-3" onClick={() => onStage("REQUEST_DELETION")}>Přidat žádost o výmaz</Button></div></aside>;
}

function OrganizationsView({ organizations }: { organizations: ApiPlatformOrganization[] }) {
  return <section aria-labelledby="organizations-title"><h2 id="organizations-title" className="text-h2 font-semibold">Organizace</h2><div className="mt-5 overflow-x-auto rounded-md border border-white/15"><table className="w-full min-w-[700px] text-left text-body-sm"><thead className="bg-white/5 text-caption uppercase tracking-wide text-white/55"><tr><th className="px-4 py-3">Organizace</th><th className="px-4 py-3">Stav</th><th className="px-4 py-3">Členové</th><th className="px-4 py-3">Aktivní</th><th className="px-4 py-3">Třídy</th><th className="px-4 py-3">Vznik</th></tr></thead><tbody className="divide-y divide-white/10">{organizations.map((item) => <tr key={item.id}><td className="px-4 py-4"><p className="font-semibold">{item.name}</p><p className="mt-1 font-mono text-caption text-white/50">{item.slug}</p></td><td className="px-4 py-4">{item.status}</td><td className="px-4 py-4 font-mono tnum">{item.member_count}</td><td className="px-4 py-4 font-mono tnum">{item.active_member_count}</td><td className="px-4 py-4 font-mono tnum">{item.class_count}</td><td className="px-4 py-4">{formatTime(item.created_at)}</td></tr>)}</tbody></table></div></section>;
}

function SecurityView({ security }: { security: ApiPlatformSecuritySummary | null }) {
  return <section aria-labelledby="security-title"><h2 id="security-title" className="text-h2 font-semibold">Bezpečnost</h2><p className="mt-2 text-body-sm text-white/60">Pouze skutečné události a stavy, bez odhadovaných skóre hrozeb.</p><div className="mt-5 grid gap-4 md:grid-cols-3"><ControlMetric label="Neúspěšná přihlášení / 24 h" value={security?.failed_logins_24h ?? 0} detail="Tenant audit" /><ControlMetric label="Selhání platformových akcí / 24 h" value={security?.recent_platform_failures ?? 0} detail="Platform audit" /><ControlMetric label="Omezené účty" value={Object.values(security?.restricted_accounts ?? {}).reduce((sum, value) => sum + value, 0)} detail="Serverem vynucované stavy" /></div><DarkPanel title="Stavy účtů"><ul className="grid gap-3 text-body-sm sm:grid-cols-2 lg:grid-cols-4">{Object.entries(security?.restricted_accounts ?? {}).map(([state, count]) => <li key={state} className="flex justify-between border-b border-white/10 pb-2"><span>{STATE_LABELS[state as PlatformAccountState] ?? state}</span><strong className="font-mono tnum">{count}</strong></li>)}</ul></DarkPanel></section>;
}

function AuditView({ events }: { events: ApiPlatformAuditEvent[] }) {
  const [items, setItems] = useState(events);
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [target, setTarget] = useState("");
  const [organization, setOrganization] = useState("");
  const [success, setSuccess] = useState<"" | "true" | "false">("");
  const [createdAfter, setCreatedAfter] = useState("");
  const [createdBefore, setCreatedBefore] = useState("");
  const [filterBusy, setFilterBusy] = useState(false);
  const [filterError, setFilterError] = useState<string | null>(null);

  useEffect(() => setItems(events), [events]);

  async function filterAudit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFilterBusy(true);
    setFilterError(null);
    try {
      setItems(
        await apiClient.getPlatformAudit({
          action: action || undefined,
          actor_user_id: actor || undefined,
          target: target || undefined,
          organization_id: organization || undefined,
          success: success || undefined,
          created_after: createdAfter ? new Date(createdAfter).toISOString() : undefined,
          created_before: createdBefore ? new Date(createdBefore).toISOString() : undefined,
          limit: 100,
        }),
      );
    } catch (requestError) {
      setFilterError(message(requestError));
    } finally {
      setFilterBusy(false);
    }
  }

  return (
    <section aria-labelledby="audit-title">
      <h2 id="audit-title" className="text-h2 font-semibold">Platformový audit</h2>
      <p className="mt-2 text-body-sm text-white/60">Append-only záznam přístupů, zvýšení oprávnění a změn. Citlivé hodnoty nejsou ukládány.</p>
      <form onSubmit={(event) => void filterAudit(event)} className="mt-5 grid gap-3 rounded-md border border-white/15 bg-white/[0.03] p-4 sm:grid-cols-2 xl:grid-cols-4">
        <TextField label="Akce" value={action} maxLength={120} onChange={(event) => setAction(event.target.value)} className="[&_label]:text-white/75" />
        <TextField label="ID aktéra" value={actor} onChange={(event) => setActor(event.target.value)} className="[&_label]:text-white/75" />
        <TextField label="ID cíle" value={target} maxLength={120} onChange={(event) => setTarget(event.target.value)} className="[&_label]:text-white/75" />
        <TextField label="ID organizace" value={organization} onChange={(event) => setOrganization(event.target.value)} className="[&_label]:text-white/75" />
        <TextField label="Od" type="datetime-local" value={createdAfter} onChange={(event) => setCreatedAfter(event.target.value)} className="[&_label]:text-white/75" />
        <TextField label="Do" type="datetime-local" value={createdBefore} onChange={(event) => setCreatedBefore(event.target.value)} className="[&_label]:text-white/75" />
        <label className="flex flex-col gap-2 text-body-sm font-medium text-white/75">Výsledek<select value={success} onChange={(event) => setSuccess(event.target.value as "" | "true" | "false")} className="h-11 rounded-sm border border-white/20 bg-ink-900 px-3 text-white"><option value="">Všechny</option><option value="true">Úspěch</option><option value="false">Selhání</option></select></label>
        <div className="flex items-end"><Button type="submit" variant="secondary" loading={filterBusy} className="w-full">Filtrovat audit</Button></div>
      </form>
      {filterError ? <p role="alert" className="mt-3 text-body-sm text-danger-bg">{filterError}</p> : null}
      <ol className="mt-5 space-y-2">{items.map((event) => <li key={event.id} className="grid gap-2 rounded-sm border border-white/10 bg-white/[0.03] p-4 text-body-sm md:grid-cols-[12rem_1fr_auto]"><time className="font-mono text-caption text-white/50">{formatTime(event.created_at)}</time><div><p className="font-semibold">{event.action}</p><p className="mt-1 font-mono text-caption text-white/50">{event.target_type} · {event.target_id ?? "bez cíle"}</p></div><Badge tone={event.success ? "success" : "danger"}>{event.success ? "Úspěch" : "Selhání"}</Badge></li>)}</ol>
      {!items.length ? <p className="mt-8 text-white/60">Audit neobsahuje žádné události odpovídající filtru.</p> : null}
    </section>
  );
}
