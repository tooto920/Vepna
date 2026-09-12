"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { WorkspaceNav } from "@/components/shell/workspace-nav";
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  ErrorState,
  SkeletonCard,
  TextField,
  buttonStyles,
} from "@/components/ui";
import { ApiClientError, apiClient } from "@/lib/api-client";
import type { ApiAccount, ApiSession } from "@/lib/api-client";

function message(error: unknown): string {
  return error instanceof ApiClientError
    ? error.message
    : "Akci se nepodařilo dokončit. Zkuste to prosím znovu.";
}

export function AccountSettings() {
  const router = useRouter();
  const [account, setAccount] = useState<ApiAccount | null>(null);
  const [platformOperator, setPlatformOperator] = useState(false);
  const [sessions, setSessions] = useState<ApiSession[]>([]);
  const [displayName, setDisplayName] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const [confirmAll, setConfirmAll] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [actor, nextAccount, nextSessions] = await Promise.all([
        apiClient.getMe(),
        apiClient.getAccount(),
        apiClient.getSessions(),
      ]);
      setAccount(nextAccount);
      setPlatformOperator(actor.platform_operator);
      setDisplayName(nextAccount.display_name);
      setSessions(nextSessions);
    } catch (requestError) {
      setError(message(requestError));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.updateAccount(displayName);
      setAccount(updated);
      setAnnouncement("Profil byl uložen.");
    } catch (requestError) {
      setError(message(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function savePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (newPassword !== confirmPassword) {
      setError("Nová hesla se neshodují.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await apiClient.changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setAnnouncement(`Heslo bylo změněno. Odvoláno sessions: ${result.revoked_count}.`);
      setSessions(await apiClient.getSessions());
    } catch (requestError) {
      setError(message(requestError));
    } finally {
      setBusy(false);
    }
  }

  async function revokeSession(session: ApiSession) {
    setBusy(true);
    setError(null);
    try {
      await apiClient.revokeSession(session.id);
      if (session.current) {
        router.replace("/login?reason=session-revoked");
        router.refresh();
        return;
      }
      setAnnouncement("Session byla okamžitě odvolána.");
      setSessions(await apiClient.getSessions());
    } catch (requestError) {
      setError(message(requestError));
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <div className="container-page py-10"><SkeletonCard lines={5} /><div className="mt-6"><SkeletonCard lines={5} /></div></div>;
  }
  if (!account) {
    return <div className="container-page py-12"><ErrorState title="Nastavení se nepodařilo načíst" description={error ?? "Přihlášení chybí nebo vypršelo."} onRetry={() => void load()} /><Link href="/login" className={buttonStyles({ variant: "secondary", className: "mt-4" })}>Přihlásit se</Link></div>;
  }

  return (
    <div className="container-page py-8 md:py-12">
      <WorkspaceNav active="settings" role={account.role} platformOperator={platformOperator} />
      <header className="py-8"><p className="section-kicker">Osobní a bezpečnostní nastavení</p><h1 className="mt-3 text-h1 font-semibold">Můj účet</h1><p className="mt-2 text-body text-ink-600">{account.role ? "Role a členství spravuje škola; zde měníte pouze svůj profil, heslo a sessions." : "Zde bezpečně spravujete profil, heslo a platformové sessions nezávislého operátorského účtu."}</p></header>
      <p aria-live="polite" className="sr-only">{announcement}</p>
      {announcement ? <div role="status" className="mb-5 rounded-sm border border-success bg-success-bg px-4 py-3 text-success-text">{announcement}</div> : null}
      {error ? <div role="alert" className="mb-5 rounded-sm border border-danger bg-danger-bg px-4 py-3 text-danger-text">{error}</div> : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card><h2 className="text-h3 font-semibold">Profil</h2><p className="mt-2 text-body-sm text-ink-500">{account.email}</p><form className="mt-5 space-y-4" onSubmit={(event) => void saveProfile(event)}><TextField label="Zobrazované jméno" value={displayName} required maxLength={160} onChange={(event) => setDisplayName(event.target.value)} /><Button type="submit" loading={busy}>Uložit profil</Button></form></Card>
        <Card><h2 className="text-h3 font-semibold">Změna hesla</h2><p className="mt-2 text-body-sm text-ink-600">Po změně se všechna ostatní přihlášení automaticky odvolají.</p><form className="mt-5 space-y-4" onSubmit={(event) => void savePassword(event)}><TextField label="Současné heslo" type="password" autoComplete="current-password" value={currentPassword} required onChange={(event) => setCurrentPassword(event.target.value)} /><TextField label="Nové heslo" type="password" autoComplete="new-password" minLength={12} maxLength={128} hint="Alespoň 12 znaků." value={newPassword} required onChange={(event) => setNewPassword(event.target.value)} /><TextField label="Nové heslo znovu" type="password" autoComplete="new-password" minLength={12} maxLength={128} value={confirmPassword} required onChange={(event) => setConfirmPassword(event.target.value)} /><Button type="submit" loading={busy}>Změnit heslo</Button></form></Card>
      </div>

      <Card className="mt-6"><div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between"><div><h2 className="text-h3 font-semibold">Aktivní sessions</h2><p className="mt-2 text-body-sm text-ink-600">Tokeny ani jejich otisky se nikdy nezobrazují.</p></div><div className="flex flex-wrap gap-2"><Button type="button" variant="secondary" onClick={() => void (async () => { setBusy(true); try { const result = await apiClient.revokeOtherSessions(); setAnnouncement(`Ostatní sessions odvolány: ${result.revoked_count}.`); setSessions(await apiClient.getSessions()); } catch (requestError) { setError(message(requestError)); } finally { setBusy(false); } })()}>Odvolat ostatní</Button><Button type="button" variant="danger" onClick={() => setConfirmAll(true)}>Odhlásit všude</Button></div></div><ul className="mt-5 divide-y divide-line">{sessions.map((session) => <li key={session.id} className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between"><div><div className="flex items-center gap-2"><p className="font-medium">{session.user_agent || "Neznámé zařízení"}</p>{session.current ? <Badge tone="success">Tato session</Badge> : null}</div><p className="mt-1 text-caption text-ink-500">Naposledy aktivní {new Date(session.last_seen_at).toLocaleString("cs-CZ")} · vyprší {new Date(session.expires_at).toLocaleString("cs-CZ")}</p></div><Button type="button" size="sm" variant={session.current ? "danger" : "secondary"} disabled={busy} onClick={() => void revokeSession(session)}>{session.current ? "Odhlásit tuto session" : "Odvolat"}</Button></li>)}</ul></Card>

      <ConfirmDialog open={confirmAll} title="Odhlásit všechna zařízení?" description="Včetně této session. Budete se muset znovu přihlásit." confirmLabel="Odhlásit všude" danger busy={busy} onCancel={() => setConfirmAll(false)} onConfirm={() => void (async () => { setBusy(true); try { await apiClient.revokeAllSessions(); router.replace("/login?reason=all-sessions-revoked"); router.refresh(); } catch (requestError) { setError(message(requestError)); setConfirmAll(false); } finally { setBusy(false); } })()} />
    </div>
  );
}
