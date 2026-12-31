import { QueryClient } from "@tanstack/react-query";
import createClient from "openapi-fetch";
import type { components, paths } from "./api";

export type Model<K extends keyof components["schemas"]> = components["schemas"][K];
export const api = createClient<paths>();
export const cache = new QueryClient({
  defaultOptions: {
    queries: { retry: false, staleTime: 15000, networkMode: "always", refetchOnWindowFocus: true },
  },
});
let csrf = "";
api.use({
  onRequest({ request }) {
    if (request.method !== "GET") {
      request.headers.set("X-Zooffer", "1");
      if (csrf) request.headers.set("X-CSRF-Token", csrf);
    }
  },
});

export const english = () => document.documentElement.lang === "en";
export const locale = () => (english() ? "en" : "ru");
export const t = (ru: string, en: string) => (english() ? en : ru);
export const label = (value: { ru: string; en: string } | undefined) => value?.[locale()] ?? "—";
export const formatDate = (value: string, time = true) =>
  new Date(value).toLocaleString(locale(), {
    dateStyle: "medium",
    timeStyle: time ? "short" : undefined,
  });

export class Problem extends Error {
  constructor(
    readonly code: string,
    readonly status = 0,
  ) {
    super(code);
  }
}
export function explain(error: unknown) {
  if (!(error instanceof Problem))
    return t(
      "Связь прервалась. Проверьте подключение и повторите попытку.",
      "Connection lost. Check your network and try again.",
    );
  const errors: Record<string, string> = {
    invalid_input: t("Проверьте формат и длину полей.", "Check the format and length of each field."),
    invalid_code: t(
      "Код неверен или истёк. Проверьте код или запросите новый.",
      "Invalid or expired code. Check it or request another.",
    ),
    reserved_email: t(
      "Для локальной проверки используйте адрес в домене .test.",
      "Use an address ending in .test for local testing.",
    ),
    email_invalid: t("Проверьте адрес почты.", "Check the email address."),
    consent_required: t(
      "Сначала создайте аккаунт и подтвердите согласие.",
      "Create an account and confirm your consent first.",
    ),
    invalid_telegram: t(
      "Не удалось проверить вход. Заново откройте приложение в Telegram.",
      "Verification failed. Reopen the app in Telegram.",
    ),
    replayed: t(
      "Этот вход уже использован. Откройте приложение в Telegram заново.",
      "This sign-in has been used. Reopen the app in Telegram.",
    ),
    role_denied: t(
      "Для этого действия нужны другие права.",
      "This action requires different permissions.",
    ),
    mfa_required: t(
      "Подтвердите вход кодом из приложения-аутентификатора.",
      "Verify your session with an authenticator code.",
    ),
    registration_closed: t("Регистрация ещё не открыта.", "Registration is closed."),
    reauthenticate: t(
      "Для этого действия выйдите и войдите заново.",
      "Sign out and sign back in for this action.",
    ),
    link_conflict: t(
      "Этот способ входа уже занят. Аккаунты не объединены.",
      "This sign-in method is already linked. No accounts were merged.",
    ),
    stale: t(
      "Запись изменилась. Обновите страницу перед редактированием.",
      "This record changed. Reload before editing.",
    ),
    private_info: t(
      "Уберите контакты, ссылки, точные координаты и разметку.",
      "Remove contact details, links, exact coordinates and markup.",
    ),
    image_format: t(
      "Нужно статичное фото JPEG, PNG или WebP до 8 мегапикселей.",
      "Choose a still JPEG, PNG or WebP up to 8 megapixels.",
    ),
    text_invalid: t(
      "Проверьте текст. В нём есть недопустимые символы.",
      "Check your text for invalid characters.",
    ),
    consent: t("Подтвердите согласие.", "Please confirm your consent."),
    meeting: t(
      "Выберите общественное место и время в ближайшие 90 дней.",
      "Choose a public meeting place and a time within the next 90 days.",
    ),
    lost_time: t("Укажите время за прошедший год.", "Choose a time within the last year."),
    duplicate_notice: t(
      "Такое объявление уже есть. Найдите его в разделе «Мои».",
      "You already have a similar notice. Look under Mine.",
    ),
    slot_expired: t(
      "Это время уже прошло. Предложите другое.",
      "That time has passed. Choose a new slot.",
    ),
    invalid_slot: t(
      "Выберите начало или середину часа до окончания проверки и в ближайшие 90 дней.",
      "Choose the hour or half-hour within 90 days and before verification expires.",
    ),
    unavailable_listing: t("Приём заявок приостановлен.", "This listing is pausing requests."),
    slot_taken: t(
      "Это время уже занято. Предложите другое.",
      "That slot is taken. Choose another time.",
    ),
    billing_closed: t(
      "Оплата недоступна для этого аккаунта.",
      "Payments are unavailable for this account.",
    ),
    billing_unavailable: t(
      "Не получено подтверждение Telegram. Проверьте состояние счёта перед повтором.",
      "No confirmation from Telegram. Check your invoice status before retrying.",
    ),
    terms_changed: t(
      "Условия обновились. Перезагрузите страницу и проверьте цену.",
      "Terms changed. Reload and check the price.",
    ),
    invoice_exists: t(
      "У вас уже есть счёт или действующий доступ. Обновите страницу.",
      "You already have an invoice or access. Refresh the page.",
    ),
    filter_limit: t(
      "Можно сохранить до 30 фильтров. Удалите ненужный.",
      "You can save up to 30 filters. Delete one first.",
    ),
    help_limit: t(
      "Дождитесь ответа по одному из открытых обращений.",
      "Wait for a reply to one of your open cases.",
    ),
    plus_inactive: t(
      "Для сохранённых фильтров нужен активный Plus.",
      "Saved filters require active Plus access.",
    ),
    not_refundable: t("Проверьте чек и статус возврата.", "Check the receipt and refund status."),
    full: t("Свободных мест больше нет.", "There are no places left."),
    ineligible: t(
      "Условия подбора изменились. Обновите анкету.",
      "Matching conditions changed. Refresh the profile.",
    ),
    staff_release_required: t(
      "Сначала нужно передать права сотрудника оператору.",
      "Release your staff role through the operator first.",
    ),
  };
  const status: Record<number, string> = {
    401: t("Сессия завершена. Войдите снова.", "Session ended. Sign in again."),
    403: t(
      "Доступ закрыт. Проверьте права или войдите заново.",
      "Access denied. Check permissions or sign in again.",
    ),
    404: t("Запись недоступна или удалена.", "This record is unavailable or deleted."),
    409: t(
      "Действие уже выполнено или запись изменилась. Обновите страницу.",
      "Action already completed or record changed. Refresh the page.",
    ),
    413: t("Размер файла не должен превышать 5 МБ.", "Files must be 5 MB or smaller."),
    422: errors.invalid_input ?? "",
    429: t(
      "Слишком много попыток. Подождите перед повтором.",
      "Too many attempts. Wait before trying again.",
    ),
  };
  return (
    errors[error.code] ??
    status[error.status] ??
    t("Не удалось выполнить запрос. Повторите позже.", "Request failed. Try again later.")
  );
}

export async function take<T>(
  pending: Promise<{ response: Response; data?: T; error?: unknown }>,
): Promise<T> {
  const { response, data, error } = await pending;
  if (!response.ok || data === undefined) {
    const detail =
      error && typeof error === "object" && "detail" in error ? String(error.detail) : "failed";
    throw new Problem(detail, response.status);
  }
  return data;
}

export function setSession(value: Model<"Session">) {
  csrf = value.csrf;
  cache.setQueryData(["session"], value);
}

export async function loadSession() {
  const value = await take(api.GET("/api/v1/session"));
  csrf = value.csrf;
  return value;
}

export function leave() {
  cache.clear();
  sessionStorage.clear();
  window.location.replace(english() ? "/?lang=en" : "/");
}

export async function upload(file: File, purpose: Model<"Purpose">) {
  if (file.size > 5242880) throw new Problem("too_large", 413);
  const media = new FormData();
  media.append("file", file);
  // Native FormData must set its own multipart boundary.
  const response = await fetch(`/api/v1/media?purpose=${purpose}`, {
    method: "POST",
    headers: { "X-Zooffer": "1", "X-CSRF-Token": csrf },
    body: media,
  });
  const data = await response.json();
  if (!response.ok) throw new Problem(data.detail, response.status);
  const asset: Model<"Asset"> = data;
  return asset.id;
}

export function params(item: string) {
  return { params: { path: { item } } };
}

export const petsQuery = {
  queryKey: ["pets"],
  queryFn: () => take(api.GET("/api/v1/pets")),
};
export function refresh(...keys: string[]) {
  for (const key of keys) void cache.invalidateQueries({ queryKey: [key] });
}
