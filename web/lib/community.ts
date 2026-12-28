import { serverFetch } from "./api";

export type DirectoryItem = {
  id: string;
  title: string;
  description: string;
  label?: string;
  details: string[];
  verified?: boolean;
  attention?: boolean;
};
export type DirectoryResult = { items: DirectoryItem[]; failed: boolean };
type Row = Record<string, unknown>;

const record = (value: unknown): Row =>
  value !== null && typeof value === "object" && !Array.isArray(value) ? (value as Row) : {};
const text = (value: unknown): string => (typeof value === "string" ? value.trim() : "");
const count = (value: unknown): number | null =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
function date(value: unknown): string {
  const string = text(value);
  if (!string) return "";
  const date = new Date(string);
  return Number.isNaN(date.getTime())
    ? ""
    : new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeZone: "UTC" }).format(date);
}
function price(value: unknown): string {
  const number = count(value);
  return number === null
    ? ""
    : new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB" }).format(number / 100);
}
const labels: Record<string, string> = {
  searching: "Ищут",
  found: "Нашёлся",
  closed: "Поиск завершён",
  dog: "Собака",
  cat: "Кошка",
  bird: "Птица",
  rodent: "Грызун",
  reptile: "Рептилия",
  other: "Другое",
  vet_clinic: "Ветеринарная клиника",
  groomer: "Груминг",
  park: "Парк",
  cafe: "Кафе",
  dangerous: "Опасное место",
  shelter: "Приют",
  kennel: "Питомник",
  volunteer: "Волонтёры",
  vet: "Ветеринар",
  trainer: "Дрессировка",
  dog_walker: "Выгул",
  sitter: "Передержка",
  taxi: "Зоотакси",
  walk: "Прогулка",
  exhibition: "Выставка",
  meetup: "Встреча",
  webinar: "Вебинар",
  charity: "Благотворительность",
};
const label = (value: unknown): string => labels[text(value)] ?? "";
const owner = (value: unknown): string => text(record(value).display_name);
const detail = (...values: (string | null | undefined)[]): string[] =>
  values.filter((value): value is string => Boolean(value));
export type DirectoryKind =
  | "lost"
  | "places"
  | "services"
  | "shops"
  | "products"
  | "organizations"
  | "channels"
  | "stories"
  | "qa"
  | "events"
  | "video";

const endpoints: Record<DirectoryKind, string> = {
  lost: "/api/v1/lost",
  places: "/api/v1/places",
  services: "/api/v1/services/profiles",
  shops: "/api/v1/market/shops",
  products: "/api/v1/market/products",
  organizations: "/api/v1/organizations",
  channels: "/api/v1/channels",
  stories: "/api/v1/stories",
  qa: "/api/v1/qa/questions",
  events: "/api/v1/events",
  video: "/api/v1/videos",
};

export async function getDirectory(kind: DirectoryKind): Promise<DirectoryResult> {
  const result = await serverFetch<{ items?: unknown }>(endpoints[kind]);
  if (!result || !Array.isArray(result.items)) return { items: [], failed: true };
  const items = result.items.flatMap((value) => {
    const row = record(value);
    const id = text(row.public_id);
    const title =
      text(row.title) ||
      text(row.name) ||
      text(row.caption) ||
      (kind === "video" ? "Видео без подписи" : "");
    if (!id || !title) return [];
    const base: DirectoryItem = {
      id,
      title,
      description: text(row.description) || text(row.body),
      details: [],
    };
    switch (kind) {
      case "lost":
        return [
          {
            ...base,
            label: label(row.status),
            attention: row.status === "searching",
            details: detail(
              label(row.species),
              text(row.animal_name),
              date(row.last_seen_at) && `Последний раз видели: ${date(row.last_seen_at)}`,
              text(row.last_seen_description),
              owner(row.owner),
            ),
          },
        ];
      case "places":
        return [
          {
            ...base,
            label: label(row.category),
            attention: row.category === "dangerous",
            details: detail(date(row.created_at)),
          },
        ];
      case "services":
        return [
          {
            ...base,
            label: label(row.category),
            verified: row.verified === true,
            details: detail(
              price(row.price_from_kopecks) && `От ${price(row.price_from_kopecks)}`,
              count(row.reviews_count) ? `Отзывы: ${count(row.reviews_count)}` : "",
            ),
          },
        ];
      case "shops":
        return [{ ...base, verified: row.verified === true, details: detail(owner(row.owner)) }];
      case "products":
        return [
          {
            ...base,
            label:
              count(row.stock) === 0
                ? "Нет в наличии"
                : count(row.stock) !== null
                  ? "В наличии"
                  : undefined,
            details: detail(price(row.price_kopecks), text(record(row.shop).name)),
          },
        ];
      case "organizations":
        return [{ ...base, label: label(row.org_type), verified: row.verified === true }];
      case "channels":
        return [{ ...base, details: detail(owner(row.owner)) }];
      case "events":
        return [
          {
            ...base,
            label: label(row.event_type),
            details: detail(date(row.starts_at), text(row.location), owner(row.organizer)),
          },
        ];
      case "qa":
      case "stories":
        return [
          { ...base, details: detail(owner(row.author), date(row.published_at || row.created_at)) },
        ];
      case "video":
        return [
          {
            ...base,
            details: detail(
              owner(row.author),
              count(row.views) !== null ? `Просмотры: ${count(row.views)}` : "",
              count(row.likes) !== null ? `Лайки: ${count(row.likes)}` : "",
            ),
          },
        ];
    }
  });
  return { items, failed: result.items.length > 0 && items.length === 0 };
}
