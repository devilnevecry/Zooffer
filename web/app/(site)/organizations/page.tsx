import type { Metadata } from "next";
import { CommunityDirectory } from "@/components/community-directory";

export const metadata: Metadata = {
  title: "Организации",
  description: "Приюты, питомники и другие организации, представленные на Zooffer.",
  alternates: { canonical: "/organizations" },
};

export default function DirectoryPage() {
  return (
    <CommunityDirectory
      title="Организации"
      lead="Приюты, питомники и другие организации, представленные на Zooffer."
      path="/organizations"
      sections={[
        {
          kind: "organizations",
          heading: "Каталог организаций",
          empty: "Пока нет опубликованных организаций",
        },
      ]}
      note="Отметка проверки не заменяет самостоятельную проверку условий содержания животных и документов."
    />
  );
}
