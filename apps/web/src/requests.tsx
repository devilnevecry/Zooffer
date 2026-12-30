import { useQuery } from "@tanstack/react-query";
import { ChevronRight, ClipboardList } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, formatDate, type Model, params, refresh, t, take } from "./client";
import { paths } from "./directory";
import { SafetyTools } from "./feed";
import { Badge, Busy, Empty, Remote, Title, useAction } from "./ui";

type Ticket = Model<"Ticket">;
const direction = (v: Ticket) => (v.incoming ? t("Входящая", "Incoming") : t("Исходящая", "Outgoing"));
export function Requests() {
  const [cursor, page] = useState<string>();
  const query = useQuery({
    queryKey: ["requests", "list", cursor],
    queryFn: () => take(api.GET("/api/v1/requests", { params: { query: { cursor } } })),
    refetchInterval: 15000,
  });
  return (
    <>
      <Title back="/app/inbox">{t("Заявки", "Requests")}</Title>
      <Remote query={query}>
        {(items) => (
          <>
            {cursor && (
              <button type="button" onClick={() => page(undefined)}>
                {t("К началу", "First page")}
              </button>
            )}
            {items.length ? (
              <section className="panel stack">
                {items.map((v) => (
                  <Link key={v.id} className="item" to={`/app/requests/${v.id}`}>
                    <div>
                      <small>
                        {direction(v)} · {formatDate(v.updated_at)}
                      </small>
                      <h2>{v.title}</h2>
                      <Badge state={v.state} />
                    </div>
                    <ChevronRight />
                  </Link>
                ))}
              </section>
            ) : (
              <Empty
                icon={ClipboardList}
                title={t("Заявок пока нет", "No requests yet")}
                text={t(
                  "Здесь появятся входящие обращения и ответы на ваши запросы.",
                  "You'll find incoming requests and replies here.",
                )}
              >
                <Link to="/app/services">{t("Найти услугу", "Find services")}</Link>
              </Empty>
            )}
            {items.length === 50 && (
              <button type="button" onClick={() => page(items.at(-1)?.id)}>
                {t("Ещё", "More")}
              </button>
            )}
          </>
        )}
      </Remote>
    </>
  );
}
function Actions({ item: r }: { item: Ticket }) {
  const action = useAction();
  function change(state: Model<"Change">["state"], name: string, accent = "button") {
    return (
      <button
        type="button"
        className={accent}
        disabled={action.busy}
        onClick={() =>
          void action.run(async () => {
            await take(api.PUT("/api/v1/requests/{item}", { ...params(r.id), body: { state } }));
            refresh("requests", "alerts");
          })
        }
      >
        {name}
      </button>
    );
  }
  return (
    <>
      <div className="row">
        {r.incoming && r.state === "requested" && (
          <>
            {r.eligible &&
              (!r.slot || Date.parse(r.slot) > Date.now()) &&
              change("accepted", t("Принять", "Accept"), "primary")}
            {change("declined", t("Отклонить", "Decline"))}
          </>
        )}
        {r.eligible &&
          r.incoming &&
          r.state === "accepted" &&
          (!r.slot || Date.parse(r.slot) <= Date.now()) &&
          change("performed", t("Отметить выполнение", "Mark fulfilled"), "primary")}
        {r.eligible &&
          !r.incoming &&
          r.state === "performed" &&
          change("completed", t("Подтверждаю выполнение", "Confirm completion"), "primary")}
        {((!r.incoming && r.state === "requested") ||
          r.state === "accepted" ||
          r.state === "performed") &&
          change("cancelled", t("Отменить заявку", "Cancel request"), "danger")}
      </div>
      {action.feedback}
    </>
  );
}
function Reply({ item: r, review = false }: { item: Ticket; review?: boolean }) {
  const [key, renew] = useState(() => crypto.randomUUID());
  const action = useAction();
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const body = { key, body: String(new FormData(form).get("body")) };
        void action.run(async () => {
          if (review) await take(api.POST("/api/v1/requests/{item}/review", { ...params(r.id), body }));
          else await take(api.POST("/api/v1/requests/{item}/notes", { ...params(r.id), body }));
          form.reset();
          renew(crypto.randomUUID());
          refresh("requests", "reviews");
        });
      }}
    >
      <label>
        {review
          ? t("Отзыв об услуге", "Review the service")
          : t("Сообщение по заявке", "Request message")}
        <textarea name="body" minLength={review ? 5 : 1} rows={3} maxLength={600} required />
      </label>
      <small>
        {review
          ? t(
              "После проверки текст станет виден другим владельцам.",
              "Once reviewed this text is visible to other owners.",
            )
          : t("Не передавайте адрес и платёжные данные.", "Leave out addresses and payment details.")}
      </small>
      {action.feedback}
      <Busy busy={action.busy}>
        {review ? t("Отправить на проверку", "Send for review") : t("Отправить", "Send")}
      </Busy>
    </form>
  );
}
function Notes({ item: r }: { item: Ticket }) {
  const [before, page] = useState<string>();
  const open = r.eligible && (r.state === "accepted" || r.state === "performed");
  const query = useQuery({
    queryKey: ["requests", "notes", r.id, before],
    queryFn: () =>
      take(
        api.GET("/api/v1/requests/{item}/notes", {
          params: { path: { item: r.id }, query: { before } },
        }),
      ),
    refetchInterval: open ? 7000 : false,
  });
  return (
    <section className="panel stack">
      <h2>{t("Переписка по заявке", "Request messages")}</h2>
      <Remote query={query}>
        {(messages) => (
          <>
            {messages.length === 50 && (
              <button type="button" onClick={() => page(messages[0]?.id)}>
                {t("Ранее", "Earlier")}
              </button>
            )}
            {messages.map((m) => (
              <div className="comment" key={m.id}>
                <small>
                  {m.mine ? t("Вы", "You") : t("Собеседник", "Other participant")} ·{" "}
                  {formatDate(m.created_at)}
                </small>
                <p className="body-text">{m.body}</p>
                {!m.mine && (
                  <SafetyTools
                    submit={(body) =>
                      take(
                        api.POST("/api/v1/requests/{item}/flag", {
                          params: { path: { item: r.id }, query: { note: m.id } },
                          body,
                        }),
                      )
                    }
                  />
                )}
              </div>
            ))}
            {before && (
              <button type="button" onClick={() => page(undefined)}>
                {t("К новым", "Latest")}
              </button>
            )}
          </>
        )}
      </Remote>
      {open && !before ? (
        <Reply item={r} />
      ) : (
        !open && <p>{t("Переписка завершена.", "Conversation closed.")}</p>
      )}
    </section>
  );
}
export function RequestDetail() {
  const item = useParams().id ?? "";
  const query = useQuery({
    queryKey: ["requests", item],
    queryFn: () => take(api.GET("/api/v1/requests/{item}", params(item))),
    refetchInterval: 9000,
    staleTime: 0,
  });
  return (
    <Remote query={query}>
      {(r) => (
        <>
          <Title back="/app/requests">{t("Заявка", "Request")}</Title>
          <section className="panel stack" key={r.id}>
            <div className="row between">
              <strong>{direction(r)}</strong>
              <Badge state={r.state} />
            </div>
            <h2>{r.title}</h2>
            {r.slot && (
              <strong>
                {formatDate(r.slot)} ·{" "}
                {r.channel === "onsite" ? t("Лично", "In person") : t("В приложении", "In app")}
              </strong>
            )}
            <p className="body-text">{r.body}</p>
            <small>
              {t("Обновлено", "Updated")} · {formatDate(r.updated_at)}
            </small>
            {!r.eligible && (
              <p className="notice">
                {t(
                  "Проверка организации больше не действует. Новые сообщения и подтверждения недоступны.",
                  "Organization verification is no longer valid. Messages and confirmations are unavailable.",
                )}
              </p>
            )}
            <Actions item={r} />
            {r.eligible && !["declined", "cancelled"].includes(r.state) && (
              <Link to={`${paths[r.kind]}/${r.listing_id}`}>
                {t("Открыть карточку", "View listing")}
              </Link>
            )}
            <SafetyTools
              submit={(body) =>
                take(api.POST("/api/v1/requests/{item}/flag", { ...params(r.id), body }))
              }
            />
            {r.eligible &&
              !r.incoming &&
              r.state === "completed" &&
              r.kind === "service" &&
              (r.review_state ? (
                <div>
                  {t("Отзыв", "Review")} <Badge state={r.review_state} />
                </div>
              ) : (
                <Reply item={r} review />
              ))}
          </section>
          {!["requested", "declined"].includes(r.state) && <Notes item={r} key={r.id} />}
        </>
      )}
    </Remote>
  );
}
