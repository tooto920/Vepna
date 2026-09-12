"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { ApiClientError, apiClient } from "@/lib/api-client";
import { Button, Card, TextField, buttonStyles } from "@/components/ui";

export function ForgotPasswordForm() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await apiClient.requestPasswordReset(email.trim());
      setMessage(result.message);
    } catch (requestError) {
      setError(
        requestError instanceof ApiClientError
          ? requestError.message
          : "Žádost se nepodařilo odeslat. Zkuste to později.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (message) {
    return (
      <Card>
        <p className="section-kicker">Obnova přístupu</p>
        <h1 className="mt-3 text-h2 font-semibold">Zkontrolujte e-mail</h1>
        <p role="status" className="mt-3 text-body text-ink-600">{message}</p>
        <p className="mt-3 text-body-sm text-ink-600">
          Stejnou odpověď zobrazujeme pro všechny adresy, abychom chránili soukromí účtů.
        </p>
        <Link href="/login" className={buttonStyles({ variant: "secondary", className: "mt-6" })}>
          Zpět na přihlášení
        </Link>
      </Card>
    );
  }

  return (
    <Card>
      <p className="section-kicker">Obnova přístupu</p>
      <h1 className="mt-3 text-h2 font-semibold">Zapomenuté heslo</h1>
      <p className="mt-3 text-body-sm text-ink-600">
        Zadejte e-mail účtu. Pokud je způsobilý, pošleme jednorázový časově omezený odkaz.
      </p>
      {error ? <p role="alert" className="mt-4 rounded-sm bg-danger-bg p-3 text-body-sm text-danger-text">{error}</p> : null}
      <form className="mt-5 space-y-4" onSubmit={(event) => void submit(event)} noValidate>
        <TextField
          label="E-mail"
          type="email"
          autoComplete="email"
          value={email}
          required
          maxLength={320}
          onChange={(event) => setEmail(event.target.value)}
        />
        <Button type="submit" loading={busy} className="w-full">Poslat bezpečný odkaz</Button>
      </form>
      <Link href="/login" className="mt-5 inline-flex min-h-11 items-center text-body-sm font-medium text-accent-700 underline-offset-4 hover:underline">
        Zpět na přihlášení
      </Link>
    </Card>
  );
}
