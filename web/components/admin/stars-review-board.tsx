"use client";

import { useState } from "react";
import { api, ClientApiError } from "@/lib/client";
import { formatDateTime } from "@/lib/format";
import { Modal } from "../modal";
import { useAuth } from "../auth-provider";

type ReviewFilter = "open" | "resolved";
type ReviewAction = "refund" | "resolve";

export type StarsReview = {
  event_id: string;
  order_id: string | null;
  charge_id: string;
  currency: string;
  total_amount: number;
  reason: string;
  refund_state: "not_requested" | "pending" | "succeeded" | "matched";
  can_refund: boolean;
  can_resolve: boolean;
  created_at: string;
};
export type StarsReviewList = { items: StarsReview[] };
const stateLabels: Record<StarsReview["refund_state"], string> = {
  not_requested: "Требуется проверка",
  pending: "Возврат ожидает подтверждения",
  succeeded: "Возврат подтверждён",
  matched: "Сопоставлено с заказом",
};
const FILTER_LABELS: Record<ReviewFilter, string> = { open: "Открытые", resolved: "Закрытые" };
function amount(item: StarsReview) {
  return `${new Intl.NumberFormat("ru-RU").format(item.total_amount)} ${item.currency}`;
}

export function StarsReviewBoard({ initial }: { initial: StarsReviewList | null }) {
  const { user } = useAuth();
  const canWrite = user?.role === "superadmin" && user.mfa_verified === true;
  const [filter, setFilter] = useState<ReviewFilter>("open");
  const [items, setItems] = useState(initial?.items ?? []);
  const [failed, setFailed] = useState(initial === null);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState<{ item: StarsReview; action: ReviewAction } | null>(null);
  const [reason, setReason] = useState("");
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [blocked, setBlocked] = useState<string[]>([]);

  const reload = async (next: ReviewFilter, preserveMessage = false) => {
    if (!preserveMessage) {
      setMessage("");
      setError("");
    }
    setLoading(true);
    setFailed(false);
    try {
      const data = await api<StarsReviewList>(
        `/api/v1/admin/stars-reviews?status=${next}&limit=100`,
      );
      setItems(data.items);
      setFilter(next);
      setBlocked((previous) =>
        previous.filter(
          (id) =>
            !data.items.some(
              (item) => item.event_id === id && item.refund_state !== "pending" && !item.can_refund,
            ),
        ),
      );
      return data;
    } catch (err) {
      setItems([]);
      setFailed(true);
      setError(
        err instanceof ClientApiError
          ? err.message
          : "Не удалось загрузить очередь. Повторите попытку.",
      );
      return null;
    } finally {
      setLoading(false);
    }
  };
  const openAction = (item: StarsReview, action: ReviewAction) => {
    if (!canWrite || busy || loading || blocked.includes(item.event_id)) return;
    if (
      action === "refund" &&
      (!item.can_refund || item.refund_state !== "not_requested" || item.currency !== "XTR")
    )
      return;
    if (action === "resolve" && !item.can_resolve) return;
    setActive({ item, action });
    setReason("");
    setChecked(false);
    setError("");
  };
  const reconcile = async (item: StarsReview) => {
    if (!canWrite || busy || loading || item.refund_state !== "pending") return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api<StarsReview>(
        `/api/v1/admin/stars-reviews/${encodeURIComponent(item.event_id)}/reconcile`,
        { method: "POST" },
      );
      setMessage(
        `Результат сверки: ${stateLabels[result.refund_state] ?? result.refund_state}. Новый возврат не запрашивался.`,
      );
      await reload(filter, true);
    } catch (err) {
      setError(
        err instanceof ClientApiError && err.status === 422
          ? "Подтверждение в истории Telegram не найдено. Возврат остаётся на проверке; новый запрос не отправлялся."
          : "Не удалось сверить историю Telegram. Новый возврат не запрашивался.",
      );
      await reload(filter, true);
    } finally {
      setBusy(false);
    }
  };
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!active || !canWrite || busy || !checked || reason.trim().length < 3) return;
    const { item, action } = active;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api<StarsReview>(
        `/api/v1/admin/stars-reviews/${encodeURIComponent(item.event_id)}/${action}`,
        {
          method: "POST",
          body: { reason: reason.trim() },
        },
      );
      setActive(null);
      setItems((rows) => rows.map((row) => (row.event_id === item.event_id ? result : row)));
      setMessage(
        `Получен статус: ${stateLabels[result.refund_state] ?? result.refund_state}. Проверяйте запись в очереди.`,
      );
      await reload(filter, true);
    } catch (err) {
      setActive(null);
      if (action === "refund") {
        // The provider may have received the request despite a client/transport error.
        // Do not re-enable the refund automatically even if a stale list still says open.
        setBlocked((previous) => [...new Set([...previous, item.event_id])]);
        setError(
          "Возврат не подтверждён. Запрашиваем состояние очереди; не повторяйте платёжную операцию вручную.",
        );
      } else {
        setError(err instanceof ClientApiError ? err.message : "Не удалось закрыть проверку.");
      }
      await reload(filter, true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="community-block stars-review" aria-labelledby="stars-review-title">
      <div className="community-block-heading">
        <h2 id="stars-review-title">Очередь проверки Stars</h2>
        <span>Только проверенные сеансы сотрудников</span>
      </div>
      <p className="notice">
        Это записи для сверки, а не подтверждённые заказы. Не активируйте подписку вручную. Закрытие
        сопоставленной записи не переводит деньги. Возврат можно запросить только для подлинной
        несопоставленной оплаты XTR, если сервер разрешает действие.
      </p>
      <div className="btn-row" role="group" aria-label="Статус очереди">
        {Object.entries(FILTER_LABELS).map(([value, label]) => (
          <button
            key={value}
            type="button"
            className={`btn btn-sm ${filter === value ? "btn-primary" : "btn-secondary"}`}
            aria-pressed={filter === value}
            disabled={busy || loading}
            onClick={() => void reload(value as ReviewFilter)}
          >
            {label}
          </button>
        ))}
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={busy || loading}
          onClick={() => void reload(filter)}
        >
          Обновить
        </button>
      </div>
      {message && (
        <p className="notice" role="status">
          {message}
        </p>
      )}
      {error && (
        <p className="notice warn" role="alert">
          {error}
        </p>
      )}
      {loading ? (
        <p role="status">Загружаем очередь…</p>
      ) : failed ? (
        <div className="community-empty">
          <h3>Очередь недоступна</h3>
          <p>Проверьте права, сеанс 2FA и соединение.</p>
        </div>
      ) : items.length === 0 ? (
        <div className="community-empty">
          <h3>Нет записей с выбранным статусом</h3>
        </div>
      ) : (
        <ul className="community-grid">
          {items.map((item) => (
            <li key={item.event_id} className="community-card">
              <div className="community-card-meta">
                <span
                  className={`community-tag${item.refund_state === "pending" ? " attention" : ""}`}
                >
                  {stateLabels[item.refund_state] ?? item.refund_state}
                </span>
              </div>
              <h3>{amount(item)}</h3>
              <p className="community-description">{item.reason}</p>
              <dl className="detail-list stars-review-facts">
                <div>
                  <dt>Событие</dt>
                  <dd>{item.event_id}</dd>
                </div>
                <div>
                  <dt>Идентификатор оплаты</dt>
                  <dd>{item.charge_id}</dd>
                </div>
                <div>
                  <dt>Заказ</dt>
                  <dd>{item.order_id ?? "Не сопоставлен"}</dd>
                </div>
                <div>
                  <dt>Получено</dt>
                  <dd>{formatDateTime(item.created_at)}</dd>
                </div>
              </dl>
              {item.refund_state === "pending" && (
                <p className="notice warn">
                  Не повторяйте запрос возврата. Дождитесь подтверждения или сверки с провайдером.
                </p>
              )}
              {blocked.includes(item.event_id) && (
                <p className="notice warn">
                  Предыдущий запрос не подтверждён в этом сеансе. Повторный возврат отключён;
                  требуется сверка.
                </p>
              )}
              {canWrite && filter === "open" ? (
                <div className="btn-row">
                  {item.can_refund &&
                    item.currency === "XTR" &&
                    item.refund_state === "not_requested" && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        disabled={busy || loading || blocked.includes(item.event_id)}
                        onClick={() => openAction(item, "refund")}
                      >
                        Запросить возврат Stars
                      </button>
                    )}
                  {item.refund_state === "pending" && item.currency === "XTR" && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={busy || loading}
                      onClick={() => void reconcile(item)}
                    >
                      Проверить статус в Telegram
                    </button>
                  )}
                  {item.can_resolve && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      disabled={busy || loading || blocked.includes(item.event_id)}
                      onClick={() => openAction(item, "resolve")}
                    >
                      Закрыть сверку
                    </button>
                  )}
                </div>
              ) : (
                filter === "open" && (
                  <p className="muted small">
                    Доступен просмотр. Решения принимаются суперадминистратором с подтверждённой
                    2FA.
                  </p>
                )
              )}
            </li>
          ))}
        </ul>
      )}
      <Modal
        open={Boolean(active)}
        onClose={() => {
          if (!busy) setActive(null);
        }}
        title={active?.action === "refund" ? "Подтвердить запрос возврата" : "Закрыть сверку"}
      >
        {active && (
          <form onSubmit={submit}>
            <p className="modal-lead">
              {active.action === "refund"
                ? "После передачи запроса провайдеру отмена может быть невозможна. Не запрашивайте возврат повторно при неопределённом результате."
                : "Это закрывает запись сверки. Деньги не переводятся и подписка не активируется."}
            </p>
            <dl className="detail-list stars-review-facts">
              <div>
                <dt>Сумма</dt>
                <dd>{amount(active.item)}</dd>
              </div>
              <div>
                <dt>Идентификатор оплаты</dt>
                <dd>{active.item.charge_id}</dd>
              </div>
            </dl>
            <div className="field">
              <label htmlFor="stars-review-reason">Обоснование решения</label>
              <textarea
                id="stars-review-reason"
                className="textarea"
                rows={3}
                maxLength={1000}
                required
                minLength={3}
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                disabled={busy}
              />
            </div>
            <label className="check">
              <input
                type="checkbox"
                checked={checked}
                onChange={(event) => setChecked(event.target.checked)}
                disabled={busy}
                required
              />
              {active.action === "refund"
                ? "Сумма и идентификатор сверены, подтверждаю запрос возврата."
                : "Проверил сопоставленный заказ и подтверждаю закрытие сверки."}
            </label>
            <div className="btn-row">
              <button
                className={`btn ${active.action === "refund" ? "btn-danger" : "btn-primary"}`}
                type="submit"
                disabled={busy || !checked || reason.trim().length < 3}
              >
                {busy
                  ? "Отправляем запрос…"
                  : active.action === "refund"
                    ? "Подтвердить запрос возврата"
                    : "Закрыть запись"}
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                disabled={busy}
                onClick={() => setActive(null)}
              >
                Отмена
              </button>
            </div>
          </form>
        )}
      </Modal>
    </section>
  );
}
