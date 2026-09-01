import type { Metadata } from "next";
import { AccountSettings } from "@/components/account/account-settings";

export const metadata: Metadata = { title: "Můj účet | Vepna" };

export default function SettingsPage() {
  return <AccountSettings />;
}
