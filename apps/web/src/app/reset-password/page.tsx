import type { Metadata } from "next";
import { ResetPasswordForm } from "@/components/auth/reset-password-form";

export const metadata: Metadata = {
  title: "Nastavení nového hesla | Vepna",
  referrer: "no-referrer",
};

export default function ResetPasswordPage() {
  return (
    <main className="container-page flex min-h-[70vh] items-center justify-center py-12">
      <div className="w-full max-w-lg"><ResetPasswordForm /></div>
    </main>
  );
}
