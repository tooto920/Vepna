import type { Metadata } from "next";
import { LearnView } from "@/components/learn/learn-view";

export const metadata: Metadata = {
  title: "Výuka",
  description: "Třídy, lekce, úlohy a odevzdání ve Vepně.",
};

export default function LearnPage() {
  return <LearnView />;
}
