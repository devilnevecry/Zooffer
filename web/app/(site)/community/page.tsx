import type { Metadata } from "next";
import Link from "next/link";
import {
  ArrowIcon,
  ChatIcon,
  DocumentIcon,
  LostIcon,
  PawIcon,
  PinIcon,
  ShelterIcon,
  VetIcon,
} from "@/components/icons";

export const metadata: Metadata = {
  title: "Сообщество",
  description: "Питомцы, владельцы, полезные места, события и услуги на Zooffer.",
  alternates: { canonical: "/community" },
};

const paths = [
  {
    href: "/lost",
    title: "Потерянные питомцы",
    description: "Объявления о поиске животных",
    icon: LostIcon,
  },
  {
    href: "/places",
    title: "Куда сходить",
    description: "Площадки и полезные места для питомцев",
    icon: PinIcon,
  },
  {
    href: "/services",
    title: "Специалисты",
    description: "Уход, здоровье и воспитание",
    icon: VetIcon,
  },
  { href: "/market", title: "Маркет", description: "Каталог товаров и магазинов", icon: PawIcon },
  {
    href: "/organizations",
    title: "Организации",
    description: "Приюты, питомники и другие участники",
    icon: ShelterIcon,
  },
  { href: "/events", title: "События", description: "Выставки, встречи и прогулки", icon: PinIcon },
  {
    href: "/stories",
    title: "Истории питомцев",
    description: "Опыт владельцев животных",
    icon: DocumentIcon,
  },
  { href: "/qa", title: "Вопросы", description: "Сообщество и забота о питомцах", icon: ChatIcon },
  { href: "/channels", title: "Каналы", description: "Сообщества и новости", icon: ChatIcon },
  { href: "/video", title: "Видео", description: "Каталог видеопубликаций", icon: DocumentIcon },
];

export default function CommunityPage() {
  return (
    <div className="page page-tight community-page">
      <div className="container">
        <div className="community-heading">
          <div>
            <span className="eyebrow">Zooffer · Сообщество</span>
            <h1>Хорошо, когда свои рядом.</h1>
            <p className="lead">
              Питомец — часть всей вашей жизни. Найдите полезные места, следите за новостями и
              узнавайте о тех, кому нужна помощь.
            </p>
          </div>
          <span className="community-mark" aria-hidden="true">
            <PawIcon width={82} height={82} />
          </span>
        </div>
        <section className="community-block" aria-labelledby="community-destinations">
          <div className="community-block-heading">
            <h2 id="community-destinations">Что сегодня нужно?</h2>
          </div>
          <ul className="community-links">
            {paths.map(({ href, title, description, icon: Icon }) => (
              <li key={href}>
                <Link href={href} className="community-destination">
                  <span className="community-destination-icon" aria-hidden="true">
                    <Icon width={25} height={25} />
                  </span>
                  <div>
                    <h3>{title}</h3>
                    <p>{description}</p>
                  </div>
                  <ArrowIcon width={19} height={19} aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <Link href="/search" className="btn btn-secondary">
          К объявлениям <ArrowIcon width={18} height={18} />
        </Link>
      </div>
    </div>
  );
}
