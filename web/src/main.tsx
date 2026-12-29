import { createRoot } from "react-dom/client";
import { useState } from "react";
import {
  ArrowRight,
  Home,
  Heart,
  Map,
  MessagesSquare,
  UserRound,
  Sun,
  Moon,
  ShieldCheck,
  MapPin,
  Bell,
  Navigation,
  HeartHandshake,
  ChevronRight,
  Settings2,
  UsersRound,
} from "lucide-react";
import {
  Brand,
  Art,
  en,
  t,
  id,
  path,
  useData,
  areas,
  local,
  type User,
} from "./shared";
import { Discover, Pets, Login, Settings } from "./account";
import { Community, Inbox, Staff, Notices } from "./community";
import "./kit.css";
import "./style.css";

const app =
  location.pathname.startsWith("/app/") || location.pathname === "/staff";
const feed = t("Главная", "Home"),
  discover = t("Подбор", "Discover"),
  safety = t("Безопасность", "Safety"),
  about = t("О проекте", "About"),
  privacy = t("Приватность", "Privacy"),
  city = t("Город пилота", "Pilot city");
const menu = [
  ["feed", Home, feed],
  ["discover", Heart, discover],
  ["map", Map, t("Карта", "Map")],
  ["inbox", MessagesSquare, t("Сообщения", "Inbox")],
  ["pets", UserRound, t("Профиль", "Profile")],
] as const;
const titles: Record<string, string> = {
  ...Object.fromEntries(menu.map(([k, , v]) => [k, v])),
  discover: t("Подбор пары", "Find a match"),
  pets: id ? t("Анкета питомца", "Pet profile") : t("Мои питомцы", "My pets"),
  onboarding: t("Начало", "Start"),
  plus: "Zooffer Plus",
  lost: t("Потеряшки", "Lost pets"),
  services: t("Услуги", "Services"),
  shelters: t("Приюты", "Shelters"),
  market: t("Каталог", "Catalogue"),
  walks: t("Прогулки", "Walks"),
  groups: t("Группы", "Groups"),
  posts: t("Публикация", "Post"),
  notifications: t("Уведомления", "Notifications"),
  settings: t("Настройки", "Settings"),
  matches: t("Разговор", "Conversation"),
  staff: t("Сотрудники", "Staff"),
};
const info: Record<string, string> = {
  "/about": about,
  "/privacy": privacy,
  "/safety": safety,
  "/cities/pilot": city,
};
const title = app ? titles[path] : info[location.pathname];
document.documentElement.lang = en ? "en" : "ru";
document.title = (title || t("Питомцы рядом", "Pets nearby")) + " · Zooffer";
const intro = document
  .querySelector('meta[name="description"]')
  ?.getAttribute("content");
const initial =
  localStorage.theme ||
  (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
document.documentElement.dataset.theme = initial;
function Tools() {
  const [dark, set] = useState(initial === "dark");
  return (
    <div className="tools">
      <button
        className="plain"
        onClick={() => {
          localStorage.lang = en ? "ru" : "en";
          const u = new URL(location.href);
          u.searchParams.set("lang", localStorage.lang);
          location.assign(u);
        }}
      >
        {en ? "RU" : "EN"}
      </button>
      <button
        className="plain"
        aria-label={t("Сменить тему", "Change theme")}
        onClick={() => {
          localStorage.theme = dark ? "light" : "dark";
          document.documentElement.dataset.theme = localStorage.theme;
          set(!dark);
        }}
      >
        {dark ? <Sun /> : <Moon />}
      </button>
    </div>
  );
}
function Header() {
  return (
    <header className="top">
      <Brand />
      <nav>
        <a href="/about">{about}</a>
        <a href="/safety">{safety}</a>
        <a href="/privacy">{privacy}</a>
      </nav>
      <Tools />
      {!app && (
        <a className="btn soft" href="/app/onboarding?login=1">
          {t("Войти", "Sign in")}
        </a>
      )}
    </header>
  );
}
function Landing() {
  const cards = [
    {
      Icon: HeartHandshake,
      title: t("Подбор пары", "Matching"),
      body: t(
        "Выберите цель знакомства. Для вязки нужны документы и допуск.",
        "Set a goal. Breeding requires evidence and eligibility.",
      ),
      link: "discover",
    },
    {
      Icon: Navigation,
      title: t("Прогулки рядом", "Walks nearby"),
      body: t(
        "Предложите встречу в парке или присоединитесь к соседям.",
        "Arrange a park meetup or join neighbours for a walk.",
      ),
      link: "walks",
    },
    {
      Icon: UsersRound,
      title: t("Помощь в поиске", "Lost pet network"),
      body: t(
        "Сообщите о пропаже в своём районе, не раскрывая адрес.",
        "Report a lost pet in your area without exposing your address.",
      ),
      link: "lost",
    },
  ];
  return (
    <>
      <main id="main" className="public">
        <section className="hero">
          <div>
            <span className="eyebrow">
              <MapPin size={17} />
              {t("Сообщество владельцев", "Pet owner community")}
            </span>
            <h1>
              {title || (
                <>
                  {t("Знакомства для", "Meet friends for")}
                  <br />
                  <span>{t("ваших питомцев", "your pets")}</span>
                </>
              )}
            </h1>
            <p>
              {title
                ? intro
                : t(
                    "Найдите компанию для прогулок, подберите пару для собаки или кошки и общайтесь с владельцами рядом.",
                    "Find walking companions and matches for your dog or cat. Get to know local pet owners.",
                  )}
            </p>
            <div className="row">
              <a className="btn" href="/app/onboarding">
                {t("Создать профиль", "Create profile")}
                <ArrowRight size={19} />
              </a>
              {!title && (
                <a href="/safety" className="btn plain">
                  {t("Как это работает", "How it works")}
                </a>
              )}
            </div>
          </div>
          <Art />
        </section>
        <section className="features">
          {cards.map(({ Icon, title, body, link }) => (
            <a className="panel stack" key={link} href={"/app/" + link}>
              <div className="row">
                <Icon />
                <ChevronRight />
              </div>
              <h2>{title}</h2>
              <p>{body}</p>
            </a>
          ))}
        </section>
      </main>
      <footer>
        <Brand />
        <a href="/cities/pilot">{city}</a>
        <a href="/safety">{safety}</a>
        <a href="/about">{about}</a>
        <a href="/privacy">{privacy}</a>
      </footer>
    </>
  );
}
function NavigationMenu() {
  return (
    <nav className="primary">
      {menu.map(([k, Icon, v]) => (
        <a
          key={k}
          aria-current={path === k ? "page" : undefined}
          href={"/app/" + k}
        >
          <Icon size={22} />
          {v}
        </a>
      ))}
    </nav>
  );
}
function Content({ user }: { user: User }) {
  switch (path) {
    case "pets":
      return <Pets />;
    case "discover":
      return <Discover />;
    case "settings":
    case "plus":
      return <Settings user={user} />;
    case "staff":
      return <Staff user={user} />;
    case "notifications":
      return <Notices />;
    case "inbox":
    case "matches":
      return <Inbox />;
    default:
      return <Community user={user} />;
  }
}
function Private() {
  const { data: user, waiting } = useData<User>("me");
  if (!user) return <main className="login">{waiting}</main>;
  return (
    <div className="shell">
      <aside className="rail">
        <Brand />
        <NavigationMenu />
        <a className="desk" href="/app/settings">
          <Settings2 size={20} />
          {titles.settings}
        </a>
        <div className="desk">
          <Tools />
        </div>
      </aside>
      <main className="stack" id="main">
        <div className="context row">
          <MapPin size={17} />
          {areas[user.area]}
          {local && " · " + t("Локально", "Local")}
          <a aria-label={titles.notifications} href="/app/notifications">
            <Bell size={21} />
          </a>
          <span className="compact">
            <Tools />
          </span>
        </div>
        <h1>{title}</h1>
        <Content user={user} />
      </main>
      <aside className="side stack">
        <section className="panel stack">
          <ShieldCheck />
          <h3>{t("Знакомьтесь бережно", "Meet safely")}</h3>
          <p>
            {t(
              "Держите адрес и телефон в секрете. Для первой встречи выбирайте людное место.",
              "Keep contact details private. Meet in a public place.",
            )}
          </p>
          <a href="/safety">{t("Правила безопасности", "Safety guidelines")}</a>
        </section>
        <a className="row panel link" href="/app/walks">
          {titles.walks}
          <ChevronRight />
        </a>
        <a className="row panel link" href="/app/groups">
          {titles.groups}
          <ChevronRight />
        </a>
        <a href="/privacy">{privacy}</a>
      </aside>
    </div>
  );
}
function App() {
  return (
    <>
      <a className="skip" href="#main">
        {t("К содержанию", "Skip to content")}
      </a>
      <button
        id="error"
        role="alert"
        className="panel"
        hidden
        onClick={(e) => (e.currentTarget.hidden = true)}
      />
      {!app || path === "onboarding" ? (
        <>
          <Header />
          {app ? <Login /> : <Landing />}
        </>
      ) : (
        <Private />
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
