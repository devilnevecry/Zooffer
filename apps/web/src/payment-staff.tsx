import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, formatDate, type Model, params, refresh, t, take } from "./client";
import { Badge, Busy, Remote, useAction } from "./ui";

function Handle({ record: r, admin }: { record: Model<"StaffCase">; admin: boolean }) {
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={(e) => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        void action.run(async () => {
          const reason = String(data.get("reason"));
          if (admin && r.amount)
            await take(
              api.POST("/api/v1/staff/billing/help/{item}/refund", {
                ...params(r.id),
                body: { amount: r.amount, approved: data.get("decision") === "yes", reason },
              }),
            );
          else if (!admin)
            await take(
              api.PUT("/api/v1/staff/billing/help/{item}", {
                ...params(r.id),
                body: {
                  prepare: data.get("decision") === "yes",
                  message: String(data.get("reply")),
                  reason,
                },
              }),
            );
          refresh("staff", "help", "billing");
        });
      }}
    >
      <div className="row between">
        <strong>{formatDate(r.created_at)}</strong>
        <Badge state={r.status} />
      </div>
      <p className="body-text">{r.body}</p>
      {r.invoice_id && (
        <>
          <code>{r.invoice_id}</code>
          <strong>
            {r.amount} XTR ·{" "}
            {r.refunded
              ? t("Возвращено", "Refunded")
              : r.paid
                ? t("Чек подтверждён", "Receipt verified")
                : t("Нет чека", "No receipt")}
          </strong>
        </>
      )}
      {r.reply && <p>{r.reply}</p>}
      {r.status === "uncertain" ? (
        <p className="notice">
          {t(
            "Нужна сверка с транзакциями Telegram. Не повторяйте перевод.",
            "Review Telegram transactions. Do not resubmit.",
          )}
        </p>
      ) : (
        <>
          <label>
            {t("Решение по обращению", "Case decision")}
            <select name="decision" required defaultValue="">
              <option value="">{t("Выберите", "Choose")}</option>
              <option value="no">
                {admin
                  ? t("Отклонить возврат", "Decline refund")
                  : t("Ответить и закрыть", "Reply and close")}
              </option>
              {r.paid && !r.refunded && (
                <option value="yes">
                  {admin
                    ? t("Вернуть Stars", "Refund Stars")
                    : t("Подготовить возврат", "Prepare refund")}
                </option>
              )}
            </select>
          </label>
          {!admin && (
            <label>
              {t("Ответ пользователю", "Reply to user")}
              <textarea rows={3} name="reply" minLength={3} maxLength={600} required />
            </label>
          )}
          <label>
            {t("Обоснование решения", "Decision rationale")}
            <input name="reason" minLength={3} maxLength={180} required />
          </label>
          {admin && (
            <label className="tick">
              <input type="checkbox" required />
              {t(
                "Сверены чек, сумма и решение. Подтверждённый возврат необратим.",
                "Receipt, amount and decision checked. A confirmed refund is irreversible.",
              )}
            </label>
          )}
          <Busy busy={action.busy}>
            {admin ? t("Выполнить решение", "Apply decision") : t("Передать решение", "Submit decision")}
          </Busy>
        </>
      )}
      {action.feedback}
    </form>
  );
}
export function PaymentDesk({ admin = false }: { admin?: boolean }) {
  const queue = useQuery({
    queryKey: ["staff", "billing", admin],
    queryFn: () => take(api.GET("/api/v1/staff/billing/help")),
    refetchInterval: 15000,
  });
  return (
    <>
      <h2>
        {admin
          ? t("Подтверждение возвратов", "Refund decisions")
          : t("Поддержка платежей", "Payment support")}
      </h2>
      <Remote query={queue}>
        {(items) =>
          items.length ? (
            items.map((v) => <Handle record={v} admin={admin} key={v.id} />)
          ) : (
            <p>{t("Нет открытых обращений.", "No open cases.")}</p>
          )
        }
      </Remote>
      {admin && <Reconcile />}
    </>
  );
}
function Reconcile() {
  const action = useAction();
  const [result, show] = useState<Model<"ReconcileResult">>();
  const issues = useQuery({
    queryKey: ["staff", "issues"],
    queryFn: () => take(api.GET("/api/v1/staff/billing/issues")),
  });
  return (
    <details className="panel">
      <summary>{t("Сверка Stars", "Stars reconciliation")}</summary>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          const d = new FormData(event.currentTarget);
          void action.run(async () => {
            show(
              await take(
                api.POST("/api/v1/staff/billing/reconcile", {
                  body: { offset: Number(d.get("offset")), reason: String(d.get("reason")) },
                }),
              ),
            );
            refresh("staff");
          });
        }}
      >
        <p>
          {t(
            "Загружается до 100 транзакций за раз. Пропавшие оплаты требуют проверки чека.",
            "Scan up to 100 transactions at a time. Missing payments require receipt review.",
          )}
        </p>
        <label>
          {t("Смещение", "Offset")}
          <input type="number" name="offset" defaultValue={0} min={0} required />
        </label>
        <label>
          {t("Причина сверки", "Reconciliation reason")}
          <input name="reason" minLength={3} maxLength={180} required />
        </label>
        <Busy busy={action.busy}>{t("Запросить сверку", "Run reconciliation")}</Busy>
        {result && (
          <p role="status">
            {t("Получено", "Fetched")} {result.fetched} · {t("Проверено", "Examined")} {result.examined}{" "}
            · {t("Записано", "Recorded")} {result.recorded} · {t("Следующее смещение", "Next offset")}{" "}
            {result.next_offset}
          </p>
        )}
        {action.feedback}
      </form>
      <h3>{t("Расхождения", "Discrepancies")}</h3>
      <Remote query={issues}>
        {(items) =>
          items.length ? (
            items.map((v) => <ResolveIssue record={v} key={v.id} />)
          ) : (
            <p>{t("Открытых расхождений нет.", "No open discrepancies.")}</p>
          )
        }
      </Remote>
    </details>
  );
}
function ResolveIssue({ record: r }: { record: Model<"Issue"> }) {
  const action = useAction();
  const reason: Record<string, string> = {
    changed_replay: t("Изменённое повторное событие", "Conflicting replay"),
    unmatched: t("Событие без соответствия", "Unmatched event"),
    unapproved: t("Нет подходящего подтверждения", "No eligible pre-checkout"),
    conflict: t("Данные расходятся", "Mismatched details"),
    uncertain: t("Результат неизвестен", "Uncertain outcome"),
  };
  return (
    <form
      className="stack comment"
      onSubmit={(event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        void action.run(async () => {
          await take(
            api.POST("/api/v1/staff/billing/issues/{item}/resolve", {
              ...params(r.id),
              body: { reference: String(data.get("reference")), reason: String(data.get("reason")) },
            }),
          );
          refresh("staff");
        });
      }}
    >
      <strong>{reason[r.reason] ?? r.reason}</strong>
      <small>
        {formatDate(r.created_at)} · {r.kind} · {r.amount ?? "—"}
      </small>
      <code>{r.invoice_id ?? r.id}</code>
      <p>
        {t(
          "Закрывайте только после проверки у провайдера. Эта запись не меняет баланс и доступ.",
          "Verify with the provider before resolving. This record has no effect on balance or access.",
        )}
      </p>
      <label>
        {t("Код подтверждения сверки", "Reconciliation record")}
        <input name="reference" pattern="(?:[a-zA-Z0-9_]|-){4,48}" required />
      </label>
      <label>
        {t("Основание закрытия", "Resolution reason")}
        <input name="reason" minLength={5} maxLength={180} required />
      </label>
      {action.feedback}
      <Busy busy={action.busy}>{t("Закрыть расхождение", "Resolve discrepancy")}</Busy>
    </form>
  );
}
