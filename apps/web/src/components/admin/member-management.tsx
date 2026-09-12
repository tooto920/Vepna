"use client";

import { FormEvent, useCallback, useDeferredValue, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { WorkspaceNav } from "@/components/shell/workspace-nav";
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Label,
  SkeletonCard,
  TextField,
  buttonStyles,
} from "@/components/ui";
import { ApiClientError, apiClient } from "@/lib/api-client";
import type {
  ApiAdminMember,
  ApiClass,
  ApiMemberStatus,
  ApiOrganization,
  ApiProvisionedMember,
} from "@/lib/api-client";

const PAGE_SIZE = 30;
const ROLE_LABELS = { STUDENT: "Student", TEACHER: "Učitel", SCHOOL_ADMIN: "Správce" } as const;
const STATUS_LABELS: Record<ApiMemberStatus, string> = {
  ACTIVE: "Aktivní",
  PROVISIONED: "Pozvánka připravena",
  INVITATION_SENT: "Pozvánka odeslána",
  INVITATION_EXPIRED: "Pozvánka vypršela",
  DEACTIVATED: "Deaktivovaný",
};

interface Confirmation {
  title: string;
  description: string;
  label: string;
  danger?: boolean;
  run: () => Promise<void>;
}

function errorMessage(error: unknown): string {
  return error instanceof ApiClientError
    ? error.message
    : "Akci se nepodařilo dokončit. Zkuste to prosím znovu.";
}

export function MemberManagement() {
  const router = useRouter();
  const [organization, setOrganization] = useState<ApiOrganization | null>(null);
  const [platformOperator, setPlatformOperator] = useState(false);
  const [members, setMembers] = useState<ApiAdminMember[]>([]);
  const [classes, setClasses] = useState<ApiClass[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search.trim());
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState<Set<string>>(() => new Set());
  const [classSelections, setClassSelections] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
  const [activation, setActivation] = useState<ApiProvisionedMember | null>(null);
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [newRole, setNewRole] = useState<"STUDENT" | "TEACHER">("STUDENT");

  const loadMembers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [actor, nextOrganization, nextClasses, result] = await Promise.all([
        apiClient.getMe(),
        apiClient.getOrganization(),
        apiClient.getClasses(),
        apiClient.getAdminMembers({
          q: deferredSearch || undefined,
          role: role ? (role as "STUDENT" | "TEACHER" | "SCHOOL_ADMIN") : undefined,
          status: status ? (status as ApiMemberStatus) : undefined,
          limit: PAGE_SIZE,
          offset,
        }),
      ]);
      if (actor.role !== "SCHOOL_ADMIN") {
        setError("Tuto část může otevřít pouze správce školy.");
        return;
      }
      setOrganization(nextOrganization);
      setPlatformOperator(actor.platform_operator);
      setClasses(nextClasses);
      setMembers(result.items);
      setTotal(result.total);
      setSelected(new Set());
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }, [deferredSearch, offset, role, status]);

  useEffect(() => {
    void loadMembers();
  }, [loadMembers]);

  async function mutate(action: () => Promise<void>, success: string) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setAnnouncement(success);
      await loadMembers();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
      setConfirmation(null);
    }
  }

  async function provision(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await apiClient.provisionMember({
        email,
        display_name: displayName,
        role: newRole,
      });
      setActivation(result.activation_token ? result : null);
      setAnnouncement(`Člen ${result.member.display_name} byl založen a pozvánka předána e-mailové službě.`);
      setEmail("");
      setDisplayName("");
      await loadMembers();
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setBusy(false);
    }
  }

  function confirmLifecycle(member: ApiAdminMember) {
    const deactivating = member.status !== "DEACTIVATED";
    setConfirmation({
      title: deactivating ? "Deaktivovat člena?" : "Reaktivovat člena?",
      description: deactivating
        ? "Přihlášení bude okamžitě zneplatněno a třídní přístupy odebrány. Historická data zůstanou zachována."
        : "Účet se znovu zpřístupní, ale třídní oprávnění se z bezpečnostních důvodů neobnoví automaticky.",
      label: deactivating ? "Deaktivovat" : "Reaktivovat",
      danger: deactivating,
      run: () =>
        mutate(
          async () => {
            if (deactivating) await apiClient.deactivateMember(member.user_id);
            else await apiClient.reactivateMember(member.user_id);
          },
          deactivating ? "Člen byl deaktivován." : "Člen byl reaktivován.",
        ),
    });
  }

  function confirmBulk(action: "DEACTIVATE" | "REACTIVATE") {
    const ids = [...selected];
    if (!ids.length) return;
    setConfirmation({
      title: action === "DEACTIVATE" ? "Deaktivovat vybrané členy?" : "Reaktivovat vybrané členy?",
      description: `Operace proběhne transakčně pro ${ids.length} vybraných členů. Při neplatném záznamu se neprovede nic.`,
      label: action === "DEACTIVATE" ? "Deaktivovat vybrané" : "Reaktivovat vybrané",
      danger: action === "DEACTIVATE",
      run: () =>
        mutate(
          () => apiClient.bulkMembers(action, ids).then(() => undefined),
          `Hromadná operace byla dokončena pro ${ids.length} členů.`,
        ),
    });
  }

  async function assignClass(member: ApiAdminMember) {
    const classId = classSelections[member.user_id];
    if (!classId || !["STUDENT", "TEACHER"].includes(member.role)) return;
    await mutate(
      () =>
        apiClient
          .bulkClassMembers(classId, {
            action: "ADD",
            role: member.role as "STUDENT" | "TEACHER",
            user_ids: [member.user_id],
          })
          .then(() => undefined),
      "Člen byl přiřazen ke třídě.",
    );
  }

  if (loading && !organization) {
    return (
      <div className="container-wide py-10">
        <SkeletonCard lines={4} />
        <div className="mt-6"><SkeletonCard lines={6} /></div>
      </div>
    );
  }

  if (error && !organization) {
    return (
      <div className="container-page py-12">
        <ErrorState title="Správu školy se nepodařilo otevřít" description={error} onRetry={() => void loadMembers()} />
        <Link href="/learn" className={buttonStyles({ variant: "secondary", className: "mt-4" })}>Zpět do výuky</Link>
      </div>
    );
  }

  const activationUrl = activation?.activation_token && organization
    ? `${typeof window === "undefined" ? "" : window.location.origin}/activate#org=${encodeURIComponent(organization.slug)}&token=${encodeURIComponent(activation.activation_token)}`
    : null;

  return (
    <div className="container-wide py-8 md:py-12">
      <WorkspaceNav active="admin" role="SCHOOL_ADMIN" platformOperator={platformOperator} />
      <header className="py-8">
        <p className="section-kicker">{organization?.name}</p>
        <h1 className="mt-3 text-h1 font-semibold text-ink-900">Členové školy</h1>
        <p className="mt-2 max-w-3xl text-body text-ink-600">Bezpečné zakládání účtů, role, třídní přístupy a okamžité odvolání sessions.</p>
      </header>

      <p aria-live="polite" className="sr-only">{announcement}</p>
      {announcement ? <div role="status" className="mb-5 rounded-sm border border-success bg-success-bg px-4 py-3 text-body-sm text-success-text">{announcement}</div> : null}
      {error ? <div role="alert" className="mb-5 rounded-sm border border-danger bg-danger-bg px-4 py-3 text-body-sm text-danger-text">{error}</div> : null}

      {activationUrl ? (
        <Card className="mb-6 border-warning bg-warning-bg">
          <h2 className="text-h3 font-semibold">Jednorázový aktivační odkaz</h2>
          <p className="mt-2 text-body-sm text-warning-text">Vývojový náhled je povolen konfigurací serveru. V produkci se raw token nikdy do této obrazovky neposílá.</p>
          <p className="mt-4 break-all rounded-sm bg-surface px-3 py-2 font-mono text-caption" data-testid="activation-url">{activationUrl}</p>
          <Button type="button" variant="secondary" className="mt-3" onClick={() => setActivation(null)}>Skrýt odkaz</Button>
        </Card>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[minmax(18rem,0.65fr)_minmax(0,1.35fr)]">
        <Card>
          <h2 className="text-h3 font-semibold">Založit člena</h2>
          <p className="mt-2 text-body-sm text-ink-600">Nový účet obdrží e-mailem krátkodobý jednorázový aktivační odkaz. Správce nikdy nevidí heslo ani produkční token.</p>
          <form className="mt-5 space-y-4" onSubmit={(event) => void provision(event)}>
            <TextField label="Jméno a příjmení" value={displayName} required maxLength={160} onChange={(event) => setDisplayName(event.target.value)} />
            <TextField label="E-mail" type="email" value={email} required maxLength={320} onChange={(event) => setEmail(event.target.value)} />
            <div>
              <Label htmlFor="provision-role">Role</Label>
              <select id="provision-role" className="mt-1 h-11 w-full rounded-sm border border-line-strong bg-surface px-3" value={newRole} onChange={(event) => setNewRole(event.target.value as "STUDENT" | "TEACHER")}>
                <option value="STUDENT">Student</option>
                <option value="TEACHER">Učitel</option>
              </select>
            </div>
            <Button type="submit" loading={busy}>Bezpečně založit účet</Button>
          </form>
        </Card>

        <Card>
          <h2 className="text-h3 font-semibold">Vyhledávání a filtry</h2>
          <div className="mt-4 grid gap-3 md:grid-cols-3">
            <TextField label="Jméno nebo e-mail" value={search} maxLength={100} onChange={(event) => { setSearch(event.target.value); setOffset(0); }} />
            <div><Label htmlFor="member-role">Role</Label><select id="member-role" className="mt-1 h-11 w-full rounded-sm border border-line-strong bg-surface px-3" value={role} onChange={(event) => { setRole(event.target.value); setOffset(0); }}><option value="">Všechny role</option><option value="STUDENT">Studenti</option><option value="TEACHER">Učitelé</option><option value="SCHOOL_ADMIN">Správci</option></select></div>
            <div><Label htmlFor="member-status">Stav</Label><select id="member-status" className="mt-1 h-11 w-full rounded-sm border border-line-strong bg-surface px-3" value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}><option value="">Všechny stavy</option><option value="ACTIVE">Aktivní</option><option value="PROVISIONED">Pozvánka připravena</option><option value="INVITATION_SENT">Pozvánka odeslána</option><option value="INVITATION_EXPIRED">Pozvánka vypršela</option><option value="DEACTIVATED">Deaktivovaní</option></select></div>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
            <span className="text-body-sm text-ink-600">Vybráno: {selected.size}</span>
            <Button type="button" size="sm" variant="danger" disabled={!selected.size} onClick={() => confirmBulk("DEACTIVATE")}>Deaktivovat</Button>
            <Button type="button" size="sm" variant="secondary" disabled={!selected.size} onClick={() => confirmBulk("REACTIVATE")}>Reaktivovat</Button>
          </div>
        </Card>
      </div>

      <section className="mt-6" aria-labelledby="member-list-title">
        <div className="flex items-end justify-between gap-4">
          <div><h2 id="member-list-title" className="text-h2 font-semibold">Seznam členů</h2><p className="mt-1 text-body-sm text-ink-500">{total} členů, nejvýše {PAGE_SIZE} na stránku</p></div>
        </div>
        {loading ? <div className="mt-4"><SkeletonCard lines={6} /></div> : members.length === 0 ? <div className="mt-4"><EmptyState title="Žádní členové neodpovídají filtrům" description="Upravte hledání nebo založte nového člena." /></div> : (
          <div className="mt-4 overflow-x-auto rounded-lg border border-line bg-surface">
            <table className="w-full min-w-[72rem] border-collapse text-left text-body-sm">
              <thead className="bg-surface-muted text-ink-600"><tr><th className="p-3"><span className="sr-only">Vybrat</span></th><th className="p-3">Člen</th><th className="p-3">Role a stav</th><th className="p-3">Třídy</th><th className="p-3">Sessions</th><th className="p-3">Akce</th></tr></thead>
              <tbody>
                {members.map((member) => {
                  const manageable = member.role === "STUDENT" || member.role === "TEACHER";
                  const assignedIds = new Set(member.classes.map((item) => item.id));
                  return <tr key={member.user_id} className="border-t border-line align-top">
                    <td className="p-3"><input type="checkbox" aria-label={`Vybrat ${member.display_name}`} disabled={!manageable} checked={selected.has(member.user_id)} onChange={(event) => setSelected((current) => { const next = new Set(current); if (event.target.checked) next.add(member.user_id); else next.delete(member.user_id); return next; })} /></td>
                    <td className="p-3"><p className="font-semibold text-ink-900">{member.display_name}</p><p className="mt-1 break-all text-caption text-ink-500">{member.email}</p></td>
                    <td className="p-3"><div className="flex flex-wrap gap-2"><Badge>{ROLE_LABELS[member.role as keyof typeof ROLE_LABELS] ?? member.role}</Badge><Badge tone={member.status === "ACTIVE" ? "success" : member.status === "DEACTIVATED" ? "danger" : "warning"}>{STATUS_LABELS[member.status]}</Badge></div>{manageable ? <select aria-label={`Role člena ${member.display_name}`} className="mt-3 h-11 rounded-sm border border-line-strong bg-surface px-2" value={member.role} disabled={busy} onChange={(event) => { const nextRole = event.target.value as "STUDENT" | "TEACHER"; setConfirmation({ title: "Změnit roli?", description: "Změna role zruší aktivní sessions a odebere dosavadní třídní vazby.", label: "Změnit roli", danger: true, run: () => mutate(() => apiClient.changeMemberRole(member.user_id, nextRole).then(() => undefined), "Role byla změněna.") }); }}><option value="STUDENT">Student</option><option value="TEACHER">Učitel</option></select> : null}</td>
                    <td className="p-3"><ul className="space-y-2">{member.classes.map((schoolClass) => <li key={`${schoolClass.assignment_type}-${schoolClass.id}`} className="flex items-center gap-2"><span>{schoolClass.name}</span><button type="button" className="text-caption font-medium text-danger-text underline" onClick={() => void mutate(() => (schoolClass.assignment_type === "STUDENT" ? apiClient.removeClassStudent(schoolClass.id, member.user_id) : apiClient.removeClassTeacher(schoolClass.id, member.user_id)), "Přiřazení ke třídě bylo odebráno.")}>Odebrat</button></li>)}</ul>{manageable && member.status === "ACTIVE" ? <div className="mt-3 flex gap-2"><select aria-label={`Třída pro ${member.display_name}`} className="h-11 min-w-36 rounded-sm border border-line-strong bg-surface px-2" value={classSelections[member.user_id] ?? ""} onChange={(event) => setClassSelections((current) => ({ ...current, [member.user_id]: event.target.value }))}><option value="">Vyberte třídu</option>{classes.filter((item) => !assignedIds.has(item.id)).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select><Button type="button" size="sm" variant="secondary" disabled={!classSelections[member.user_id]} onClick={() => void assignClass(member)}>Přiřadit</Button></div> : null}</td>
                    <td className="p-3"><p>{member.active_session_count} aktivních</p>{manageable && member.active_session_count > 0 ? <Button type="button" size="sm" variant="ghost" className="mt-2" onClick={() => setConfirmation({ title: "Odvolat sessions?", description: "Všechna aktivní přihlášení tohoto člena v aktuální škole přestanou okamžitě platit.", label: "Odvolat sessions", danger: true, run: () => mutate(() => apiClient.revokeMemberSessions(member.user_id).then(() => undefined), "Sessions byly odvolány.") })}>Odvolat</Button> : null}</td>
                    <td className="p-3"><div className="flex flex-col items-start gap-2">{manageable ? <Button type="button" size="sm" variant={member.status === "DEACTIVATED" ? "secondary" : "danger"} onClick={() => confirmLifecycle(member)}>{member.status === "DEACTIVATED" ? "Reaktivovat" : "Deaktivovat"}</Button> : <span className="text-caption text-ink-500">Správce je chráněn</span>}{manageable && member.status !== "ACTIVE" && member.status !== "DEACTIVATED" ? <><Button type="button" size="sm" variant="ghost" onClick={() => void mutate(async () => { const result = await apiClient.reissueMemberActivation(member.user_id); setActivation(result.activation_token ? result : null); }, "Pozvánka byla znovu odeslána a starší odkaz odvolán.")}>Znovu poslat pozvánku</Button><Button type="button" size="sm" variant="ghost" onClick={() => setConfirmation({ title: "Odvolat pozvánku?", description: "Aktuální aktivační odkaz přestane okamžitě platit.", label: "Odvolat pozvánku", danger: true, run: () => mutate(() => apiClient.revokeMemberActivation(member.user_id), "Pozvánka byla odvolána.") })}>Odvolat pozvánku</Button></> : null}</div></td>
                  </tr>;
                })}
              </tbody>
            </table>
          </div>
        )}
        <div className="mt-4 flex items-center justify-between gap-3"><Button type="button" variant="secondary" disabled={offset === 0 || loading} onClick={() => setOffset((current) => Math.max(0, current - PAGE_SIZE))}>Předchozí</Button><span className="text-caption text-ink-500">{total ? `${offset + 1}–${Math.min(offset + PAGE_SIZE, total)} z ${total}` : "0 členů"}</span><Button type="button" variant="secondary" disabled={offset + PAGE_SIZE >= total || loading} onClick={() => setOffset((current) => current + PAGE_SIZE)}>Další</Button></div>
      </section>

      <ConfirmDialog open={confirmation !== null} title={confirmation?.title ?? ""} description={confirmation?.description ?? ""} confirmLabel={confirmation?.label ?? "Potvrdit"} danger={confirmation?.danger} busy={busy} onCancel={() => setConfirmation(null)} onConfirm={() => { if (confirmation) void confirmation.run(); }} />
      <div className="mt-8"><Button type="button" variant="ghost" onClick={() => { router.push("/learn"); }}>Zpět do výuky</Button></div>
    </div>
  );
}
