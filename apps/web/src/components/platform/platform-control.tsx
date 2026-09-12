"use client";

import { FormEvent, useCallback, useDeferredValue, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  browserSupportsWebAuthn,
  startAuthentication,
  startRegistration,
} from "@simplewebauthn/browser";
import type {
  PublicKeyCredentialCreationOptionsJSON,
  PublicKeyCredentialRequestOptionsJSON,
} from "@simplewebauthn/browser";
import { Badge, Button, ErrorState, SkeletonCard, TextField, buttonStyles } from "@/components/ui";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { PlatformMfaPanel } from "@/components/platform/platform-mfa-panel";
import type {
  ApiPlatformAccess,
  ApiPlatformAuditEvent,
  ApiPlatformCredential,
  ApiPlatformEmail,
  ApiPlatformInfrastructure,
  ApiPlatformOverview,
  ApiPlatformOrganization,
  ApiPlatformSecuritySummary,
  ApiPlatformSession,
  ApiPlatformUser,
  PlatformAccountState,
  PlatformActionType,
  PlatformPendingAction,
} from "@/lib/api-client";

type View =
  | "overview"
  | "users"
  | "organizations"
  | "ai"
  | "infrastructure"
  | "security"
  | "email"
  | "sessions"
  | "audit"
  | "devices"
  | "access";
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
  { id: "ai", label: "AI" },
  { id: "infrastructure", label: "Infrastruktura" },
  { id: "security", label: "Bezpečnost" },
  { id: "email", label: "E-mail" },
  { id: "sessions", label: "Sessions" },
  { id: "audit", label: "Audit" },
  { id: "devices", label: "Autorizovaná zařízení" },
  { id: "access", label: "Platform Access" },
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
  const [overview, setOverview] = useState<ApiPlatformOverview | null>(null);
  const [infrastructure, setInfrastructure] = useState<ApiPlatformInfrastructure | null>(null);
  const [emailStatus, setEmailStatus] = useState<ApiPlatformEmail | null>(null);
  const [sessions, setSessions] = useState<ApiPlatformSession[]>([]);
  const [credentials, setCredentials] = useState<ApiPlatformCredential[]>([]);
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

  const clearOperationalData = useCallback(() => {
    setUsers([]);
    setOrganizations([]);
    setSecurity(null);
    setAudit([]);
    setOverview(null);
    setInfrastructure(null);
    setEmailStatus(null);
    setSessions([]);
    setCredentials([]);
    setTotalUsers(0);
    setTotalOrganizations(0);
    setSelected(null);
    setPending([]);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const verified = await apiClient.getPlatformAccess();
      setAccess(verified);
      if (!verified.elevated) {
        clearOperationalData();
        return;
      }
      const [
        userResult,
        organizationResult,
        securityResult,
        auditResult,
        overviewResult,
        infrastructureResult,
        emailResult,
        sessionResult,
        credentialResult,
      ] = await Promise.all([
        apiClient.getPlatformUsers({
          q: deferredSearch || undefined,
          status: status || undefined,
          limit: USER_PAGE_SIZE,
          offset: userOffset,
        }),
        apiClient.getPlatformOrganizations(),
        apiClient.getPlatformSecurity(),
        apiClient.getPlatformAudit(),
        apiClient.getPlatformOverview(),
        apiClient.getPlatformInfrastructure(),
        apiClient.getPlatformEmail(),
        apiClient.getPlatformSessions(),
        apiClient.getPlatformCredentials(),
      ]);
      setUsers(userResult.items);
      setTotalUsers(userResult.total);
      setOrganizations(organizationResult.items);
      setTotalOrganizations(organizationResult.total);
      setSecurity(securityResult);
      setAudit(auditResult);
      setOverview(overviewResult);
      setInfrastructure(infrastructureResult);
      setEmailStatus(emailResult);
      setSessions(sessionResult.items);
      setCredentials(credentialResult);
      setSelected((current) =>
        current ? userResult.items.find((item) => item.id === current.id) ?? null : null,
      );
    } catch (requestError) {
      setError(message(requestError));
    } finally {
      setLoading(false);
    }
  }, [clearOperationalData, deferredSearch, status, userOffset]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!access?.elevated || !access.elevated_until) return;
    const remaining = new Date(access.elevated_until).getTime() - Date.now();
    const lock = () => {
      clearOperationalData();
      setAccess((current) =>
        current
          ? {
              ...current,
              elevated: false,
              elevated_until: null,
              primary_verified: false,
              primary_verified_until: null,
              device_authorized: false,
            }
          : current,
      );
      setError("Platnost přístupu do Operations HQ vypršela. Vault byl uzamčen.");
    };
    const delay = Number.isFinite(remaining)
      ? Math.min(Math.max(0, remaining), 2_147_483_647)
      : 0;
    const timer = window.setTimeout(lock, delay);
    return () => window.clearTimeout(timer);
  }, [access?.elevated, access?.elevated_until, clearOperationalData]);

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

  if (!access.elevated) {
    return (
      <PlatformLock
        access={access}
        error={error}
        onAccess={setAccess}
        onUnlocked={() => void load()}
      />
    );
  }

  return (
    <div className="min-h-[calc(100dvh-var(--header-height))] bg-ink-900 text-white">
      <div className="container-wide py-6 md:py-8">
        <header className="border-b border-white/15 pb-6">
          <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
            <div>
              <p className="text-caption font-bold tracking-[0.18em] text-accent-200">VE PNA OPERATIONS HQ</p>
              <h1 className="mt-3 text-h1 font-semibold">Provozní centrum Vepny</h1>
              <p className="mt-2 max-w-2xl text-body-sm text-white/65">Interní, minimálně privilegované rozhraní nad skutečnými provozními daty. Vzdělávací obsah ani soukromé AI konverzace nezobrazuje.</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="success">Vault odemčen do {formatTime(access.elevated_until)}</Badge>
              {access.development_access ? <Badge tone="warning">DEVELOPMENT ACCESS</Badge> : null}
              <Link href="/settings" className={buttonStyles({ variant: "secondary" })}>Opustit konzoli</Link>
            </div>
          </div>
          <nav aria-label="Sekce Operations HQ" className="mt-6 overflow-x-auto">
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
                <ControlMetric label="Uživatelé" value={overview?.total_users ?? totalUsers} detail="Serverový agregát" />
                <ControlMetric label="Aktivní organizace" value={overview?.active_organizations ?? totalOrganizations} detail={`z ${overview?.total_organizations ?? totalOrganizations} celkem`} />
                <ControlMetric label="Aktivní sessions" value={overview?.active_sessions ?? 0} detail="Neodvolané a neexpirované" />
                <ControlMetric label="Neúspěšná přihlášení / 24 h" value={overview?.failed_logins_24h ?? 0} detail="Z tenant auditů" />
              </div>
              <div className="mt-6 grid gap-5 lg:grid-cols-[1.4fr_1fr]">
                <DarkPanel title="Bezpečnostní hranice">
                  <ul className="space-y-3 text-body-sm text-white/75">
                    <li>Platformový operátor je samostatný databázový grant, nikoli role školy.</li>
                    <li>Vstup vyžaduje nezávisle heslo, TOTP a kryptografický WebAuthn důkaz.</li>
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
          {view === "ai" ? <AiView infrastructure={infrastructure} /> : null}
          {view === "infrastructure" ? <InfrastructureView infrastructure={infrastructure} /> : null}
          {view === "security" ? <SecurityView security={security} /> : null}
          {view === "email" ? <EmailView status={emailStatus} /> : null}
          {view === "sessions" ? <SessionsView sessions={sessions} /> : null}
          {view === "audit" ? <AuditView events={audit} /> : null}
          {view === "devices" ? <DevicesView credentials={credentials} onReload={() => void load()} /> : null}
          {view === "access" ? <PlatformMfaPanel access={access} onAccess={setAccess} /> : null}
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

function platformMfaProof(value: string): { totp_code: string } | { recovery_code: string } {
  const normalized = value.trim();
  return /^\d{6}$/.test(normalized)
    ? { totp_code: normalized }
    : { recovery_code: normalized };
}

function PlatformLock({
  access,
  error: initialError,
  onAccess,
  onUnlocked,
}: {
  access: ApiPlatformAccess;
  error: string | null;
  onAccess: (value: ApiPlatformAccess) => void;
  onUnlocked: () => void;
}) {
  const [password, setPassword] = useState("");
  const [mfaProof, setMfaProof] = useState("");
  const [deviceName, setDeviceName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(initialError ?? "");

  async function verifyPrimary(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await apiClient.elevatePlatformSession({
        current_password: password,
        ...(access.mfa_status === "ENABLED" ? platformMfaProof(mfaProof) : {}),
      });
      const next = await apiClient.getPlatformAccess();
      onAccess(next);
      setPassword("");
      setMfaProof("");
      if (next.elevated) onUnlocked();
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  async function proveDevice() {
    setBusy(true);
    setError("");
    try {
      if (!browserSupportsWebAuthn()) {
        throw new Error("Tento prohlížeč nepodporuje požadované WebAuthn ověření.");
      }
      if (access.credential_count === 0) {
        if (!access.bootstrap_eligible) {
          throw new Error("První zařízení musí nejprve povolit správce mimo webovou aplikaci.");
        }
        if (!deviceName.trim()) {
          throw new Error("Pojmenujte toto autorizované zařízení.");
        }
        const result = await apiClient.getPlatformRegistrationOptions();
        const credential = await startRegistration({
          optionsJSON: result.options as unknown as PublicKeyCredentialCreationOptionsJSON,
        });
        await apiClient.verifyPlatformRegistration(deviceName.trim(), credential);
      } else {
        const result = await apiClient.getPlatformAuthenticationOptions();
        const credential = await startAuthentication({
          optionsJSON: result.options as unknown as PublicKeyCredentialRequestOptionsJSON,
        });
        await apiClient.verifyPlatformAuthentication(credential);
      }
      onUnlocked();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "WebAuthn ověření se nezdařilo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-[calc(100dvh-var(--header-height))] bg-ink-900 text-white">
      <div className="container-page py-12 md:py-20">
        <p className="text-caption font-bold tracking-[0.18em] text-accent-200">
          VE PNA OPERATIONS HQ
        </p>
        <h1 className="mt-3 max-w-2xl text-h1 font-semibold">Platformový vault je uzamčený</h1>
        <p className="mt-4 max-w-2xl text-body text-white/65">
          Běžná session nestačí. Přístup vyžaduje čerstvé heslo, platformové MFA a
          kryptografický důkaz autorizovaným passkey. Provozní data se před dokončením
          tohoto řetězce nenačítají.
        </p>
        {access.development_access ? (
          <p role="status" className="mt-5 rounded-sm border border-warning/60 bg-warning-text/30 p-3 text-body-sm">
            DEVELOPMENT ACCESS je explicitně zapnutý. Nahrazuje pouze passkey důkaz a
            produkční konfigurace s tímto režimem odmítne nastartovat.
          </p>
        ) : null}
        {error ? (
          <p role="alert" className="mt-5 rounded-sm border border-danger bg-danger-text/35 p-3 text-body-sm">
            {error}
          </p>
        ) : null}

        {!access.primary_verified ? (
          <form onSubmit={(event) => void verifyPrimary(event)} className="mt-8 max-w-xl space-y-4 rounded-md border border-white/15 bg-white/[0.04] p-5">
            <h2 className="text-h3 font-semibold">1. Potvrďte primární identitu</h2>
            <TextField className="[&_label]:text-white/80" label="Současné heslo" type="password" autoComplete="current-password" value={password} required onChange={(event) => setPassword(event.target.value)} />
            {access.mfa_status === "ENABLED" ? (
              <TextField className="[&_label]:text-white/80" label="TOTP nebo recovery kód" autoComplete="one-time-code" minLength={6} maxLength={20} value={mfaProof} required onChange={(event) => setMfaProof(event.target.value)} />
            ) : null}
            <Button type="submit" loading={busy}>Ověřit heslo{access.mfa_status === "ENABLED" ? " a MFA" : ""}</Button>
          </form>
        ) : null}

        {access.primary_verified && access.mfa_status !== "ENABLED" ? (
          <div className="mt-8">
            <PlatformMfaPanel access={access} onAccess={onAccess} />
          </div>
        ) : null}

        {access.primary_verified && access.mfa_status === "ENABLED" && !access.development_access ? (
          <section aria-labelledby="device-proof-title" className="mt-8 max-w-xl rounded-md border border-white/15 bg-white/[0.04] p-5">
            <h2 id="device-proof-title" className="text-h3 font-semibold">
              2. Ověřte autorizované zařízení
            </h2>
            <p className="mt-2 text-body-sm text-white/65">
              Tento passkey autorizuje pouze vstup do Vepna Operations HQ. Soukromý klíč
              zůstává ve vašem autentizátoru.
            </p>
            {access.credential_count === 0 ? (
              <TextField className="mt-4 [&_label]:text-white/80" label="Název zařízení" hint="Např. Lukáš — pracovní notebook" value={deviceName} maxLength={100} required onChange={(event) => setDeviceName(event.target.value)} />
            ) : null}
            <Button className="mt-4" loading={busy} onClick={() => void proveDevice()}>
              {access.credential_count === 0 ? "Zaregistrovat první passkey" : "Odemknout pomocí passkey"}
            </Button>
            {access.credential_count === 0 && !access.bootstrap_eligible ? (
              <p className="mt-3 text-caption text-warning-bg">
                Bootstrap není autorizován. Použijte dokumentovaný jednorázový lokální postup.
              </p>
            ) : null}
          </section>
        ) : null}

        <Link href="/settings" className={buttonStyles({ variant: "secondary", className: "mt-8" })}>
          Zpět do aplikace
        </Link>
      </div>
    </main>
  );
}

function AiView({ infrastructure }: { infrastructure: ApiPlatformInfrastructure | null }) {
  const ai = infrastructure?.ai ?? {};
  return (
    <section aria-labelledby="ai-operations-title">
      <h2 id="ai-operations-title" className="text-h2 font-semibold">AI provoz</h2>
      <p className="mt-2 text-body-sm text-white/60">Pouze stav provideru a modelu. Prompty, odpovědi ani studentské konverzace se zde nezobrazují.</p>
      <div className="mt-5 grid gap-4 md:grid-cols-3">
        <ControlMetric label="Stav" value={String(ai.state ?? "NOT_AVAILABLE")} detail={String(ai.message ?? "Není ověřeno")} />
        <ControlMetric label="Provider" value={String(ai.provider ?? "NOT_CONFIGURED")} detail="Serverová konfigurace" />
        <ControlMetric label="Model" value={String(ai.model ?? "NOT_CONFIGURED")} detail={ai.model_available === true ? "Dostupný" : "Neověřený nebo nedostupný"} />
      </div>
    </section>
  );
}

function InfrastructureView({ infrastructure }: { infrastructure: ApiPlatformInfrastructure | null }) {
  const services = infrastructure
    ? [
        ["API", infrastructure.api],
        ["Web", infrastructure.web],
        ["PostgreSQL", infrastructure.database],
        ["Redis", infrastructure.redis],
        ["E-mail", infrastructure.email],
      ] as const
    : [];
  return (
    <section aria-labelledby="infra-title">
      <h2 id="infra-title" className="text-h2 font-semibold">Infrastruktura</h2>
      <p className="mt-2 text-body-sm text-white/60">Minimalizované aplikační health signály. Prohlížeč se nikdy nepřipojuje k databázi, Redis ani Docker socketu.</p>
      <dl className="mt-5 divide-y divide-white/10 rounded-md border border-white/15">
        {services.map(([name, state]) => (
          <div key={name} className="grid gap-1 p-4 sm:grid-cols-[10rem_10rem_1fr]">
            <dt className="font-semibold">{name}</dt><dd><Badge tone={state.state === "AVAILABLE" || state.state === "CONFIGURED" ? "success" : "neutral"}>{state.state}</Badge></dd><dd className="text-body-sm text-white/60">{state.detail}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function EmailView({ status }: { status: ApiPlatformEmail | null }) {
  return (
    <section aria-labelledby="email-title">
      <h2 id="email-title" className="text-h2 font-semibold">E-mail</h2>
      <p className="mt-2 text-body-sm text-white/60">Stav známý aplikaci; přijetí SMTP transportem není důkaz doručení do schránky.</p>
      <div className="mt-5 grid gap-4 sm:grid-cols-3">
        <ControlMetric label="Provider" value={status?.provider ?? "NOT_CONFIGURED"} detail={status?.environment_label ?? "NOT_AVAILABLE"} />
        <ControlMetric label="Přijato / 24 h" value={status?.accepted_attempts_24h ?? 0} detail="Aplikační pokusy" />
        <ControlMetric label="Selhalo / 24 h" value={status?.failed_attempts_24h ?? 0} detail="Aplikační pokusy" />
      </div>
    </section>
  );
}

function SessionsView({ sessions }: { sessions: ApiPlatformSession[] }) {
  return (
    <section aria-labelledby="sessions-title">
      <h2 id="sessions-title" className="text-h2 font-semibold">Sessions</h2>
      <p className="mt-2 text-body-sm text-white/60">Bez tokenů, hashů a CSRF materiálu. Nejvýše 30 nejnovějších záznamů.</p>
      <div className="mt-5 overflow-x-auto rounded-md border border-white/15">
        <table className="w-full min-w-[760px] text-left text-body-sm">
          <thead className="bg-white/5 text-caption uppercase tracking-wide text-white/55"><tr><th className="px-4 py-3">Uživatel</th><th className="px-4 py-3">Kontext</th><th className="px-4 py-3">Naposledy</th><th className="px-4 py-3">Stav</th></tr></thead>
          <tbody className="divide-y divide-white/10">{sessions.map((session) => <tr key={session.id}><td className="px-4 py-4"><span className="font-medium">{session.user_email}</span>{session.current ? <span className="ml-2 text-caption">Tato session</span> : null}</td><td className="px-4 py-4">{session.organization_name ?? "Platform-only"}</td><td className="px-4 py-4">{formatTime(session.last_seen_at)}</td><td className="px-4 py-4"><Badge tone={session.revoked_at ? "danger" : "success"}>{session.revoked_at ? "Odvolaná" : "Aktivní"}</Badge></td></tr>)}</tbody>
        </table>
        {!sessions.length ? <p className="p-8 text-center text-white/60">Žádné sessions.</p> : null}
      </div>
    </section>
  );
}

function DevicesView({ credentials, onReload }: { credentials: ApiPlatformCredential[]; onReload: () => void }) {
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function addDevice() {
    setBusy(true); setError("");
    try {
      if (!browserSupportsWebAuthn()) throw new Error("WebAuthn není v tomto prohlížeči dostupné.");
      if (!newName.trim()) throw new Error("Pojmenujte nové zařízení.");
      const result = await apiClient.getPlatformRegistrationOptions();
      const credential = await startRegistration({ optionsJSON: result.options as unknown as PublicKeyCredentialCreationOptionsJSON });
      await apiClient.verifyPlatformRegistration(newName.trim(), credential);
      setNewName(""); onReload();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Registrace selhala."); }
    finally { setBusy(false); }
  }

  async function revokeOthers() {
    setBusy(true); setError("");
    try { await apiClient.revokeOtherPlatformCredentials(); onReload(); }
    catch (reason) { setError(message(reason)); }
    finally { setBusy(false); }
  }

  return (
    <section aria-labelledby="devices-title">
      <h2 id="devices-title" className="text-h2 font-semibold">Autorizovaná zařízení / passkeys</h2>
      <p className="mt-2 text-body-sm text-white/60">Soukromé klíče zařízení nikdy neopouštějí autentizátor. Odvolání současného passkey vault okamžitě uzamkne.</p>
      {error ? <p role="alert" className="mt-4 rounded-sm border border-danger p-3">{error}</p> : null}
      <div className="mt-5 max-w-xl rounded-md border border-white/15 p-4">
        <TextField className="[&_label]:text-white/80" label="Název nového passkey" value={newName} maxLength={100} onChange={(event) => setNewName(event.target.value)} />
        <Button className="mt-3" loading={busy} onClick={() => void addDevice()}>Přidat passkey</Button>
      </div>
      <ul className="mt-5 space-y-3">{credentials.map((credential) => <DeviceRow key={credential.id} credential={credential} busy={busy} setBusy={setBusy} onError={setError} onReload={onReload} />)}</ul>
      <Button className="mt-5" variant="danger" disabled={busy || credentials.filter((item) => !item.revoked_at).length < 2} onClick={() => void revokeOthers()}>Odvolat všechny ostatní passkeys</Button>
    </section>
  );
}

function DeviceRow({ credential, busy, setBusy, onError, onReload }: { credential: ApiPlatformCredential; busy: boolean; setBusy: (value: boolean) => void; onError: (value: string) => void; onReload: () => void }) {
  const [name, setName] = useState(credential.name);
  async function rename() { setBusy(true); onError(""); try { await apiClient.renamePlatformCredential(credential.id, name); onReload(); } catch (reason) { onError(message(reason)); } finally { setBusy(false); } }
  async function revoke() { setBusy(true); onError(""); try { await apiClient.revokePlatformCredential(credential.id); onReload(); } catch (reason) { onError(message(reason)); } finally { setBusy(false); } }
  return <li className="rounded-md border border-white/15 p-4"><div className="flex flex-col gap-3 lg:flex-row lg:items-end"><TextField className="flex-1 [&_label]:text-white/80" label={`Název passkey, vytvořen ${formatTime(credential.created_at)}`} value={name} maxLength={100} disabled={Boolean(credential.revoked_at)} onChange={(event) => setName(event.target.value)} /><div className="flex flex-wrap gap-2"><Button size="sm" variant="secondary" disabled={busy || Boolean(credential.revoked_at) || name.trim() === credential.name} onClick={() => void rename()}>Přejmenovat</Button><Button size="sm" variant="danger" disabled={busy || Boolean(credential.revoked_at)} onClick={() => void revoke()}>Odvolat</Button></div></div><p className="mt-2 text-caption text-white/55">{credential.current ? "Aktuální passkey · " : ""}{credential.device_type} · naposledy {formatTime(credential.last_used_at)} · {credential.revoked_at ? `odvolán ${formatTime(credential.revoked_at)}` : "aktivní"}</p></li>;
}

function ControlMetric({ label, value, detail }: { label: string; value: number | string; detail: string }) {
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
