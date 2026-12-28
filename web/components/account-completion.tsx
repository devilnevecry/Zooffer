"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAuth } from "./auth-provider";
import { ShieldIcon } from "./icons";
import { api, ClientApiError } from "@/lib/client";
import { needsAccountCompletion, safeNext } from "@/lib/navigation";
import type { AuthResponse, MeResponse, SelfUser } from "@/lib/types";

export function AccountCompletion({
  next = "/account",
  miniApp = false,
}: {
  next?: string;
  miniApp?: boolean;
}) {
  const { user, setSession, logout } = useAuth();
  const router = useRouter();
  const [firstName, setFirstName] = useState(user?.first_name ?? "");
  const [lastName, setLastName] = useState(user?.last_name ?? "");
  const [terms, setTerms] = useState(false);
  const [privacy, setPrivacy] = useState(false);
  const [adult, setAdult] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const mfaRequired = user?.mfa_required === true;

  const proceed = (session: AuthResponse | MeResponse) => {
    setSession(session);
    if (!needsAccountCompletion(session.user) && !miniApp) {
      router.replace(safeNext(next));
      router.refresh();
    }
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!user || busy) return;
    setError("");
    setBusy(true);
    try {
      if (mfaRequired) {
        const session = await api<AuthResponse>("/api/v1/auth/mfa/verify", {
          method: "POST",
          body: { code },
        });
        setCode("");
        proceed(session);
      } else {
        if (!(terms && privacy && adult && firstName.trim())) return;
        await api<SelfUser>("/api/v1/auth/profile", {
          method: "PATCH",
          body: {
            first_name: firstName.trim(),
            last_name: lastName.trim() || null,
            city_id: user.city_id,
            accepted_terms: true,
            accepted_privacy: true,
            confirm_adult: true,
          },
        });
        proceed(await api<MeResponse>("/api/v1/auth/me"));
      }
    } catch (err) {
      setError(
        err instanceof ClientApiError
          ? err.message
          : "Не удалось сохранить данные. Попробуйте снова.",
      );
    } finally {
      setBusy(false);
    }
  };

  const exit = async () => {
    setBusy(true);
    setError("");
    try {
      await logout();
      if (miniApp) {
        window.Telegram?.WebApp?.close();
        router.replace("/");
      } else {
        router.replace("/");
        router.refresh();
      }
    } catch {
      setError("Не удалось выйти. Попробуйте ещё раз.");
    } finally {
      setBusy(false);
    }
  };

  if (!user) return <p role="status">Проверяем сеанс…</p>;
  return (
    <section className={miniApp ? "tg-state completion-panel" : "completion-panel"}>
      <div className="completion-head">
        <span className="completion-mark" aria-hidden="true">
          <ShieldIcon width={26} height={26} />
        </span>
        <div>
          <span className="eyebrow">Безопасность аккаунта</span>
          <h1>{mfaRequired ? "Подтвердите вход" : "Завершите настройку"}</h1>
        </div>
      </div>
      <form onSubmit={submit} className="completion-form">
        {mfaRequired ? (
          <>
            <p>
              Введите шестизначный код из приложения-аутентификатора. Сеанс Telegram сам по себе не
              заменяет второй фактор.
            </p>
            <div className="field">
              <label htmlFor="completion-code">Код подтверждения</label>
              <input
                id="completion-code"
                className="input"
                autoComplete="one-time-code"
                inputMode="numeric"
                pattern="[0-9]{6}"
                maxLength={6}
                value={code}
                onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))}
                required
              />
            </div>
          </>
        ) : (
          <>
            <p>
              Укажите публичное имя и подтвердите условия. Контакты, номер телефона и
              Telegram-данные не отображаются другим пользователям.
            </p>
            <div className="field">
              <label htmlFor="completion-name">Публичное имя *</label>
              <input
                id="completion-name"
                className="input"
                autoComplete="given-name"
                required
                maxLength={80}
                value={firstName}
                onChange={(event) => setFirstName(event.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="completion-last">Фамилия (необязательно)</label>
              <input
                id="completion-last"
                className="input"
                autoComplete="family-name"
                maxLength={80}
                value={lastName}
                onChange={(event) => setLastName(event.target.value)}
              />
            </div>
            <label className="check">
              <input
                type="checkbox"
                checked={adult}
                onChange={(event) => setAdult(event.target.checked)}
                required
              />
              Мне исполнилось 18 лет.
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={terms}
                onChange={(event) => setTerms(event.target.checked)}
                required
              />
              <span>
                Я ознакомился с{" "}
                <Link className="text-link" href="/legal/terms" target="_blank" rel="noopener">
                  условиями использования
                </Link>{" "}
                и принимаю их.
              </span>
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={privacy}
                onChange={(event) => setPrivacy(event.target.checked)}
                required
              />
              <span>
                Я ознакомился с{" "}
                <Link className="text-link" href="/legal/privacy" target="_blank" rel="noopener">
                  политикой конфиденциальности
                </Link>{" "}
                и даю согласие.
              </span>
            </label>
          </>
        )}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button
          type="submit"
          className="btn btn-primary"
          disabled={
            busy ||
            (mfaRequired ? code.length !== 6 : !(terms && privacy && adult && firstName.trim()))
          }
        >
          {busy ? "Проверяем…" : mfaRequired ? "Подтвердить" : "Создать профиль"}
        </button>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void exit()}>
          Выйти из аккаунта
        </button>
      </form>
    </section>
  );
}
