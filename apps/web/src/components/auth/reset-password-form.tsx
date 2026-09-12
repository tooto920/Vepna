"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Button, Card, TextField, buttonStyles } from "@/components/ui";

export function ResetPasswordForm() {
  const [credentials, setCredentials] = useState({ organizationSlug: "", token: "" });
  const [ready, setReady] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => {
    const fragment = new URLSearchParams(window.location.hash.slice(1));
    setCredentials({
      organizationSlug: fragment.get("org") ?? "",
      token: fragment.get("token") ?? "",
    });
    if (window.location.hash) window.history.replaceState({}, "", window.location.pathname);
    setReady(true);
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
      await apiClient.completePasswordReset({
        organization_slug: credentials.organizationSlug,
        token: credentials.token,
        password,
      });
      setDone(true);
    } catch (requestError) {
      setError(
        requestError instanceof ApiClientError
          ? requestError.message
          : "Heslo se nepodařilo změnit. Požádejte o nový odkaz.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (!ready) return <Card aria-busy="true"><p className="text-body-sm text-ink-600">Ověřujeme bezpečný odkaz…</p></Card>;
  if (!credentials.organizationSlug || !credentials.token) {
    return (
      <Card>
        <h1 className="text-h2 font-semibold">Odkaz není platný</h1>
        <p className="mt-3 text-body text-ink-600">Odkaz je neúplný, vypršel nebo už byl použit.</p>
        <Link href="/forgot-password" className={buttonStyles({ className: "mt-5" })}>Požádat o nový odkaz</Link>
      </Card>
    );
  }
  if (done) {
    return (
      <Card>
        <h1 className="text-h2 font-semibold">Heslo je změněné</h1>
        <p role="status" className="mt-3 text-body text-ink-600">Všechny předchozí relace byly ukončeny. Přihlaste se novým heslem.</p>
        <Link href="/login" className={buttonStyles({ className: "mt-5" })}>Přejít na přihlášení</Link>
      </Card>
    );
  }
  return (
    <Card>
      <p className="section-kicker">Bezpečná obnova</p>
      <h1 className="mt-3 text-h2 font-semibold">Nastavte nové heslo</h1>
      <p className="mt-3 text-body-sm text-ink-600">Použijte alespoň 12 znaků. Doporučujeme unikátní heslovou frázi, kterou nepoužíváte jinde.</p>
      {error ? <p role="alert" className="mt-4 rounded-sm bg-danger-bg p-3 text-body-sm text-danger-text">{error}</p> : null}
      <form className="mt-5 space-y-4" onSubmit={(event) => void submit(event)}>
        <TextField label="Nové heslo" type="password" minLength={12} maxLength={128} autoComplete="new-password" value={password} required onChange={(event) => setPassword(event.target.value)} />
        <TextField label="Nové heslo znovu" type="password" minLength={12} maxLength={128} autoComplete="new-password" value={confirmation} required onChange={(event) => setConfirmation(event.target.value)} />
        <Button type="submit" loading={busy} className="w-full">Změnit heslo</Button>
      </form>
    </Card>
  );
}
