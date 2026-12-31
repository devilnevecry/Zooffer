import type { UseQueryResult } from "@tanstack/react-query";
import { AlertCircle, ArrowLeft, Camera, Check, type LucideIcon, RotateCcw, X } from "lucide-react";
import { createContext, type ReactNode, useContext, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { english, explain, locale, type Model, Problem, t } from "./client";

const Context = createContext<{ me: Model<"Member">; refData: Model<"Reference"> } | null>(null);
export const Scope = Context.Provider;
export function useApp() {
  const value = useContext(Context);
  if (!value) throw Error("Missing authenticated context");
  return value;
}
export function Logo() {
  return (
    <a className="logo" href={english() ? "/?lang=en" : "/"}>
      <img src="/mark.svg" alt="" width="46" height="34" />
      Zooffer
    </a>
  );
}
export function Loading() {
  return (
    <div className="stack" role="status">
      <span>{t("Загрузка…", "Loading…")}</span>
      <div className="skeleton" />
      <div className="skeleton short" />
    </div>
  );
}
export function Failure({ error, retry }: { error: unknown; retry?: () => void }) {
  const login = error instanceof Problem && error.status === 401 && error.code === "login_required";
  return (
    <div role="alert" className="notice bad">
      <AlertCircle />
      <div>
        <p>{explain(error)}</p>
        {login ? (
          <a href="/app/onboarding">{t("Войти", "Sign in")}</a>
        ) : (
          retry && (
            <button type="button" className="link" onClick={retry}>
              <RotateCcw />
              {t("Повторить", "Retry")}
            </button>
          )
        )}
      </div>
    </div>
  );
}

export function Remote<T>({
  query,
  children,
}: {
  query: UseQueryResult<T>;
  children: (value: T) => ReactNode;
}) {
  if (query.isError) return <Failure error={query.error} retry={() => void query.refetch()} />;
  if (query.isPending) return <Loading />;
  return children(query.data);
}

export function useAction() {
  const [busy, set] = useState(false);
  const [error, fail] = useState<unknown>(null);
  const [success, done] = useState("");
  const lock = useRef(false);
  async function run(action: () => Promise<unknown>, message = "") {
    if (lock.current) return;
    lock.current = true;
    set(true);
    fail(null);
    done("");
    try {
      await action();
      done(message);
    } catch (cause) {
      fail(cause);
    } finally {
      lock.current = false;
      set(false);
    }
  }
  const feedback = error ? (
    <Failure error={error} />
  ) : success ? (
    <p role="status" className="notice good">
      <Check />
      {success}
    </p>
  ) : null;
  return {
    busy,
    run,
    feedback,
    clear: () => {
      fail(null);
      done("");
    },
  };
}

export function Title({
  children,
  back,
  action,
}: {
  children: ReactNode;
  back?: string;
  action?: ReactNode;
}) {
  return (
    <div className="page-title">
      {back && (
        <Link className="icon-button" to={back} aria-label={t("Назад", "Back")}>
          <ArrowLeft />
        </Link>
      )}
      <h1>{children}</h1>
      {action}
    </div>
  );
}
export function Empty({
  icon: Icon,
  title,
  text,
  children,
}: {
  icon: LucideIcon;
  title: string;
  text: string;
  children?: ReactNode;
}) {
  return (
    <section className="panel empty">
      <div className="stamp">
        <Icon />
      </div>
      <h2>{title}</h2>
      <p>{text}</p>
      {children}
    </section>
  );
}
export function Busy({
  busy,
  children,
  className = "primary",
}: {
  busy: boolean;
  children: ReactNode;
  className?: string;
}) {
  return (
    <button className={className} type="submit" aria-busy={busy} disabled={busy}>
      {busy ? t("Подождите…", "Please wait…") : children}
    </button>
  );
}
export function Badge({ state }: { state: string }) {
  const names: Record<string, string> = {
    pending: t("На проверке", "In review"),
    private: t("Только вы", "Private"),
    published: t("Опубликовано", "Published"),
    rejected: t("Отклонено", "Declined"),
    closed: t("Закрыто", "Closed"),
    verified: t("Документ проверен", "Document reviewed"),
    revoked: t("Отозвано", "Withdrawn"),
    accepted: t("Подтверждено", "Accepted"),
    cancelled: t("Отменено", "Cancelled"),
    performed: t("Ждёт подтверждения", "Awaiting confirmation"),
    completed: t("Выполнено", "Completed"),
    requested: t("Отправлено", "Requested"),
    declined: t("Отклонено", "Declined"),
    open: t("Открыто", "Open"),
    prepared: t("На подтверждении", "Pending approval"),
    refunded: t("Возвращено", "Refunded"),
    uncertain: t("Идёт сверка", "In reconciliation"),
    resolved: t("Решено", "Resolved"),
  };
  return (
    <span
      className={`badge ${["published", "verified", "accepted", "completed"].includes(state) ? "good" : state === "rejected" ? "bad" : ""}`}
    >
      {names[state] ?? state}
    </span>
  );
}
export function Picture({
  onPick,
  required = false,
  title,
}: {
  onPick: (value: File | null) => void;
  required?: boolean;
  title?: string;
}) {
  const id = useId();
  const [url, set] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url);
    },
    [url],
  );
  return (
    <div className="picture">
      <label htmlFor={id}>{title ?? t("Фотография", "Photo")}</label>
      <div className="row">
        {url && <img className="thumb" src={url} alt={t("Предпросмотр", "Preview")} />}
        <label className="upload" htmlFor={id}>
          <Camera />
          {url ? t("Заменить", "Replace") : t("Выбрать файл", "Choose file")}
          <input
            id={id}
            ref={input}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            required={required}
            onChange={(e) => {
              const file = e.target.files?.[0] ?? null;
              onPick(file);
              set(file ? URL.createObjectURL(file) : "");
            }}
          />
        </label>
        {url && (
          <button
            type="button"
            className="icon-button"
            aria-label={t("Убрать файл", "Clear file")}
            onClick={() => {
              onPick(null);
              set("");
              if (input.current) input.current.value = "";
            }}
          >
            <X />
          </button>
        )}
      </div>
      <small>{t("JPEG, PNG или WebP до 5 МБ и 8 Мп.", "JPEG, PNG or WebP up to 5 MB and 8 MP.")}</small>
    </div>
  );
}

export function Confirm({
  title,
  body,
  action,
  busy,
  children,
}: {
  title: string;
  body: string;
  action: () => void;
  busy: boolean;
  children?: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  return (
    <>
      <button className="danger" disabled={busy} type="button" onClick={() => ref.current?.showModal()}>
        {title}
      </button>
      <dialog ref={ref} aria-labelledby={id}>
        <div className="stack">
          <h2 id={id}>{title}?</h2>
          <p>{body}</p>
          {children}
          <div className="row">
            <button type="button" onClick={() => ref.current?.close()}>
              {t("Отмена", "Cancel")}
            </button>
            <button
              className="danger"
              type="button"
              onClick={() => {
                ref.current?.close();
                action();
              }}
            >
              {t("Подтвердить", "Confirm")}
            </button>
          </div>
        </div>
      </dialog>
    </>
  );
}
export function SwitchLanguage() {
  const url = new URL(location.href);
  url.searchParams.set("lang", english() ? "ru" : "en");
  return (
    <a className="text-link" href={url.pathname + url.search} hrefLang={english() ? "ru" : "en"}>
      {locale() === "en" ? "RU · Русский" : "EN · English"}
    </a>
  );
}
