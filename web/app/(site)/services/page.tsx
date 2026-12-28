import type { Metadata } from "next";
import { CommunityDirectory } from "@/components/community-directory";

export const metadata: Metadata = {
  title: "Услуги для питомцев",
  description: "Каталог специалистов по уходу, здоровью и воспитанию животных.",
  alternates: { canonical: "/services" },
};

export default function DirectoryPage() {
  return (
    <CommunityDirectory
      title="Услуги для питомцев"
      lead="Каталог специалистов по уходу, здоровью и воспитанию животных."
      path="/services"
      sections={[
        { kind: "services", heading: "Специалисты", empty: "Пока нет опубликованных профилей" },
      ]}
      note="Перед обращением уточните квалификацию специалиста, условия и итоговую стоимость."
    />
  );
}
