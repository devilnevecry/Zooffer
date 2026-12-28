import type { Metadata } from "next";
import { CommunityDirectory } from "@/components/community-directory";

export const metadata: Metadata = {
  title: "Маркет",
  description: "Каталог магазинов и товаров для питомцев на Zooffer.",
  alternates: { canonical: "/market" },
};
export default function MarketPage() {
  return (
    <CommunityDirectory
      title="Маркет"
      lead="Знакомьтесь с магазинами и товарами для питомцев."
      path="/market"
      sections={[
        { kind: "products", heading: "Товары", empty: "Пока нет товаров" },
        { kind: "shops", heading: "Магазины", empty: "Пока нет магазинов" },
      ]}
      note="Онлайн-покупки на этой странице пока недоступны. Наличие и цены могут меняться; уточняйте условия перед покупкой."
    />
  );
}
