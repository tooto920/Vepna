"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { apiClient, ApiClientError } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/text-field";
import Link from "next/link";

export function LoginForm() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [organizationSlug, setOrganizationSlug] = useState("vepna-demo");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const actor = await apiClient.login({
        email: email.trim(),
        password,
        organization_slug: organizationSlug.trim().toLowerCase() || null,
      });
      router.push(actor.platform_operator && actor.role === null ? "/platform" : "/learn");
      router.refresh();
    } catch (requestError) {
      setError(
        requestError instanceof ApiClientError
          ? requestError.message
          : "Přihlášení se nepodařilo. Zkuste to znovu.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-5" noValidate>
      <TextField
        label="E-mail"
        type="email"
        autoComplete="username"
        value={email}
        onChange={(event) => setEmail(event.target.value)}
        required
        maxLength={320}
      />
      <div className="-mt-3 flex justify-end">
        <Link href="/forgot-password" className="inline-flex min-h-11 items-center text-body-sm font-medium text-accent-700 underline-offset-4 hover:underline">
          Zapomněli jste heslo?
        </Link>
      </div>
      <TextField
        label="Heslo"
        type="password"
        autoComplete="current-password"
        value={password}
        onChange={(event) => setPassword(event.target.value)}
        required
        maxLength={1024}
      />
      <TextField
        label="Identifikátor školy"
        hint="Pro lokální demo použijte vepna-demo; platformový operátor může pole ponechat prázdné."
        value={organizationSlug}
        onChange={(event) => setOrganizationSlug(event.target.value)}
        maxLength={80}
        pattern="[a-z0-9][a-z0-9-]*"
      />
      {error ? (
        <p role="alert" className="rounded-sm border border-danger-bg bg-danger-bg/40 p-3 text-body-sm text-danger">
          {error}
        </p>
      ) : null}
      <Button type="submit" loading={loading} className="w-full">
        Přihlásit se
      </Button>
    </form>
  );
}
