import type { Metadata } from "next";
import { ActivationForm } from "@/components/auth/activation-form";

export const metadata: Metadata = { title: "Aktivace účtu | Vepna", referrer: "no-referrer" };

export default async function ActivatePage({
  searchParams,
}: {
  searchParams: Promise<{ org?: string; token?: string }>;
}) {
  const params = await searchParams;
  return <main className="container-page flex min-h-[70vh] items-center justify-center py-12"><div className="w-full max-w-lg"><ActivationForm organizationSlug={params.org ?? ""} token={params.token ?? ""} /></div></main>;
}
