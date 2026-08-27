import type { Metadata } from "next";
import { SiteFooter } from "@/components/shell/site-footer";
import { SiteHeader } from "@/components/shell/site-header";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Vepna — vzdělávací platforma pro výuku programování",
    template: "%s · Vepna",
  },
  description:
    "Vepna je profesionální platforma pro výuku programování na českých školách: lekce a úlohy, AI tutor s nápovědami, materiály pro učitele a analýzy pro vedení školy.",
  applicationName: "Vepna",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="cs">
      <body className="flex min-h-dvh flex-col">
        <a href="#obsah" className="skip-link">
          Přeskočit na obsah
        </a>
        <SiteHeader />
        <main id="obsah" tabIndex={-1} className="flex-1 outline-none">
          {children}
        </main>
        <SiteFooter />
      </body>
    </html>
  );
}
