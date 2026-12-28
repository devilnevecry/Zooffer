import type { Metadata } from "next";
import { CommunityDirectory } from "@/components/community-directory";

export const metadata: Metadata = {
  title: "Потерянные питомцы",
  description: "Объявления о питомцах, которым нужна помощь в поиске дома.",
  alternates: { canonical: "/lost" },
};

export default function DirectoryPage() {
  return (
    <CommunityDirectory
      title="Потерянные питомцы"
      lead="Объявления о питомцах, которым нужна помощь в поиске дома."
      path="/lost"
      sections={[{ kind: "lost", heading: "Объявления", empty: "Пока нет объявлений" }]}
      note="Не публикуйте домашние адреса и личные контакты в открытых сообщениях. Если найденное животное ранено, обратитесь к ветеринарному специалисту."
    />
  );
}
