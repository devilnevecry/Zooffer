import type { Metadata } from "next";
import { CommunityDirectory } from "@/components/community-directory";

export const metadata: Metadata = {
  title: "События",
  description: "Встречи, выставки и мероприятия для людей с питомцами.",
  alternates: { canonical: "/events" },
};

export default function DirectoryPage() {
  return (
    <CommunityDirectory
      title="События"
      lead="Встречи, выставки и мероприятия для людей с питомцами."
      path="/events"
      sections={[{ kind: "events", heading: "События", empty: "Пока нет событий" }]}
      note="Даты указаны по UTC. Перед визитом проверьте условия у организаторов."
    />
  );
}
