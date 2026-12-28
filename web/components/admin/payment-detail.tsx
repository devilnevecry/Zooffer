"use client";

import Link from "next/link";
import { useState } from "react";

import { useAuth } from "../auth-provider";
import { Modal } from "../modal";
import { api, ClientApiError } from "@/lib/client";
import { formatDateTime, formatPaymentAmount } from "@/lib/format";
import type { AdminPaymentDetail } from "@/lib/types";

const statusLabels: Record<string, string> = {
  created: "Создан",
  pending: "Ожидает",
  paid: "Оплачен",
  canceled: "Отменён",
  refunded: "Возврат",
  failed: "Ошибка",
};

export function PaymentDetail({ initial }: { initial: AdminPaymentDetail }) {
  const { user } = useAuth();
  const [detail, setDetail] = useState(initial);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const [checked, setChecked] = useState(false);
  const [uncertain, setUncertain] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const canWrite = user?.role === "superadmin" && user.mfa_verified === true;
  const order = detail.order;
  const canRefund =
    canWrite &&
    detail.can_refund === true &&
    detail.refund_status !== "pending" &&
    order.status === "paid" &&
    !uncertain;
  const reload = async () => {
    try {
      const updated = await api<AdminPaymentDetail>(`/api/v1/admin/payments/${order.public_id}`);
      setDetail(updated);
      return updated;
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : "Не удалось загрузить статус заказа.");
      return null;
    }
  };
  const reconcile = async () => {
    if (!canWrite || busy || detail.refund_status !== "pending" || order.currency !== "XTR") return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const updated = await api<AdminPaymentDetail>(
        `/api/v1/admin/payments/${order.public_id}/reconcile-refund`,
        { method: "POST" },
      );
      setDetail(updated);
      setMessage(
        updated.refund_status === "succeeded"
          ? "Сверка подтвердила исходящий возврат в Telegram. Новый запрос возврата не отправлялся."
          : "Сверка завершена; проверяйте статус. Новый возврат не запрашивался.",
      );
      await reload();
    } catch (err) {
      setError(
        err instanceof ClientApiError && err.status === 422
          ? "Подтверждение в истории Telegram не найдено. Возврат остаётся на проверке; новый запрос не отправлялся."
          : "Не удалось сверить историю Telegram. Новый возврат не запрашивался.",
      );
      await reload();
    } finally {
      setBusy(false);
    }
  };
  const refund = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!canRefund || busy || !checked || reason.trim().length < 3) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const updated = await api<AdminPaymentDetail>(
        `/api/v1/admin/payments/${order.public_id}/refund`,
        {
          method: "POST",
          body: { reason: reason.trim() },
        },
      );
      setDetail(updated);
      setMessage(
        updated.refund_status === "succeeded" || updated.order.status === "refunded"
          ? "Провайдер подтвердил возврат. Доступ рассчитывается по действующим оплаченным периодам."
          : "Запрос принят; проверяйте состояние возврата.",
      );
      setOpen(false);
      await reload();
    } catch {
      setOpen(false);
      setUncertain(true);
      setError(
        "Возврат не подтверждён. Не повторяйте запрос; запрашиваем состояние заказа для сверки.",
      );
      await reload();
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="account-head">
        <div>
          <span className="eyebrow">Биллинг</span>
          <h1>Платёж</h1>
          <p className="muted">Заказ {order.public_id}. Детали и события платёжного провайдера.</p>
        </div>
        <Link href="/admin/payments" className="btn btn-ghost btn-sm">
          К списку
        </Link>
      </div>

      <section className="section">
        <dl className="checkout-summary">
          <div>
            <dt>Тариф</dt>
            <dd>{order.plan_code}</dd>
          </div>
          <div>
            <dt>Сумма</dt>
            <dd>{formatPaymentAmount(order.amount_kopecks, order.currency)}</dd>
          </div>
          <div>
            <dt>Статус</dt>
            <dd>{statusLabels[order.status] ?? order.status}</dd>
          </div>
          <div>
            <dt>Провайдер</dt>
            <dd>{order.provider}</dd>
          </div>
          <div>
            <dt>ID у провайдера</dt>
            <dd>{detail.payment_id ?? "—"}</dd>
          </div>
          <div>
            <dt>Создан</dt>
            <dd>{formatDateTime(order.created_at)}</dd>
          </div>
          <div>
            <dt>Оплачен</dt>
            <dd>{order.paid_at ? formatDateTime(order.paid_at) : "—"}</dd>
          </div>
        </dl>

        {order.demo && (
          <p className="tg-hint">Демонстрационный заказ. Реальных списаний по нему не было.</p>
        )}

        {order.provider === "crypto" && (
          <p className="notice warn">
            Ручное подтверждение крипто-оплаты недоступно. Для цифровых товаров используется
            Telegram Stars, когда платёжный провайдер подключён.
          </p>
        )}
        {detail.refund_status === "pending" && (
          <p className="notice warn" role="status">
            Возврат ожидает подтверждения провайдера. Повторный запрос недоступен.
          </p>
        )}
        {detail.refund_status === "succeeded" && (
          <p className="notice" role="status">
            Возврат подтверждён.
          </p>
        )}
        {uncertain && (
          <p className="notice warn">
            В этом сеансе был неопределённый ответ. Повторный запрос возврата отключён; необходима
            сверка.
          </p>
        )}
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
        <div className="btn-row">
          <button
            className="btn btn-secondary btn-sm"
            type="button"
            disabled={busy}
            onClick={() => void reload()}
          >
            Обновить статус
          </button>
          {canWrite && detail.refund_status === "pending" && order.currency === "XTR" && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={busy}
              onClick={() => void reconcile()}
            >
              Проверить статус в Telegram
            </button>
          )}
          {canRefund && (
            <button
              type="button"
              className="btn btn-danger btn-sm"
              disabled={busy}
              onClick={() => {
                setReason("");
                setChecked(false);
                setOpen(true);
              }}
            >
              Запросить возврат
            </button>
          )}
        </div>
        {!canWrite && order.status === "paid" && (
          <p className="muted small">
            Решение о возврате доступно только суперадминистратору с подтверждённой 2FA.
          </p>
        )}
        <Modal
          open={open}
          onClose={() => {
            if (!busy) setOpen(false);
          }}
          title="Подтвердить запрос возврата"
        >
          <form onSubmit={refund}>
            <p className="modal-lead">
              После отправки провайдеру отмена может быть невозможна. Не повторяйте операцию при
              неопределённом ответе. Доступ к подписке рассчитывается по оставшимся оплаченным
              периодам.
            </p>
            <dl className="detail-list stars-review-facts">
              <div>
                <dt>Заказ</dt>
                <dd>{order.public_id}</dd>
              </div>
              <div>
                <dt>Сумма</dt>
                <dd>{formatPaymentAmount(order.amount_kopecks, order.currency)}</dd>
              </div>
              <div>
                <dt>Идентификатор оплаты</dt>
                <dd>{detail.payment_id ?? "—"}</dd>
              </div>
            </dl>
            <div className="field">
              <label htmlFor="refund-reason">Причина возврата</label>
              <textarea
                id="refund-reason"
                className="textarea"
                rows={3}
                required
                minLength={3}
                maxLength={400}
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
                required
                disabled={busy}
              />
              Сумма и заказ сверены. Подтверждаю запрос возврата.
            </label>
            <div className="btn-row">
              <button
                type="submit"
                className="btn btn-danger"
                disabled={busy || !checked || reason.trim().length < 3}
              >
                {busy ? "Отправляем запрос…" : "Подтвердить запрос возврата"}
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                disabled={busy}
                onClick={() => setOpen(false)}
              >
                Отмена
              </button>
            </div>
          </form>
        </Modal>
      </section>

      <section className="section">
        <div className="section-head">
          <div>
            <span className="eyebrow">События</span>
            <h2>Уведомления провайдера</h2>
          </div>
        </div>
        <div className="admin-table-scroll">
          <table className="admin-table">
            <thead>
              <tr>
                <th>Событие</th>
                <th>Статус</th>
                <th>Подпись</th>
                <th>Обработано</th>
                <th>Ошибка</th>
              </tr>
            </thead>
            <tbody>
              {detail.events.map((event) => (
                <tr key={`${event.provider_event_id}-${event.created_at}`}>
                  <td>
                    {event.event_type}
                    <small className="admin-table-sub">{event.provider_event_id}</small>
                  </td>
                  <td>{event.status}</td>
                  <td>{event.signature_valid ? "Проверена" : "Не проверена"}</td>
                  <td>{event.processed_at ? formatDateTime(event.processed_at) : "—"}</td>
                  <td>{event.error ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {detail.events.length === 0 && (
          <p className="muted small">Событий пока нет: платёж ещё не подтверждён.</p>
        )}
      </section>
    </>
  );
}
