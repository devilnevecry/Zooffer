import { useState, useEffect } from "react";
import { token, setToken, request, type User } from "./api";
import { A, Logo, Empty, Err } from "./ui";
import { go } from "./navigation";
import type { ReactNode } from "react";
import { usePath } from "./navigation";
import { Auth } from "./auth";
import { Pets, Discovery, Matches } from "./matching";
import { Feed, Groups, Lost, Directory, Nearby, directory } from "./community";
import { Premium, Profile, Admin } from "./account";
import { Landing, Shell, Legal, NotFound } from "./landing";
export function App() {
  const path = usePath(),
    [user, U] = useState<User | null>(null),
    [loading, L] = useState(!!token);
  useEffect(() => {
    if (token)
      request("/me")
        .then((x) => U(x.user ?? x))
        .catch(() => {
          setToken(null);
        })
        .finally(() => L(false));
    const expired = () => {
      U(null);
      go("/login");
    };
    addEventListener("session-expired", expired);
    return () => removeEventListener("session-expired", expired);
  }, []);
  useEffect(() => {
    window.Telegram?.WebApp?.ready?.();
    window.Telegram?.WebApp?.expand?.();
  }, []);
  async function logout() {
    try {
      if (token) await request("/auth/logout", "POST");
    } catch {
      alert(
        "Локальный выход выполнен, но серверную сессию не удалось отозвать. Повторите вход и завершите сессию при доступности сервера.",
      );
    } finally {
      setToken(null);
      U(null);
      go("/");
    }
  }
  if (path === "/") return <Landing />;
  if (path === "/support")
    return (
      <main className="legal">
        <Logo />
        <h1>Помощь.</h1>
        <h2>Что делать при проблеме?</h2>
        <p>
          В случае угрозы животному обратитесь к ветеринарному специалисту или в
          местные экстренные службы. Публикации и пользователи доступны для
          жалобы внутри приложения.
        </p>
        <p>
          Контакт оператора будет опубликован после согласования правил запуска.
        </p>
        <A to="/app" cls="btn yellow">
          К приложению
        </A>
      </main>
    );
  if (path === "/terms" || path === "/privacy")
    return <Legal privacy={path === "/privacy"} />;
  if (loading)
    return (
      <div className="loading">
        <span /> Входим…
      </div>
    );
  if (path === "/tg")
    return user ? (
      <Shell user={user} path="/app" onLogout={logout}>
        <Feed user={user} />
      </Shell>
    ) : (
      <Auth register={false} onUser={U} />
    );
  if (path === "/login" || path === "/register")
    return <Auth register={path === "/register"} onUser={U} />;
  if (!path.startsWith("/app")) return <NotFound />;
  if (!user) return <Auth register={false} onUser={U} />;
  const slug = path.split("/")[2] ?? "";
  let page: ReactNode;
  switch (slug) {
    case "":
      page = <Feed user={user} />;
      break;
    case "pets":
      page = <Pets />;
      break;
    case "discovery":
      page = <Discovery />;
      break;
    case "matches":
      page = <Matches user={user} id={path.split("/")[3]} />;
      break;
    case "profile":
      page = <Profile user={user} onLogout={logout} />;
      break;
    case "groups":
      page = <Groups user={user} />;
      break;
    case "lost":
      page = <Lost user={user} />;
      break;
    case "nearby":
      page = <Nearby user={user} />;
      break;
    case "bookmarks":
      page = <Feed user={user} bookmarks />;
      break;
    case "premium":
      page = <Premium />;
      break;
    case "admin":
      page = user.role === "admin" ? <Admin /> : <Err error="Нет доступа" />;
      break;
    default:
      page = directory[slug] ? (
        <Directory user={user} page={slug} />
      ) : (
        <Empty title="Страница не найдена" action={<A to="/app">К ленте</A>} />
      );
  }
  return (
    <Shell user={user} path={path} onLogout={logout}>
      {page}
    </Shell>
  );
}
