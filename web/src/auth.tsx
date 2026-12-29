import type { FormEvent } from "react";
import { useState, useEffect } from "react";
import {
  fd,
  setToken,
  request,
  useData,
  type User,
  type AuthResponse,
  type AuthConfig,
  type TelegramWebApp,
} from "./api";
import { A, Logo, Icon, Mascot, Err, Btn, Field, Check } from "./ui";
import { go } from "./navigation";
export function Auth({
  register,
  onUser,
}: {
  register: boolean;
  onUser: (u: User) => void;
}) {
  const config = useData<AuthConfig>("/auth/config");
  const emailAvailable = config.data?.email_enabled === true;
  const [error, E] = useState(""),
    [busy, B] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = fd(e);
    B(true);
    E("");
    try {
      const x = await request<AuthResponse>(
        register ? "/auth/register" : "/auth/login",
        "POST",
        register
          ? {
              ...f,
              adult: f.adult === "on",
              terms: f.terms === "on",
              privacy: f.privacy === "on",
              legal_version: "2026-12-v2",
            }
          : f,
      );
      setToken(x.token);
      onUser(x.user);
      go("/app");
    } catch (e) {
      E((e as Error).message);
    } finally {
      B(false);
    }
  }
  return (
    <div className="auth">
      <Logo />
      <div className="auth-grid">
        <div className="auth-visual">
          <Mascot />
          <div className="kicker">ХВОСТЫ ВМЕСТЕ</div>
          <h2>
            Место
            <br />
            для своих.
          </h2>
        </div>
        <div className="auth-card">
          <h1>{register ? "Создать профиль" : "С возвращением."}</h1>
          <p>
            {register
              ? "Хорошие встречи начинаются здесь."
              : "Ваши питомцы и истории ждут."}
          </p>
          <div className="note">
            В рабочей версии вход доступен через Telegram Mini App. Email
            используется только локально в режиме разработки.
          </div>
          {config.loading ? (
            <div className="loading">
              <span /> Проверяем способы входа…
            </div>
          ) : config.error ? (
            <Err error={config.error} onRetry={config.reload} />
          ) : emailAvailable ? (
            <form onSubmit={submit}>
              {register && (
                <>
                  <Field label="Публичное имя" name="name" />
                  <Field label="Город" name="city" />
                </>
              )}
              <Field label="Email" name="email" type="email" />
              <Field label="Пароль" name="password" type="password" />
              {register && (
                <>
                  <Check name="adult" label="Мне есть 18 лет" required />
                  <Check
                    name="terms"
                    label="Я принимаю правила использования"
                    required
                  />
                  <Check
                    name="privacy"
                    label="Я ознакомился с политикой обработки данных"
                    required
                  />
                  <div>
                    <A to="/terms">Правила</A> ·{" "}
                    <A to="/privacy">Приватность</A>
                  </div>
                </>
              )}
              {error && <Err error={error} />}
              <Btn type="submit" kind="yellow" disabled={busy}>
                {busy ? "Подождите…" : register ? "Создать профиль" : "Войти"}{" "}
                <Icon name="arrow" />
              </Btn>
            </form>
          ) : (
            <div className="note">
              Email-вход в текущем окружении отключён. Откройте Mini App из
              Telegram-бота.
            </div>
          )}
          <p>
            {register ? "Уже есть аккаунт?" : "Впервые здесь?"}{" "}
            <A to={register ? "/login" : "/register"}>
              {register ? "Войти" : "Зарегистрироваться"}
            </A>
          </p>
          <TelegramAuth onUser={onUser} />
        </div>
      </div>
    </div>
  );
}
function TelegramAuth({ onUser }: { onUser: (u: User) => void }) {
  const [tg, T] = useState<TelegramWebApp | undefined>(window.Telegram?.WebApp);
  const config = useData<AuthConfig>("/auth/config");
  useEffect(() => {
    if (tg || location.pathname !== "/tg") return;
    const el = document.createElement("script");
    el.src = "https://telegram.org/js/telegram-web-app.js";
    el.onload = () => {
      const app = window.Telegram?.WebApp;
      app?.ready?.();
      app?.expand?.();
      T(app);
    };
    document.head.appendChild(el);
    return () => el.remove();
  }, [tg]);
  const [error, E] = useState(""),
    [busy, B] = useState(false);
  if (config.data?.telegram_enabled !== true || !tg?.initData)
    return location.pathname === "/tg" ? (
      <p>Откройте приложение из Telegram для безопасного входа.</p>
    ) : null;
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        const f = fd(e);
        B(true);
        try {
          const x = await request<AuthResponse>("/auth/telegram", "POST", {
            init_data: tg.initData,
            city: f.city,
            adult: f.adult === "on",
            terms: f.terms === "on",
            privacy: f.privacy === "on",
            legal_version: "2026-12-v2",
          });
          setToken(x.token);
          onUser(x.user);
          go("/app");
        } catch (e) {
          E((e as Error).message);
        } finally {
          B(false);
        }
      }}
    >
      <h2>Войти через Telegram</h2>
      <Field label="Город" name="city" />
      <Check name="adult" label="Мне есть 18 лет" required />
      <Check name="terms" label="Принимаю правила" required />
      <Check name="privacy" label="Ознакомился с политикой данных" required />
      {error && <Err error={error} />}
      <Btn type="submit" disabled={busy}>
        Подтвердить вход
      </Btn>
    </form>
  );
}
