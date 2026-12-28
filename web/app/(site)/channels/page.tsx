import type { Metadata } from "next";
import { CommunityDirectory } from "@/components/community-directory";

export const metadata: Metadata = {
  title: "Каналы",
  description: "Новости и публикации сообществ, приютов и других участников.",
  alternates: { canonical: "/channels" },
};

export default function DirectoryPage() {
  return (
    <CommunityDirectory
      title="Каналы"
      lead="Новости и публикации сообществ, приютов и других участников."
      path="/channels"
      sections={[{ kind: "channels", heading: "Каналы", empty: "Пока нет каналов" }]}
    />
  );
}
