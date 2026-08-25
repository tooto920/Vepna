import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { SiteFooter } from "@/components/shell/site-footer";
import { SiteHeader } from "@/components/shell/site-header";
import "./globals.css";

/**
 * Inter — SIL Open Font License 1.1, self-hosted by next/font (no runtime
 * request to Google). Variable weight axis; subsets cover Czech diacritics:
 * latin-ext provides ě š č ř ž ý á í é ú ů ť ď ň ó.
 */
const inter = Inter({
  subsets: ["latin", "latin-ext"],
  variable: "--font-inter",
  display: "swap",
});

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
    <html lang="cs" className={inter.variable}>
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
