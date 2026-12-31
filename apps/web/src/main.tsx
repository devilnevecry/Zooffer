import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import {
  Heart,
  House,
  LogOut,
  type LucideIcon,
  Mail,
  Map as MapIcon,
  MapPin,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Link,
  Navigate,
  NavLink,
  Outlet,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { SignIn } from "./auth";
import { api, cache, label, leave, loadSession, locale, type Model, t, take } from "./client";
import { Conversation, Inbox, Vault } from "./conversations";
import { Application, Directory, ListingDetail, paths } from "./directory";
import { Home, Notifications, PostForm, PostRoute } from "./feed";
import { Group, Groups, NewGroup } from "./groups";
import { Discovery } from "./introductions";
import { LocalCreate, LocalDetail, LocalList } from "./local";
import { PaymentHelp, Plus } from "./plus";
import { PetForm, PetRoute, Pets } from "./profiles";
import { RequestDetail, Requests } from "./requests";
import { Settings } from "./settings";
import { Staff } from "./staff";
import { connectTelegram } from "./telegram";
import { Empty, Failure, Loading, Logo, Scope, useAction, useApp } from "./ui";
import "./styles.css";

function Rail() {
  const { me, refData } = useApp();
  const action = useAction();
  const menu: [string, LucideIcon, string][] = [
    ["/app/feed", House, t("Главная", "Home")],
    ["/app/discover", Heart, t("Подбор", "Discover")],
    ["/app/map", MapIcon, t("Карта", "Map")],
    ["/app/inbox", Mail, t("Чаты", "Chats")],

    ["/app/settings", UserRound, t("Профиль", "Profile")],
  ];
  return (
    <>
      <a href="#main" className="skip">
        {t("К содержанию", "Skip to content")}
      </a>
      <div className="layout">
        <header className="rail">
          <Logo />
          <span className="location">
            <MapPin />
            {label(refData.cities.find((c) => c.id === me.city))}
          </span>
          <nav aria-label={t("Главное меню", "Main menu")}>
            {menu.map(([to, Icon, name]) => (
              <NavLink key={to} to={to}>
                <Icon />
                {name}
              </NavLink>
            ))}
          </nav>
          <div className="account-links">
            {me.role !== "owner" && (
              <Link to="/staff">
                <ShieldCheck />
                {t("Управление", "Staff")}
              </Link>
            )}
            <button
              type="button"
              className="plain"
              onClick={() =>
                void action.run(async () => {
                  await take(api.POST("/api/v1/logout"));
                  leave();
                })
              }
            >
              <LogOut />
              {t("Выйти", "Sign out")}
            </button>
            {action.feedback}
          </div>
        </header>
        <main className="stack" id="main" tabIndex={-1}>
          <Outlet />
        </main>
        <aside className="context stack">
          <section className="panel stack">
            <h2 className="row">
              <MapPin />
              {label(refData.districts.find((d) => d.id === me.district))}
            </h2>
            <p>
              {t(
                "Для встреч и уведомлений достаточно района. Координаты на сервер не передаются.",
                "Only a district is needed for walks and alerts. Coordinates stay on your device.",
              )}
            </p>
            <Link to="/app/settings">{t("Настроить уведомления", "Alert preferences")}</Link>
          </section>
          <a className="text-link" href={t("/safety", "/safety?lang=en")}>
            <ShieldCheck />
            {t("Безопасность", "Safety")}
          </a>
        </aside>
      </div>
    </>
  );
}

function App() {
  const session = useQuery({ queryKey: ["session"], queryFn: loadSession, refetchInterval: 60000 });
  const reference = useQuery({
    queryKey: ["reference"],
    queryFn: () => take(api.GET("/api/v1/reference")),
  });
  const location = useLocation();
  const navigate = useNavigate();
  const previous = useRef("");
  const me = session.data?.user;
  const inAuth = location.pathname === "/app/onboarding";
  const lang = new URLSearchParams(location.search).get("lang");
  useEffect(() => {
    if (location.key !== previous.current) {
      previous.current = location.key;
      document.querySelector<HTMLElement>("#main")?.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
    document.title = `${document.querySelector("h1")?.textContent ?? t("Питомцы", "Pets")} · Zooffer`;
    return connectTelegram(!inAuth, () => {
      if (window.history.state?.idx > 0) navigate(-1);
      else navigate("/app/pets");
    });
  }, [location.key, inAuth, navigate]);
  if (session.isError || reference.isError)
    return (
      <main className="standalone">
        <Failure error={session.error ?? reference.error} retry={() => window.location.reload()} />
      </main>
    );
  if (!reference.data || !session.data)
    return (
      <main className="standalone">
        <Loading />
      </main>
    );
  const refData: Model<"Reference"> = reference.data;
  if (lang === "en" || lang === "ru") document.documentElement.lang = lang;
  else if (me) document.documentElement.lang = me.locale;
  if (!me) {
    return inAuth ? (
      <SignIn refData={refData} />
    ) : (
      <Navigate to={`/app/onboarding?lang=${locale()}`} replace />
    );
  }
  return (
    <Scope value={{ me, refData }}>
      <Routes>
        <Route element={<Rail />}>
          <Route path="/app/discover" element={<Discovery />} />
          <Route path="/app/inbox" element={<Inbox />} />
          <Route path="/app/matches/:id" element={<Conversation />} />
          <Route path="/app/vault" element={<Vault />} />
          <Route path="/app/pets" element={<Pets />} />
          <Route path="/app/pets/new" element={<PetForm />} />
          <Route path="/app/pets/:id" element={<PetRoute />} />
          <Route path="/app/pets/:id/edit" element={<PetRoute edit />} />
          <Route path="/app/plus" element={<Plus />} />
          <Route path="/app/plus/help" element={<PaymentHelp />} />
          <Route path="/app/settings" element={<Settings />} />
          <Route path="/staff" element={<Staff />} />
          <Route path="/app/onboarding" element={<Navigate to="/app/feed" replace />} />
          <Route path="/app/feed" element={<Home />} />
          <Route path="/app/posts/new" element={<PostForm />} />
          <Route path="/app/posts/:id" element={<PostRoute />} />
          <Route path="/app/posts/:id/edit" element={<PostRoute edit />} />
          <Route path="/app/groups" element={<Groups />} />
          <Route path="/app/groups/new" element={<NewGroup />} />
          <Route path="/app/groups/:id" element={<Group />} />
          <Route path="/app/requests" element={<Requests />} />
          <Route path="/app/requests/:id" element={<RequestDetail />} />
          {(Object.keys(paths) as Model<"ListingKind">[]).map((kind) => (
            <Route key={kind} path={paths[kind]}>
              <Route index element={<Directory key={kind} kind={kind} />} />
              <Route path="new" element={<Application key={kind} kind={kind} />} />
              <Route path=":id" element={<ListingDetail />} />
            </Route>
          ))}
          <Route path="/app/map" element={<LocalList mode="map" />} />
          <Route path="/app/lost" element={<LocalList mode="lost" />} />
          <Route path="/app/walks" element={<LocalList mode="walk" />} />
          <Route path="/app/walks/new" element={<LocalCreate key="walk" mode="walk" />} />
          <Route path="/app/places/new" element={<LocalCreate key="place" mode="place" />} />
          <Route path="/app/lost/new" element={<LocalCreate key="lost" mode="lost" />} />
          {["lost", "walks", "places"].map((path) => (
            <Route key={path} path={`/app/${path}/:id`} element={<LocalDetail />} />
          ))}
          <Route path="/app/notifications" element={<Notifications />} />
          <Route
            path="*"
            element={
              <Empty
                icon={UserRound}
                title={t("Раздел недоступен", "Section unavailable")}
                text={t("Вернитесь в свой профиль.", "Return to your profile.")}
              >
                <Link to="/app/pets">{t("Мои питомцы", "My pets")}</Link>
              </Empty>
            }
          />
        </Route>
      </Routes>
    </Scope>
  );
}
const root = document.getElementById("root");
if (root)
  createRoot(root).render(
    <QueryClientProvider client={cache}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>,
  );
