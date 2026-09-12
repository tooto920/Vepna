"use client";

import { FormEvent, useEffect, useState } from "react";
import { ApiClientError, apiClient } from "@/lib/api-client";
import type {
  ApiPlatformAccess,
  ApiPlatformMfaEnrollment,
  ApiPlatformMfaStatus,
} from "@/lib/api-client";
import { Badge, Button, Card, TextField } from "@/components/ui";

function message(error: unknown): string {
  return error instanceof ApiClientError
    ? error.message
    : "Nastavení MFA se nepodařilo dokončit.";
}

function mfaProof(value: string): { totp_code: string } | { recovery_code: string } {
  const normalized = value.trim();
  return /^\d{6}$/.test(normalized)
    ? { totp_code: normalized }
    : { recovery_code: normalized };
}

export function PlatformMfaPanel({
  access,
  onAccess,
}: {
  access: ApiPlatformAccess;
  onAccess: (access: ApiPlatformAccess) => void;
}) {
  const [status, setStatus] = useState<ApiPlatformMfaStatus | null>(null);
  const [enrollment, setEnrollment] = useState<ApiPlatformMfaEnrollment | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [password, setPassword] = useState("");
  const [proof, setProof] = useState("");
  const [verificationCode, setVerificationCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [announcement, setAnnouncement] = useState("");

  useEffect(() => {
    void apiClient.getPlatformMfa().then(setStatus).catch((reason) => setError(message(reason)));
  }, []);

  async function elevate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const next = await apiClient.elevatePlatformSession({
        current_password: password,
        ...(access.mfa_status === "ENABLED" ? mfaProof(proof) : {}),
      });
      onAccess(next);
      setPassword("");
      setProof("");
      setAnnouncement("Totožnost byla znovu ověřena.");
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  async function startEnrollment() {
    setBusy(true);
    setError("");
    try {
      const next = await apiClient.startPlatformMfaEnrollment();
      setEnrollment(next);
      setStatus(next);
      setRecoveryCodes([]);
      setAnnouncement("Přidejte účet do autentizační aplikace a ověřte první kód.");
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  async function verifyEnrollment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const next = await apiClient.verifyPlatformMfaEnrollment(verificationCode);
      setStatus(next);
      setEnrollment(null);
      setVerificationCode("");
      setRecoveryCodes(next.recovery_codes);
      setAnnouncement("MFA je zapnuté. Recovery kódy se zobrazují právě jednou.");
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  function confirmRecoveryCodes() {
    setRecoveryCodes([]);
    onAccess({
      ...access,
      elevated: false,
      elevated_until: null,
      mfa_status: "ENABLED",
    });
  }

  async function regenerate() {
    setBusy(true);
    setError("");
    try {
      const next = await apiClient.regeneratePlatformRecoveryCodes();
      setRecoveryCodes(next.recovery_codes);
      setAnnouncement("Předchozí recovery kódy byly odvolány.");
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  async function disable() {
    setBusy(true);
    setError("");
    try {
      const next = await apiClient.disablePlatformMfa(mfaProof(proof));
      setStatus(next);
      setProof("");
      setRecoveryCodes([]);
      onAccess({ ...access, elevated: false, elevated_until: null, mfa_status: "DISABLED" });
      setAnnouncement("Platformové MFA bylo vypnuto a zvýšené oprávnění ukončeno.");
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="mfa-title" className="max-w-3xl">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id="mfa-title" className="text-h2 font-semibold">Platformové MFA</h2>
        <Badge tone={status?.status === "ENABLED" ? "success" : status?.status === "PENDING" ? "warning" : "neutral"}>
          {status?.status === "ENABLED" ? "Zapnuté" : status?.status === "PENDING" ? "Čeká na ověření" : "Vypnuté"}
        </Badge>
      </div>
      <p className="mt-3 text-body-sm text-white/65">
        TOTP chrání pouze nezávislé platformové operátory. Školní role touto cestou oprávnění nezískají.
      </p>
      {announcement ? <p role="status" className="mt-4 rounded-sm border border-success/50 bg-success-text/35 p-3 text-body-sm">{announcement}</p> : null}
      {error ? <p role="alert" className="mt-4 rounded-sm border border-danger bg-danger-text/35 p-3 text-body-sm">{error}</p> : null}

      {!access.primary_verified ? (
        <Card className="mt-5 text-ink-900">
          <h3 className="text-h3 font-semibold">Nejprve znovu ověřte totožnost</h3>
          <form onSubmit={(event) => void elevate(event)} className="mt-4 space-y-4">
            <TextField label="Současné heslo" type="password" autoComplete="current-password" value={password} required onChange={(event) => setPassword(event.target.value)} />
            {access.mfa_status === "ENABLED" ? <TextField label="TOTP nebo recovery kód" autoComplete="one-time-code" minLength={6} maxLength={20} value={proof} required onChange={(event) => setProof(event.target.value)} /> : null}
            <Button type="submit" loading={busy}>Ověřit</Button>
          </form>
        </Card>
      ) : null}

      {access.primary_verified && status?.status === "DISABLED" ? (
        <Card className="mt-5 text-ink-900">
          <h3 className="text-h3 font-semibold">Zapnout TOTP</h3>
          <p className="mt-2 text-body-sm text-ink-600">Tajný klíč se po dokončení enrollmentu už nezobrazí. Server ho ukládá šifrovaně.</p>
          <Button className="mt-4" loading={busy} onClick={() => void startEnrollment()}>Zahájit bezpečné nastavení</Button>
        </Card>
      ) : null}

      {access.primary_verified && status?.status === "PENDING" && enrollment ? (
        <Card className="mt-5 text-ink-900">
          <h3 className="text-h3 font-semibold">Přidejte Vepnu do autentizační aplikace</h3>
          <p className="mt-2 text-body-sm text-ink-600">Pokud nepoužíváte QR import, zadejte ručně tento jednorázově zobrazený klíč:</p>
          <code className="mt-3 block break-all rounded-sm bg-surface-muted p-3 font-mono text-body-sm" data-testid="mfa-secret">{enrollment.secret}</code>
          <details className="mt-3 text-body-sm"><summary className="cursor-pointer font-medium">Zobrazit QR-kompatibilní URI</summary><code className="mt-2 block break-all rounded-sm bg-surface-muted p-3 font-mono text-caption">{enrollment.provisioning_uri}</code></details>
          <form onSubmit={(event) => void verifyEnrollment(event)} className="mt-5 space-y-4">
            <TextField label="První šestimístný kód" inputMode="numeric" autoComplete="one-time-code" minLength={6} maxLength={6} value={verificationCode} required onChange={(event) => setVerificationCode(event.target.value)} />
            <Button type="submit" loading={busy}>Ověřit a zapnout MFA</Button>
          </form>
        </Card>
      ) : null}

      {recoveryCodes.length ? (
        <Card className="mt-5 border-warning bg-warning-bg text-ink-900">
          <h3 className="text-h3 font-semibold">Recovery kódy — uložte je nyní</h3>
          <p className="mt-2 text-body-sm text-warning-text">Každý kód lze použít jen jednou. Vepna je znovu nezobrazí ani neposílá e-mailem.</p>
          <ul className="mt-4 grid gap-2 sm:grid-cols-2" aria-label="Jednorázové recovery kódy">
            {recoveryCodes.map((code) => <li key={code}><code className="font-mono">{code}</code></li>)}
          </ul>
          <Button variant="secondary" className="mt-4" onClick={confirmRecoveryCodes}>Potvrzuji bezpečné uložení</Button>
        </Card>
      ) : null}

      {access.elevated && status?.status === "ENABLED" ? (
        <Card className="mt-5 text-ink-900">
          <h3 className="text-h3 font-semibold">Správa recovery</h3>
          <p className="mt-2 text-body-sm text-ink-600">Regenerace okamžitě zneplatní všechny předchozí recovery kódy.</p>
          <Button variant="secondary" className="mt-4" loading={busy} onClick={() => void regenerate()}>Vygenerovat nové recovery kódy</Button>
          <div className="mt-6 border-t border-danger/40 pt-5">
            <h4 className="font-semibold">Vypnout MFA</h4>
            <p className="mt-2 text-body-sm text-ink-600">Vyžaduje čerstvý TOTP kód, který ještě nebyl použit, nebo jeden recovery kód.</p>
            <TextField className="mt-3" label="TOTP nebo recovery kód pro vypnutí" autoComplete="one-time-code" minLength={6} maxLength={20} value={proof} onChange={(event) => setProof(event.target.value)} />
            <Button variant="danger" className="mt-3" disabled={proof.trim().length < 6} loading={busy} onClick={() => void disable()}>Vypnout MFA</Button>
          </div>
        </Card>
      ) : null}
    </section>
  );
}
