import type { Metadata } from "next";
import { SiteFooter } from "@/components/shell/site-footer";
import { SiteHeader } from "@/components/shell/site-header";
import "./globals.css";

const siteUrl = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: {
    default: "Vepna — vzdělávací platforma pro výuku programování",
    template: "%s · Vepna",
  },
  description:
    "Vepna je profesionální platforma pro výuku programování na českých školách: lekce a úlohy, AI tutor s nápovědami, materiály pro učitele a analýzy pro vedení školy.",
  applicationName: "Vepna",
  manifest: "/manifest.webmanifest",
  openGraph: {
    type: "website",
    locale: "cs_CZ",
    siteName: "Vepna",
    title: "Vepna — AI platforma pro moderní vzdělávání",
    description:
      "Soukromá AI a interaktivní výuka programování pro české školy.",
    images: [
      {
        url: "/opengraph-image.png",
        width: 1200,
        height: 630,
        alt: "Vepna — AI platforma pro moderní vzdělávání",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "Vepna — AI platforma pro moderní vzdělávání",
    description:
      "Soukromá AI a interaktivní výuka programování pro české školy.",
    images: ["/twitter-image.png"],
  },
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
