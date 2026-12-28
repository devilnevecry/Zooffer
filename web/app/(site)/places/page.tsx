import type { Metadata } from "next";
import { CommunityDirectory } from "@/components/community-directory";

export const metadata: Metadata = {
  title: "Места для питомцев",
  description: "Площадки, клиники, кафе и полезные места для прогулок.",
  alternates: { canonical: "/places" },
};

export default function DirectoryPage() {
  return (
    <CommunityDirectory
      title="Места для питомцев"
      lead="Площадки, клиники, кафе и полезные места для прогулок."
      path="/places"
      sections={[
        { kind: "places", heading: "Каталог мест", empty: "Пока нет опубликованных мест" },
      ]}
      note="Перед посещением проверьте актуальные правила и условия доступа. Не делитесь точным местоположением дома."
    />
  );
}
