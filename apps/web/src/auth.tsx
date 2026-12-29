import { ArrowLeft, ArrowRight, ShieldCheck } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, cache, label, locale, type Model, Problem, setSession, t, take } from "./client";
import { initData } from "./telegram";
import { Busy, Logo, SwitchLanguage, useAction } from "./ui";

type Props = {
  refData: Model<"Reference">;
  link?: boolean;
  onLinked?: () => void;
  user?: Model<"Member">;
};

export function SignIn({ refData, link = false, onLinked, user }: Props) {
  const [params] = useSearchParams();
  const action = useAction();
  const [create, setCreate] = useState(!link && refData.registration && params.get("mode") === "create");
  const [email, setEmail] = useState("");
  const [city, setCity] = useState(refData.cities[0]?.id ?? "");
  const [district, setDistrict] = useState("");
  const [adult, setAdult] = useState(false);
  const [terms, setTerms] = useState(false);
  const [challenge, setChallenge] = useState("");
  const [code, setCode] = useState("");
  const telegram = refData.telegram && !!initData && (!link || !user?.providers.includes("telegram"));
  const mail = refData.email && (!link || !user?.providers.includes("email"));
  const [viaTelegram, via] = useState(telegram);
  function back() {
    setChallenge("");
    setCode("");
    action.clear();
  }
  const methods = mail && telegram;
  function submit(e: FormEvent) {
    e.preventDefault();
    void action.run(async () => {
      const registration: Model<"Registration"> | null = create
        ? { city, district, adult, terms, locale: locale(), policy: refData.policy }
        : null;
      if (!viaTelegram && !challenge) {
        const result = await take(api.POST("/api/v1/auth/web/start", { body: { email, link } }));
        setChallenge(result.challenge);
        return;
      }
      const value =
        viaTelegram && initData
          ? await take(
              api.POST("/api/v1/auth/telegram", { body: { registration, init_data: initData, link } }),
            )
          : await take(
              api.POST("/api/v1/auth/web", { body: { registration, challenge, email, code, link } }),
            );
      if (!value.user) throw new Problem("login_required", 401);
      cache.removeQueries({
        predicate: (q) => q.queryKey[0] !== "session" && q.queryKey[0] !== "reference",
      });
      if (link) {
        setSession(value);
        onLinked?.();
        return;
      }
      const next = params.get("next");
      const route =
        next && /^\/(app\/[\w/-]+|staff)$/.test(next) ? next : create ? "/app/pets/new" : "/app/feed";
      window.location.replace(route);
    });
  }
  const form = (
    <form className="stack" onSubmit={submit}>
      {challenge ? (
        <>
          <button type="button" className="link" onClick={back}>
            <ArrowLeft />
            {t("Изменить адрес", "Change address")}
          </button>
          <p>
            {t("Код для входа на адрес", "Sign-in code for")} <b>{email}</b>.{" "}
            {t("Действует 10 минут.", "Valid for 10 minutes.")}
          </p>
          {refData.local && (
            <div className="notice">
              {t("Локальная почта. Код в файле", "Local inbox. Your code is in")}{" "}
              <code>
                .local/{location.port === "3100" ? "test" : "dev"}-mail/{challenge}.txt
              </code>
            </div>
          )}
          <label>
            {t("Код из восьми цифр", "Eight-digit code")}
            <input
              inputMode="numeric"
              autoComplete="one-time-code"
              required
              pattern="[0-9]{8}"
              maxLength={8}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </label>
        </>
      ) : (
        <>
          {!link && refData.registration && (
            <div className="segment">
              <button
                type="button"
                aria-pressed={!create}
                onClick={() => {
                  setCreate(false);
                  action.clear();
                }}
              >
                {t("Войти", "Sign in")}
              </button>
              <button
                type="button"
                aria-pressed={create}
                onClick={() => {
                  setCreate(true);
                  action.clear();
                }}
              >
                {t("Регистрация", "Register")}
              </button>
            </div>
          )}
          {methods && (
            <button type="button" className="link" onClick={() => via(!viaTelegram)}>
              {viaTelegram ? t("Использовать почту", "Use email") : t("Через Telegram", "Use Telegram")}
            </button>
          )}
          {viaTelegram ? (
            <p>
              {t(
                "Подтвердите вход через Telegram. Мы используем только идентификатор аккаунта.",
                "Confirm sign-in with Telegram. We use only your account ID.",
              )}
            </p>
          ) : mail ? (
            <label>
              {t("Электронная почта", "Email address")}
              <input
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={refData.local ? "pet@example.test" : "mail@example.org"}
              />
              {refData.local && (
                <small>
                  {t(
                    "Для локальной проверки нужен адрес с окончанием .test. Письмо останется на сервере.",
                    "Use a .test address locally. The message stays on this server.",
                  )}
                </small>
              )}
            </label>
          ) : (
            <p>
              {t(
                "Откройте приложение через Telegram. Вход по почте недоступен.",
                "Open in Telegram. Email sign-in is unavailable.",
              )}
            </p>
          )}
          {create && (
            <>
              <div className="fields">
                <label>
                  {t("Город", "City")}
                  <select
                    value={city}
                    required
                    onChange={(e) => {
                      setCity(e.target.value);
                      setDistrict("");
                    }}
                  >
                    {refData.cities.map((c) => (
                      <option value={c.id} key={c.id}>
                        {label(c)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  {t("Район", "District")}
                  <select required value={district} onChange={(e) => setDistrict(e.target.value)}>
                    <option value="">{t("Выберите", "Choose")}</option>
                    {refData.districts
                      .filter((d) => d.city === city)
                      .map((d) => (
                        <option key={d.id} value={d.id}>
                          {label(d)}
                        </option>
                      ))}
                  </select>
                </label>
              </div>
              <label className="tick">
                <input
                  required
                  type="checkbox"
                  checked={adult}
                  onChange={(e) => setAdult(e.target.checked)}
                />
                {t("Мне исполнилось 18 лет", "I am at least 18 years old")}
              </label>
              <label className="tick">
                <input
                  required
                  type="checkbox"
                  checked={terms}
                  onChange={(e) => setTerms(e.target.checked)}
                />
                <span>
                  {t(
                    "Принимаю правила и условия обработки данных",
                    "I accept the rules and data processing terms",
                  )}{" "}
                  ·{" "}
                  <a href={t("/safety", "/safety?lang=en")} target="_blank" rel="noreferrer">
                    {refData.policy}
                  </a>
                </span>
              </label>
            </>
          )}
          {link && (
            <label className="tick">
              <input type="checkbox" required />
              {t(
                "Подтверждаю привязку к текущему аккаунту",
                "I agree to link this method to my current account",
              )}
            </label>
          )}
        </>
      )}
      {action.feedback}
      {(mail || telegram) && (
        <Busy busy={action.busy}>
          {challenge || viaTelegram
            ? link
              ? t("Привязать", "Link")
              : viaTelegram
                ? t("Войти через Telegram", "Continue with Telegram")
                : t("Подтвердить код", "Verify code")
            : t("Получить код", "Get a code")}
          <ArrowRight />
        </Busy>
      )}
    </form>
  );
  if (link) return form;
  return (
    <div className="auth-page">
      <header>
        <Logo />
        <SwitchLanguage />
      </header>
      <main className="auth-main">
        <div className="auth-art">
          <img src="/companions.webp" alt="" />
          <div>
            <ShieldCheck />
            <p>
              {t(
                "Вы сами решаете, кого показать другим владельцам и с кем начать общение.",
                "You decide which pets to introduce and who to talk to.",
              )}
            </p>
          </div>
        </div>
        <section className="panel stack">
          <h1>
            {challenge
              ? t("Проверьте почту", "Check your inbox")
              : create
                ? t("Новый аккаунт", "New account")
                : t("Вход в Zooffer", "Sign in to Zooffer")}
          </h1>
          {form}
        </section>
      </main>
    </div>
  );
}
