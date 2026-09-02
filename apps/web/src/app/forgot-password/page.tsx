import type { Metadata } from "next";
import { ForgotPasswordForm } from "@/components/auth/forgot-password-form";

export const metadata: Metadata = {
  title: "Obnova hesla | Vepna",
  description: "Bezpečná obnova přístupu k účtu Vepna.",
  referrer: "no-referrer",
};

export default function ForgotPasswordPage() {
  return (
    <main className="container-page flex min-h-[70vh] items-center justify-center py-12">
      <div className="w-full max-w-lg"><ForgotPasswordForm /></div>
    </main>
  );
}
