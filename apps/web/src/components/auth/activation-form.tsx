"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { Button, Card, TextField, buttonStyles } from "@/components/ui";
import { ApiClientError, apiClient } from "@/lib/api-client";

export function ActivationForm({ organizationSlug, token }: { organizationSlug: string; token: string }) {
  const [credentials, setCredentials] = useState({ organizationSlug, token });
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => {
    const fragment = new URLSearchParams(window.location.hash.slice(1));
    const fragmentOrg = fragment.get("org") ?? "";
    const fragmentToken = fragment.get("token") ?? "";
    if (fragmentOrg && fragmentToken) {
      setCredentials({ organizationSlug: fragmentOrg, token: fragmentToken });
    }
    if (window.location.hash || window.location.search) {
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (password !== confirmation) {
      setError("Hesla se neshodují.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await apiClient.activateMember({
        organization_slug: credentials.organizationSlug,
        token: credentials.token,
        password,
      });
      setDone(true);
    } catch (requestError) {
      setError(requestError instanceof ApiClientError ? requestError.message : "Aktivaci se nepodařilo dokončit.");
    } finally {
      setBusy(false);
    }
  }

  if (!credentials.organizationSlug || !credentials.token) {
    return <Card><h1 className="text-h2 font-semibold">Aktivační odkaz není úplný</h1><p className="mt-3 text-body text-ink-600">Požádejte správce školy o nový jednorázový odkaz.</p></Card>;
  }
  if (done) {
    return <Card><h1 className="text-h2 font-semibold">Účet je aktivní</h1><p className="mt-3 text-body text-ink-600">Nyní se můžete přihlásit svým e-mailem a novým heslem.</p><Link href="/login" className={buttonStyles({ className: "mt-5" })}>Přejít na přihlášení</Link></Card>;
  }
  return <Card><p className="section-kicker">Bezpečná aktivace</p><h1 className="mt-3 text-h2 font-semibold">Nastavte si heslo</h1><p className="mt-2 text-body-sm text-ink-600">Odkaz je jednorázový a časově omezený. Vepna heslo nikdy neposílá správci školy.</p>{error ? <p role="alert" className="mt-4 rounded-sm bg-danger-bg px-3 py-2 text-body-sm text-danger-text">{error}</p> : null}<form className="mt-5 space-y-4" onSubmit={(event) => void submit(event)}><TextField label="Nové heslo" type="password" minLength={12} maxLength={128} autoComplete="new-password" value={password} required onChange={(event) => setPassword(event.target.value)} /><TextField label="Nové heslo znovu" type="password" minLength={12} maxLength={128} autoComplete="new-password" value={confirmation} required onChange={(event) => setConfirmation(event.target.value)} /><Button type="submit" loading={busy}>Aktivovat účet</Button></form></Card>;
}
