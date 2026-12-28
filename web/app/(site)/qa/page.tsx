import type { Metadata } from "next";
import { CommunityDirectory } from "@/components/community-directory";

export const metadata: Metadata = {
  title: "Вопросы и ответы",
  description: "Вопросы сообщества об уходе, жизни и поведении питомцев.",
  alternates: { canonical: "/qa" },
};

export default function DirectoryPage() {
  return (
    <CommunityDirectory
      title="Вопросы и ответы"
      lead="Вопросы сообщества об уходе, жизни и поведении питомцев."
      path="/qa"
      sections={[{ kind: "qa", heading: "Вопросы", empty: "Пока нет вопросов" }]}
      note="Ответы в сообществе не заменяют профессиональную ветеринарную помощь."
    />
  );
}
