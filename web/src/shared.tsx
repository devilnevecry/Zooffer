import { useEffect, useState, type ReactNode } from "react";
import type { components } from "./contract";
import mark from "./art/mark.svg?raw";
import pair from "./art/pair.svg?raw";
import { Ban, Flag, ArrowRight } from "lucide-react";

export const en =
  new URLSearchParams(location.search).get("lang") === "en" ||
  localStorage.lang === "en";
export const t = (ru: string, english: string) => (en ? english : ru);
export const meta = (name: string) =>
  document.querySelector<HTMLMetaElement>('meta[name="' + name + '"]')?.content;
export const local = meta("zo-local") === "1";
export const url = "/api/v1/";
export const path = location.pathname.split("/")[2] || "staff";
export const id = location.pathname.split("/")[3];
export const save = t("Сохранить", "Save"),
  remove = t("Удалить", "Delete"),
  send = t("Отправить", "Send"),
  edit = t("Изменить", "Edit");
export type Pet = components["schemas"]["Pet"] & {
  id: string;
  reviewed: boolean;
  rejected: boolean;
  files: Record<string, { id: string; state: string }> | null;
};
export type Entry = components["schemas"]["Entry"] & {
  id: string;
  mine: boolean;
  created: string;
  state: string;
  actions: string[];
  participants: number;
  reactions: number;
};
export type User = {
  id: string;
  area: Entry["area"];
  alerts: boolean;
  staff: string | null;
  elevated: boolean;
  linked: boolean;
  until: string | null;
};
export const breeds: Record<Pet["breed"], string> = {
  dog_corgi: t("Вельш-корги", "Welsh Corgi"),
  dog_labrador: t("Лабрадор", "Labrador"),
  dog_spitz: t("Шпиц", "Spitz"),
  dog_other: t("Другая собака", "Other dog"),
  cat_british: t("Британская", "British Shorthair"),
  cat_maine: t("Мейн-кун", "Maine Coon"),
  cat_siberian: t("Сибирская", "Siberian"),
  cat_other: t("Другая кошка", "Other cat"),
};
export const areas = {
  north: t("Север", "North"),
  center: t("Центр", "Centre"),
  south: t("Юг", "South"),
};
export const labels: Record<string, string> = {
  pending: t("На проверке", "Under review"),
  approved: t("Опубликовано", "Published"),
  rejected: t("Отклонено", "Rejected"),
  closed: t("Закрыто", "Closed"),
  open: t("Ожидает ответа", "Awaiting reply"),
  accepted: t("Принято", "Accepted"),
  declined: t("Отклонено", "Declined"),
  done: t("Завершено", "Completed"),
  cancelled: t("Отменено", "Cancelled"),
  match: t("Взаимная симпатия", "Mutual match"),
  request: t("Заявка", "Request"),
  sighting: t("Наблюдение", "Sighting"),
  pet: t("Питомец", "Pet"),
  media: t("Загрузка", "Upload"),
  entry: t("Публикация", "Publication"),
  report: t("Жалоба", "Report"),
  post: t("Запись", "Post"),
  question: t("Вопрос", "Question"),
  story: t("История", "Story"),
  comment: t("Комментарий", "Comment"),
  lost: t("Потеряшки", "Lost pets"),
  walk: t("Прогулки", "Walks"),
  service: t("Услуги", "Services"),
  shelter: t("Приюты", "Shelters"),
  group: t("Группы", "Groups"),
  catalog: t("Каталог", "Catalogue"),
  hazard: t("Опасность", "Hazard"),
  place: t("Место", "Place"),
};
const errors: Record<string, string> = {
  credentials: t("Неверный логин или пароль", "Incorrect login or password"),
  closed: t("Пока недоступно", "Not available yet"),
  image: t(
    "Выберите статичное фото до 8 Мп",
    "Select a static photo up to 8 MP",
  ),
  size: t("Слишком большой файл", "File too large"),
  limit: t("Повторите через минуту", "Try again in a minute"),
  missing: t("Нет доступа или запись удалена", "Access denied or item removed"),
  full: t("Мест больше нет", "No places left"),
  conflict: t("Такая запись уже существует", "Already exists"),
  mfa: t("Нужен новый код доступа", "Enter a fresh code"),
};
export async function api<T = unknown>(
  route: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const file = body instanceof File;
  const res = await fetch(url + route, {
    method,
    headers: {
      "X-Zooffer": "1",
      "Content-Type": file ? "application/octet-stream" : "application/json",
    },
    body: file ? body : JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    if (res.status === 401 && path !== "onboarding")
      location.assign("/app/onboarding");
    throw new Error(
      errors[err.detail] ||
        t("Проверьте данные и повторите попытку", "Check inputs and try again"),
    );
  }
  return res.json();
}
export function useData<T>(route: string, interval = 0) {
  const [result, set] = useState<{ route: string; data?: T; error?: string }>({
    route: "",
  });
  useEffect(() => {
    let active = true;
    const run = () =>
      api<T>(route)
        .then((data) => {
          if (active) set({ route, data });
        })
        .catch((e) => {
          if (active) set({ route, error: e.message });
        });
    if (route) void run();
    const timer = interval ? setInterval(run, interval) : undefined;
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [route, interval]);
  const match = result.route === route;
  return {
    data: match ? result.data : undefined,
    waiting:
      match && result.error ? (
        <div role="alert">
          {result.error}{" "}
          <button onClick={() => location.reload()}>
            {t("Повторить", "Retry")}
          </button>
        </div>
      ) : (
        <p role="status">{t("Загружаем…", "Loading…")}</p>
      ),
  };
}
export function action(
  operation: () => Promise<unknown>,
  next?: string | (() => void),
) {
  if (document.body.hasAttribute("aria-busy")) return;
  document.body.setAttribute("aria-busy", "true");
  void operation()
    .then(() => {
      if (typeof next === "function") next();
      else if (next) location.assign(next);
      else location.reload();
    })
    .catch((e) => {
      const box = document.getElementById("error");
      if (box) {
        box.hidden = false;
        box.textContent = e.message;
        box.focus();
      }
    })
    .finally(() => document.body.removeAttribute("aria-busy"));
}
export function Form({
  children,
  submit,
  label = save,
  next,
}: {
  children: ReactNode;
  submit: (f: FormData) => Promise<unknown>;
  label?: string;
  next?: string | (() => void);
}) {
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        action(() => submit(f), next);
      }}
    >
      {children}
      <button>{label}</button>
    </form>
  );
}
export function Options({ items }: { items: Record<string, string> }) {
  return Object.entries(items).map(([k, v]) => (
    <option key={k} value={k}>
      {v}
    </option>
  ));
}
export function Area({ value = "center" }: { value?: string }) {
  return (
    <label>
      {t("Район", "Area")}
      <select name="area" defaultValue={value}>
        <Options items={areas} />
      </select>
    </label>
  );
}
export function Brand() {
  return (
    <a className="brand" href="/">
      <span dangerouslySetInnerHTML={{ __html: mark }} />
      Zooffer
    </a>
  );
}
export function Art() {
  return (
    <div
      className="art"
      aria-hidden="true"
      dangerouslySetInnerHTML={{ __html: pair }}
    />
  );
}
export function Empty({
  title,
  text,
  href,
  label,
}: {
  title: string;
  text: string;
  href?: string;
  label?: string;
}) {
  return (
    <section className="panel empty">
      <Art />
      <div className="stack">
        <h2>{title}</h2>
        <p>{text}</p>
        {href && (
          <a className="btn" href={href}>
            {label}
            <ArrowRight size={18} />
          </a>
        )}
      </div>
    </section>
  );
}
export function Safety({ subject }: { subject: string }) {
  return (
    <div className="row">
      <button
        className="plain"
        onClick={() => {
          const body = prompt(t("Причина жалобы", "Report reason"));
          if (body)
            action(
              () => api("reports/" + subject, "POST", { body }),
              () => alert(t("Жалоба отправлена", "Report sent")),
            );
        }}
      >
        <Flag size={17} />
        {t("Пожаловаться", "Report")}
      </button>
      <button
        className="plain"
        onClick={() => {
          if (confirm(t("Заблокировать владельца?", "Block this owner?")))
            action(() => api("block/" + subject, "POST"), "/app/feed");
        }}
      >
        <Ban size={17} />
        {t("Заблокировать", "Block")}
      </button>
    </div>
  );
}
export function date(s: string) {
  return new Date(s).toLocaleString(en ? "en-GB" : "ru-RU", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}
