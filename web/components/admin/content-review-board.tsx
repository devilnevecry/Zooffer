"use client";

import { useState } from "react";
import { api, ClientApiError } from "@/lib/client";
import { formatDateTime } from "@/lib/format";

export type ContentReview = {
  target_type: string;
  target_public_id: string;
  status: string;
  title: string;
  preview: string | null;
  reason: string | null;
  updated_at: string;
};
export type ContentReviewList = { items: ContentReview[] };
const typeLabels: Record<string, string> = {
  story: "История",
  story_comment: "Комментарий",
  video: "Видео",
  event: "Событие",
  question: "Вопрос",
  answer: "Ответ",
  channel: "Канал",
  channel_post: "Публикация канала",
  lost: "Потерянный питомец",
};
const statusLabels: Record<string, string> = {
  pending: "На проверке",
  approved: "Одобрено",
  rejected: "Отклонено",
};

export function ContentReviewBoard({ initial }: { initial: ContentReviewList | null }) {
  const [items, setItems] = useState(initial?.items ?? []);
  const [status, setStatus] = useState("pending");
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(initial === null);
  const [notice, setNotice] = useState("");
  const [actionId, setActionId] = useState("");
  const key = (item: ContentReview) => `${item.target_type}/${item.target_public_id}`;

  const load = async (filter: string) => {
    if (loading || actionId) return;
    setLoading(true);
    setFailed(false);
    setNotice("");
    setStatus(filter);
    try {
      const result = await api<ContentReviewList>(
        `/api/v1/admin/content-reviews?status=${encodeURIComponent(filter)}&limit=100`,
      );
      setItems(result.items);
    } catch {
      setItems([]);
      setFailed(true);
    } finally {
      setLoading(false);
    }
  };
  return (
    <section className="community-block" aria-labelledby="review-heading">
      <div className="community-block-heading">
        <h2 id="review-heading">Материалы сообщества</h2>
        <span>Требуется проверенный сеанс модератора</span>
      </div>
      <p className="notice">
        Одобрение отмечает материал как проверенный. Черновик остаётся непубличным, пока владелец
        сам не опубликует его. Проверяйте контакты, мошенничество, права на контент и безопасность
        животных.
      </p>
      <div className="btn-row" role="group" aria-label="Статус проверки">
        {Object.entries(statusLabels).map(([value, label]) => (
          <button
            key={value}
            type="button"
            className={`btn btn-sm ${status === value ? "btn-primary" : "btn-secondary"}`}
            aria-pressed={status === value}
            disabled={loading || !!actionId}
            onClick={() => void load(value)}
          >
            {label}
          </button>
        ))}
      </div>
      {notice && (
        <p role="status" className="notice">
          {notice}
        </p>
      )}
      {loading ? (
        <p role="status">Загружаем очередь…</p>
      ) : failed ? (
        <div className="community-empty">
          <h3>Не удалось загрузить очередь</h3>
          <button type="button" className="btn btn-secondary" onClick={() => void load(status)}>
            Повторить
          </button>
        </div>
      ) : items.length === 0 ? (
        <div className="community-empty">
          <h3>Нет материалов с этим статусом</h3>
        </div>
      ) : (
        <div className="review-list">
          {items.map((item) => (
            <article key={key(item)} className="community-card">
              <div className="community-card-meta">
                <span className="community-tag">
                  {typeLabels[item.target_type] ?? item.target_type}
                </span>
                <span className="community-tag">{statusLabels[item.status] ?? item.status}</span>
              </div>
              <h3>{item.title || "Без заголовка"}</h3>
              {item.preview && <p className="community-description">{item.preview}</p>}
              <p className="muted small">{formatDateTime(item.updated_at)}</p>
              {item.reason && <p>Причина: {item.reason}</p>}
              {status === "pending" && (
                <ReviewDecision
                  item={item}
                  waiting={!!actionId}
                  onDecision={(value, action) => {
                    void decideWithReason(item, value, action);
                  }}
                />
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );

  async function decideWithReason(
    item: ContentReview,
    value: string,
    action: "approve" | "reject",
  ) {
    if (value.trim().length < 3 || actionId || loading) return;
    setActionId(key(item));
    setNotice("");
    try {
      const result = await api<ContentReview>(
        `/api/v1/admin/content-reviews/${encodeURIComponent(item.target_type)}/${encodeURIComponent(item.target_public_id)}`,
        {
          method: "POST",
          body: { action, reason: value.trim() },
        },
      );
      setItems((rows) => rows.filter((row) => key(row) !== key(item)));
      setNotice(
        `${result.title || item.title}: ${statusLabels[result.status] ?? "Решение сохранено"}.`,
      );
    } catch (err) {
      setNotice(
        err instanceof ClientApiError ? err.message : "Решение не сохранилось. Попробуйте снова.",
      );
    } finally {
      setActionId("");
    }
  }
}

function ReviewDecision({
  item,
  waiting,
  onDecision,
}: {
  item: ContentReview;
  waiting: boolean;
  onDecision: (reason: string, action: "approve" | "reject") => void;
}) {
  const [reason, setReason] = useState("");
  return (
    <div className="review-decision">
      <label className="field">
        <span>Обоснование решения для «{item.title || "материала"}»</span>
        <textarea
          className="textarea"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          rows={3}
          maxLength={1000}
          disabled={waiting}
          placeholder="Что проверили или что нужно исправить"
        />
      </label>
      <div className="btn-row">
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={waiting || reason.trim().length < 3}
          onClick={() => onDecision(reason, "approve")}
        >
          Одобрить
        </button>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={waiting || reason.trim().length < 3}
          onClick={() => onDecision(reason, "reject")}
        >
          Отклонить
        </button>
      </div>
    </div>
  );
}
