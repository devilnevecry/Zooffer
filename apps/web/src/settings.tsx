import { useQuery } from "@tanstack/react-query";
import { Download, Link2, LogOut, SunMoon, UserRound } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { SignIn } from "./auth";
import { api, formatDate, leave, locale, params, refresh, t, take } from "./client";
import { initData } from "./telegram";
import { Busy, Confirm, Remote, Title, useAction, useApp } from "./ui";

export function Settings() {
  const { me, refData } = useApp();
  const action = useAction();
  const [theme, choose] = useState(localStorage.getItem("zooffer-theme") || "system");
  const [link, set] = useState(false);
  const canLink =
    (!me.providers.includes("email") && refData.email) ||
    (!me.providers.includes("telegram") && refData.telegram && initData);
  return (
    <>
      <Title>{t("Настройки", "Settings")}</Title>
      <Link className="button" to="/app/plus">
        Zooffer Plus
      </Link>
      <BlockList />
      <Link className="button" to="/app/vault">
        {t("Личные файлы", "Private files")}
      </Link>
      {me.role !== "owner" && (
        <Link className="button" to="/staff">
          {t("Управление", "Staff")}
        </Link>
      )}
      <section className="panel stack">
        <h2 className="row">
          <UserRound />
          {t("Профиль", "Profile")}
        </h2>
        <p>
          {t("Идентификатор аккаунта", "Account ID")}
          <br />
          <code>{me.id}</code>
        </p>
        <p>
          {t("Вход", "Sign in")} ·{" "}
          {me.providers.map((p) => (p === "telegram" ? "Telegram" : t("Почта", "Email"))).join(", ")}
        </p>
        {canLink && (
          <button type="button" onClick={() => set(!link)}>
            <Link2 />
            {link ? t("Отмена", "Cancel") : t("Привязать способ входа", "Link a sign-in method")}
          </button>
        )}
        {link && <SignIn refData={refData} user={me} link onLinked={() => set(false)} />}
        <Link className="button" to="/app/pets">
          {t("Мои питомцы", "My pets")}
        </Link>
      </section>
      <form
        className="panel stack"
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          void action.run(
            async () => {
              const lang = form.get("locale") === "en" ? "en" : "ru";
              await take(
                api.PUT("/api/v1/me/preferences", {
                  body: {
                    locale: lang,
                    nearby_alerts: form.has("nearby"),
                    notifications: form.has("notifications"),
                  },
                }),
              );
              refresh("session");
              if (lang !== locale()) location.assign(`/app/settings?lang=${lang}`);
            },
            t("Настройки сохранены", "Preferences saved"),
          );
        }}
      >
        <h2 className="row">
          <SunMoon />
          {t("Вид и уведомления", "Appearance and alerts")}
        </h2>
        <div className="fields">
          <label>
            {t("Язык", "Language")}
            <select name="locale" defaultValue={locale()}>
              <option value="ru">Русский</option>
              <option value="en">English</option>
            </select>
          </label>
          <label>
            {t("Тема", "Theme")}
            <select
              value={theme}
              onChange={(e) => {
                choose(e.target.value);
                localStorage.setItem("zooffer-theme", e.target.value);
                window.dispatchEvent(new Event("zooffer-theme"));
              }}
            >
              <option value="system">{t("Как в системе", "System")}</option>
              <option value="light">{t("Светлая", "Light")}</option>
              <option value="dark">{t("Тёмная", "Dark")}</option>
            </select>
          </label>
        </div>
        <label className="tick">
          <input type="checkbox" name="notifications" defaultChecked={me.notifications} />
          {t("Уведомления об ответах и встречах в приложении", "In-app replies and meeting updates")}
        </label>
        <label className="tick">
          <input type="checkbox" name="nearby" defaultChecked={me.nearby_alerts} />
          {t("Уведомления о пропаже питомцев в моём районе", "Missing pet alerts in my district")}
        </label>
        <Busy busy={action.busy}>{t("Сохранить настройки", "Save preferences")}</Busy>
        {action.feedback}
      </form>
      <section className="panel stack">
        <h2>{t("Данные и доступ", "Data and access")}</h2>
        <p>
          {t(
            "Выгрузка включает записи и защищённые ссылки на файлы. Чтобы скачать данные или удалить аккаунт, войдите заново, если прошло более 15 минут.",
            "Export includes your records and private file links. Sign in again after 15 minutes to export or delete your account.",
          )}
        </p>
        <button
          type="button"
          disabled={action.busy}
          onClick={() =>
            void action.run(async () => {
              const data = await take(api.GET("/api/v1/me/export"));
              const url = URL.createObjectURL(
                new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
              );
              const link = document.createElement("a");
              link.href = url;
              link.download = "zooffer.json";
              link.click();
              setTimeout(() => URL.revokeObjectURL(url), 1000);
            })
          }
        >
          <Download />
          {t("Скачать данные", "Export data")}
        </button>
        <button
          type="button"
          onClick={() =>
            void action.run(async () => {
              await take(api.POST("/api/v1/logout", { params: { query: { everywhere: true } } }));
              leave();
            })
          }
        >
          <LogOut />
          {t("Выйти на всех устройствах", "Sign out everywhere")}
        </button>
        <Confirm
          title={t("Удалить аккаунт", "Delete account")}
          body={t(
            "Профили, файлы и переписка будут удалены. Отменить это действие нельзя.",
            "This permanently removes profiles, files and conversations.",
          )}
          busy={action.busy}
          action={() =>
            void action.run(async () => {
              await take(api.POST("/api/v1/me/deletion", { body: { confirm: true } }));
              leave();
            })
          }
        />
      </section>
    </>
  );
}

function BlockList() {
  const action = useAction();
  const query = useQuery({ queryKey: ["blocks"], queryFn: () => take(api.GET("/api/v1/blocks")) });
  return (
    <details className="panel">
      <summary>
        {t("Заблокированные", "Blocked owners")} · {query.data?.length ?? 0}
      </summary>
      <Remote query={query}>
        {(list) =>
          list.length ? (
            list.map((b, i) => (
              <div key={b.id} className="row between">
                <small>
                  {i + 1} · {formatDate(b.created_at)}
                </small>
                <button
                  type="button"
                  disabled={action.busy}
                  onClick={() =>
                    void action.run(async () => {
                      await take(api.DELETE("/api/v1/blocks/{item}", params(b.id)));
                      refresh("blocks", "discovery");
                    })
                  }
                >
                  {t("Разблокировать", "Unblock")}
                </button>
              </div>
            ))
          ) : (
            <p>{t("Список пуст", "No blocks")}</p>
          )
        }
      </Remote>
      {action.feedback}
    </details>
  );
}
