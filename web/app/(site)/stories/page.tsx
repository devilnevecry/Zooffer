import type { Metadata } from "next";
import { CommunityDirectory } from "@/components/community-directory";

export const metadata: Metadata = {
  title: "Истории",
  description: "Опыт владельцев питомцев, истории заботы и новые знакомства.",
  alternates: { canonical: "/stories" },
};

export default function DirectoryPage() {
  return (
    <CommunityDirectory
      title="Истории"
      lead="Опыт владельцев питомцев, истории заботы и новые знакомства."
      path="/stories"
      sections={[{ kind: "stories", heading: "Истории", empty: "Пока нет опубликованных историй" }]}
    />
  );
}
