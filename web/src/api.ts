import { useEffect, useState, type FormEvent } from "react";
// Dynamic payloads are normalized at this transport boundary. Feature modules
// additionally use explicit DTO interfaces for high-value API contracts.
export type Row = Record<string, any>;
export interface AuthResponse {
  token: string;
  user: User;
}
export interface AuthConfig {
  email_enabled: boolean;
  telegram_enabled: boolean;
  signups_enabled: boolean;
  matching_enabled: boolean;
  legal_version: string;
}
export interface Pet {
  id: number;
  name: string;
  species: string;
  breed: string;
  sex: string;
  age_months: number;
  city: string;
  bio?: string;
  owner_id: number;
  photo_url?: string | null;
  breeding: boolean;
  health_checked: boolean;
  vaccinated: boolean;
  pedigree: boolean;
  welfare_agreed: boolean;
}
export interface Match {
  id: number;
  pet: Pet;
  other_pet: Pet;
  created_at: string;
}
export interface Message {
  id: number;
  sender_id: number;
  text: string;
  created_at: string;
}
export interface BillingStatus {
  active: boolean;
  plan_code: string | null;
  expires_at: string | null;
  auto_renew: boolean;
  premium_badge: boolean;
  telegram_linked: boolean;
}
export interface Plan {
  code: string;
  title: string;
  description: string;
  price_xtr: number;
  duration_days: number;
}
export interface BillingPlans {
  enabled: boolean;
  plans: Plan[];
}
export interface Preset {
  id: number;
  name: string;
  city: string;
  breed: string;
}
export interface Presets {
  items: Preset[];
  limit: number;
}
export interface TelegramWebApp {
  initData?: string;
  ready?(): void;
  expand?(): void;
  openInvoice?(url: string, cb: (status: string) => void): void;
}
declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

export type User = { id: number; name: string; city: string; role: string };
export type Result = Row | Row[];
const API = "/api";
export const items = (r: Result): Row[] =>
  Array.isArray(r) ? r : (r.items ?? []);
export const t = (v: unknown) => String(v ?? "");
export const fmt = (s: string | number | Date) => {
  try {
    return new Date(s).toLocaleString("ru-RU", {
      dateStyle: "medium",
      timeStyle: "short",
    });
  } catch {
    return "";
  }
};
export const fd = (e: FormEvent<HTMLFormElement>) =>
  Object.fromEntries(new FormData(e.currentTarget));
export let token: string | null = null;
export function setToken(value: string | null) {
  token = value;
  try {
    if (value) sessionStorage.setItem("z.session", value);
    else sessionStorage.removeItem("z.session");
  } catch {
    /* Storage or JSON may be unavailable; continue without persisted state. */
  }
}
try {
  token = sessionStorage.getItem("z.session");
} catch {
  /* Storage or JSON may be unavailable; continue without persisted state. */
}
export async function request<T = any>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  if (body !== undefined && !(body instanceof FormData))
    headers["Content-Type"] = "application/json";
  const r = await fetch(API + path, {
    method,
    headers,
    body:
      body === undefined
        ? undefined
        : body instanceof FormData
          ? body
          : JSON.stringify(body),
    cache: "no-store",
  });
  if (r.status === 401 && token) {
    setToken(null);
    dispatchEvent(new Event("session-expired"));
  }
  if (!r.ok) {
    let x: Row = {};
    try {
      x = await r.json();
    } catch {
      /* Storage or JSON may be unavailable; continue without persisted state. */
    }
    const message =
      typeof x.detail === "string"
        ? x.detail
        : typeof x.message === "string"
          ? x.message
          : "Не получилось выполнить запрос (" + r.status + ").";
    throw new Error(message);
  }
  if (r.status === 204) return null as T;
  return r.json();
}
export function useData<T = any>(path: string | null) {
  const [data, setData] = useState<T | null>(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(!!path),
    [tick, setTick] = useState(0);
  useEffect(() => {
    let cancel = false;
    setError("");
    setData(null);
    if (!path) {
      setLoading(false);
      return;
    }
    setLoading(true);
    request<T>(path)
      .then((x) => {
        if (!cancel) setData(x);
      })
      .catch((e) => {
        if (!cancel) setError(e.message);
      })
      .finally(() => {
        if (!cancel) setLoading(false);
      });
    return () => {
      cancel = true;
    };
  }, [path, tick]);
  return { data, error, loading, reload: () => setTick((x) => x + 1) };
}
export function useSubmit(reload: () => void) {
  const [error, E] = useState(""),
    [busy, B] = useState(false);
  async function act(path: string, method: string, body?: Row) {
    B(true);
    E("");
    try {
      await request(path, method, body);
      reload();
      return true;
    } catch (e) {
      E((e as Error).message);
      return false;
    } finally {
      B(false);
    }
  }
  return { error, busy, act };
}
