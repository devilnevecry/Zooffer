import { useQuery } from "@tanstack/react-query";
import { hasWebviewProxy, postEvent } from "@tma.js/bridge";
import { Bookmark, Check, CircleHelp, ReceiptText, Star } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, formatDate, type Model, params, refresh, t, take } from "./client";
import { Badge, Busy, Confirm, Remote, Title, useAction } from "./ui";

type Plan = Model<"Plan">;
const planQuery = {
  queryKey: ["billing"],
  queryFn: () => take(api.GET("/api/v1/billing")),
  staleTime: 0,
};
const states = () => ({
  open: t("Ожидает оплаты", "Awaiting payment"),
  prechecked: t("Ожидаем чек", "Waiting for receipt"),
  uncertain: t("Требуется сверка", "Needs reconciliation"),
  paid: t("Оплачено", "Paid"),
  refunded: t("Возвращено", "Refunded"),
  cancelled: t("Отменено", "Cancelled"),
  expired: t("Срок истёк", "Expired"),
});

export function Plus() {
  const query = useQuery({ ...planQuery, refetchInterval: 8000 });
  return (
    <>
      <Title back="/app/settings">Zooffer Plus</Title>
      <Remote query={query}>
        {(plan) => (
          <>
            <Subscription plan={plan} />
            <Link className="button" to="/app/plus/help">
              <CircleHelp />
              {t("Помощь и возвраты", "Help and refunds")}
            </Link>
            <section className="panel stack">
              <h2 className="row">
                <ReceiptText />
                {t("Счета и чеки", "Invoices and receipts")}
              </h2>
              {plan.recent.length ? (
                plan.recent.map((inv) => (
                  <article className="stack comment" key={inv.id}>
                    <div className="row between">
                      <strong>
                        {inv.amount} XTR · {inv.days} {t("дней", "days")}
                      </strong>
                      <span className="badge">{states()[inv.status]}</span>
                    </div>
                    <small>
                      {formatDate(inv.paid_at ?? inv.created_at)} · {inv.terms}
                    </small>
                    <code>{inv.id}</code>
                  </article>
                ))
              ) : (
                <p>{t("Счетов пока нет.", "No invoices yet.")}</p>
              )}
            </section>
          </>
        )}
      </Remote>
    </>
  );
}
function Subscription({ plan: p }: { plan: Plan }) {
  const action = useAction();
  const [key, renew] = useState(() => crypto.randomUUID());
  const pending = p.recent.find((inv) => ["open", "prechecked", "uncertain"].includes(inv.status));
  const current = p.current;
  const testing = p.mode === "simulated";
  return (
    <section className="panel stack plus-panel">
      <span className="stamp">
        <Star />
      </span>
      <h2>{t("Сохранённые фильтры подбора", "Saved discovery filters")}</h2>
      <p>
        {t(
          "Сохраняйте до 30 наборов фильтров для своих питомцев и переключайтесь между ними.",
          "Save up to 30 sets of filters for your pets and switch between them.",
        )}
      </p>
      <p>
        {t(
          "Знакомства, переписка, поиск пропавших и функции безопасности остаются бесплатными. Правила допуска едины для всех.",
          "Introductions, chat, lost pet search and safety tools stay free. Eligibility rules apply to everyone.",
        )}
      </p>
      {p.mode !== "off" && (p.sandbox || testing) && (
        <p className="notice">
          {testing
            ? t(
                "Изолированная проверка. Настоящие Stars не списываются.",
                "Isolated test. No real Stars will be spent.",
              )
            : t(
                "Тестовая сеть Telegram. Проверьте свой тестовый аккаунт.",
                "Telegram test network. Check your test account.",
              )}
        </p>
      )}
      <strong>{t("30 дней без автопродления", "30 days with no automatic renewal")}</strong>
      <small>
        {t(
          "Повторных списаний нет. Новый срок можно оплатить только вручную после завершения текущего.",
          "No repeat charges. Start another term manually after this one ends.",
        )}
      </small>
      {current?.valid_until ? (
        <div className="stack">
          <strong role="status" className="row">
            <Check />
            {p.active
              ? t("Plus действует до", "Plus active until")
              : t("Plus приостановлен до", "Plus paused until")}{" "}
            {formatDate(current.valid_until)}
          </strong>
          {p.active && (
            <Link className="primary" to="/app/discover">
              {t("К подбору", "Discover")}
            </Link>
          )}
          <p>
            {t(
              "Отключение приостанавливает доступ сразу. Его можно вернуть до окончания срока. Для возврата Stars обратитесь в поддержку.",
              "Pausing disables access now. Resume at any time before expiry. Contact support for refunds.",
            )}
          </p>
          <button
            type="button"
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => {
                await take(
                  api.PUT("/api/v1/billing/invoices/{item}/access", {
                    ...params(current.id),
                    body: { enabled: !p.active },
                  }),
                );
                refresh("billing", "saved");
              })
            }
          >
            {p.active ? t("Отключить Plus", "Pause Plus") : t("Вернуть доступ", "Resume Plus")}
          </button>
        </div>
      ) : pending ? (
        <div className="stack">
          <strong role="status">
            {states()[pending.status]} · {pending.amount} XTR
          </strong>
          {pending.status === "open" ? (
            <>
              <small>
                {t("Счёт действует до", "Invoice expires")} {formatDate(pending.expires)}
              </small>
              {pending.link && (
                <button
                  className="primary"
                  type="button"
                  onClick={() => {
                    const link = pending.link;
                    if (!link) return;
                    const slug = link.split("/").at(-1)?.replace(/^\$/, "");
                    if (hasWebviewProxy() && slug) {
                      try {
                        postEvent("web_app_open_invoice", { slug });
                        return;
                      } catch {
                        /* Web clients may require the invoice URL. */
                      }
                    }
                    window.location.assign(link);
                  }}
                >
                  {t("Открыть счёт в Telegram", "Open invoice in Telegram")}
                </button>
              )}
              <Confirm
                title={t("Отменить счёт", "Cancel invoice")}
                busy={action.busy}
                body={t(
                  "Этот счёт перестанет действовать. Вы сможете создать новый.",
                  "This invoice will no longer work. You can create another one.",
                )}
                action={() =>
                  void action.run(async () => {
                    await take(api.POST("/api/v1/billing/invoices/{item}/cancel", params(pending.id)));
                    renew(crypto.randomUUID());
                    refresh("billing");
                  })
                }
              />
            </>
          ) : (
            <p>
              {t(
                "Не оплачивайте повторно. Если статус не меняется, откройте обращение ниже.",
                "Do not pay again. If the status stays the same, contact support below.",
              )}
            </p>
          )}
          <button type="button" onClick={() => refresh("billing")}>
            {t("Проверить статус", "Check status")}
          </button>
        </div>
      ) : p.mode === "off" || p.paused ? (
        <p className="notice">{t("Продажи Plus пока закрыты.", "Plus sales are currently closed.")}</p>
      ) : !p.linked ? (
        <>
          <p>
            {t(
              "Для оплаты Stars привяжите Telegram в настройках через мини-приложение.",
              "To pay with Stars, link Telegram in Settings inside the Mini App.",
            )}
          </p>
          <Link to="/app/settings">{t("Открыть настройки", "Open settings")}</Link>
        </>
      ) : !p.available ? (
        <p>
          {t("Покупка недоступна для этого аккаунта.", "Purchasing is unavailable on this account.")}
        </p>
      ) : (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            void action.run(async () => {
              await take(
                api.POST("/api/v1/billing/invoices", {
                  body: { key, amount: p.price, accepted: true, terms: p.terms },
                }),
              );
              renew(crypto.randomUUID());
              refresh("billing");
            });
          }}
        >
          <strong>
            {p.price} XTR · {t("разово", "one time")}
          </strong>
          <label className="tick">
            <input type="checkbox" required />
            {t(
              "Принимаю условия разовой оплаты на 30 дней",
              "I agree to a one-time payment for 30 days",
            )}{" "}
            · {p.terms}
          </label>
          <Busy busy={action.busy}>
            {testing
              ? t("Создать тестовый счёт", "Create test invoice")
              : t("Создать счёт", "Create invoice")}
          </Busy>
        </form>
      )}
      {action.feedback}
    </section>
  );
}

export function PaymentHelp() {
  const query = useQuery(planQuery);
  const history = useQuery({
    queryKey: ["help"],
    queryFn: () => take(api.GET("/api/v1/billing/help")),
    refetchInterval: 15000,
  });
  const [key, renew] = useState(() => crypto.randomUUID());
  const action = useAction();
  return (
    <>
      <Title back="/app/plus">{t("Помощь и возвраты", "Help and refunds")}</Title>
      <section className="panel stack">
        <h2>/paysupport</h2>
        <p>
          {t(
            "Если Stars списаны и доступа нет, не платите снова. Выберите счёт и опишите проблему. Не указывайте коды и платёжные данные.",
            "If you paid but have no access, do not pay again. Choose an invoice and describe the issue. Never include codes or payment details.",
          )}
        </p>
        <p>
          {t(
            "Подтверждённый возврат прекращает доступ по этому счёту. Ответ и статус появятся здесь.",
            "A confirmed refund ends access for that term. Replies and status appear here.",
          )}
        </p>
        <Remote query={query}>
          {(plan) => (
            <form
              className="stack"
              onSubmit={(e) => {
                e.preventDefault();
                const form = e.currentTarget;
                const d = new FormData(form);
                void action.run(
                  async () => {
                    await take(
                      api.POST("/api/v1/billing/help", {
                        body: {
                          key,
                          invoice_id: String(d.get("invoice")) || null,
                          body: String(d.get("body")),
                        },
                      }),
                    );
                    renew(crypto.randomUUID());
                    form.reset();
                    refresh("help");
                  },
                  t("Обращение зарегистрировано.", "Request recorded."),
                );
              }}
            >
              <label>
                {t("Счёт", "Invoice")}
                <select name="invoice">
                  <option value="">{t("Общий вопрос", "General question")}</option>
                  {plan.recent.map((v) => (
                    <option key={v.id} value={v.id}>
                      {formatDate(v.created_at)} · {v.amount} XTR · {v.id.slice(0, 6)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t("Вопрос или просьба о возврате", "Question or refund request")}
                <textarea name="body" minLength={5} maxLength={800} rows={5} required />
              </label>
              {action.feedback}
              <Busy busy={action.busy}>{t("Отправить обращение", "Submit request")}</Busy>
            </form>
          )}
        </Remote>
      </section>
      <h2>{t("Ваши обращения", "Your requests")}</h2>
      <Remote query={history}>
        {(items) =>
          items.length ? (
            items.map((r) => (
              <article key={r.id} className="panel stack">
                <div className="row between">
                  <small>{formatDate(r.updated_at)}</small>
                  <Badge state={r.status} />
                </div>
                <p className="body-text">{r.body}</p>
                {r.reply && <p className="notice">{r.reply}</p>}
              </article>
            ))
          ) : (
            <p>{t("Пока нет обращений.", "No requests yet.")}</p>
          )
        }
      </Remote>
    </>
  );
}

export function SavedFilters({
  pet,
  goal,
  breed,
  size,
  local,
  apply,
}: {
  pet: string;
  goal: Model<"Goal">;
  breed: string;
  size: Model<"Size"> | "";
  local: boolean;
  apply: (saved: Model<"Saved">) => void;
}) {
  const action = useAction();
  const [key, renew] = useState(() => crypto.randomUUID());
  const plan = useQuery(planQuery);
  const saved = useQuery({
    queryKey: ["saved"],
    queryFn: () => take(api.GET("/api/v1/plus/filters")),
    enabled: !!plan.data?.active,
    staleTime: 0,
  });
  if (!plan.data?.active)
    return (
      <Link to="/app/plus">
        <Bookmark />
        {t("Сохранённые фильтры · Plus", "Saved filters · Plus")}
      </Link>
    );
  return (
    <section className="stack">
      <h3>{t("Мои фильтры", "My filters")}</h3>
      <Remote query={saved}>
        {(items) => (
          <>
            {items
              .filter((v) => v.pet_id === pet && v.goal === goal)
              .map((v) => (
                <div className="row" key={v.id}>
                  <button type="button" onClick={() => apply(v)}>
                    {v.name}
                  </button>
                  <button
                    type="button"
                    className="link"
                    onClick={() =>
                      void action.run(async () => {
                        await take(api.DELETE("/api/v1/plus/filters/{item}", params(v.id)));
                        refresh("saved");
                      })
                    }
                  >
                    {t("Удалить", "Delete")}
                  </button>
                </div>
              ))}
          </>
        )}
      </Remote>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const name = String(new FormData(form).get("name"));
          void action.run(
            async () => {
              await take(
                api.POST("/api/v1/plus/filters", {
                  body: {
                    key,
                    name,
                    pet_id: pet,
                    goal,
                    local,
                    breed: breed || null,
                    size: size || null,
                  },
                }),
              );
              form.reset();
              renew(crypto.randomUUID());
              refresh("saved");
            },
            t("Фильтр сохранён.", "Filter saved."),
          );
        }}
      >
        <label>
          {t("Название фильтра", "Filter name")}
          <input name="name" required maxLength={40} />
        </label>
        <small>
          {t("Сохранится последний применённый набор.", "Saves the most recently applied filters.")}
        </small>
        {action.feedback}
        <Busy busy={action.busy}>{t("Сохранить фильтр", "Save filter")}</Busy>
      </form>
    </section>
  );
}
