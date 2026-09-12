import type { Metadata } from "next";
import { MemberManagement } from "@/components/admin/member-management";

export const metadata: Metadata = { title: "Členové školy | Vepna" };

export default function AdminPage() {
  return <MemberManagement />;
}
