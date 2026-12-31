import { useQuery } from "@tanstack/react-query";
import { CheckCheck, ShieldCheck } from "lucide-react";
import { api, formatDate, type Model, params, refresh, setSession, t, take } from "./client";
import { CredentialChecks, categoryName } from "./directory";
import { PaymentDesk } from "./payment-staff";
import { Busy, Empty, Remote, Title, useAction, useApp } from "./ui";

function MFA() {
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={(e) => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        void action.run(async () => {
          setSession(
            await take(api.POST("/api/v1/staff/mfa", { body: { code: String(data.get("otp")) } })),
          );
          refresh("queue", "staff");
        });
      }}
    >
      <h2 className="row">
        <ShieldCheck />
        {t("Проверка сотрудника", "Staff verification")}
      </h2>
      <label>
        {t("Код из приложения-аутентификатора", "Authenticator code")}
        <input
          type="text"
          inputMode="numeric"
          autoComplete="one-time-code"
          name="otp"
          pattern="[0-9]{6}"
          required
          maxLength={6}
        />
      </label>
      {action.feedback}
      <Busy busy={action.busy}>{t("Подтвердить", "Verify")}</Busy>
    </form>
  );
}
export function kindName(kind: string) {
  const names: Record<string, string> = {
    pet: t("Анкета", "Pet"),
    post: t("Запись", "Post"),
    comment: t("Комментарий", "Comment"),
    story: t("История", "Story"),
    group: t("Группа", "Group"),
    walk: t("Прогулка", "Walk"),
    lost: t("Объявление", "Notice"),
    service: t("Специалист", "Provider"),
    place: t("Место", "Place"),
    hazard: t("Опасность", "Hazard"),
    shelter: t("Приют", "Shelter"),
    product: t("Товар", "Product"),
    review: t("Отзыв", "Review"),
    request: t("Заявка", "Request"),
    sighting: t("Наблюдение", "Sighting"),
  };
  return names[kind] ?? kind;
}
function Review({ item }: { item: Model<"ReviewCard"> }) {
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={(e) => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        void action.run(async () => {
          await take(
            api.POST("/api/v1/staff/queue/{item}/decide", {
              ...params(item.id),
              body: {
                approved: data.get("decision") === "yes",
                revision: item.revision,
                reason: String(data.get("reason")),
              },
            }),
          );
          refresh("queue");
        });
      }}
    >
      <small>
        {kindName(item.kind)} · {formatDate(item.updated_at)}
      </small>
      {item.title && <h3>{item.title}</h3>}
      <p className="body-text">{item.body}</p>
      {item.organization && (
        <>
          <small>{item.category && categoryName(item.category as Model<"ListingCategory">)}</small>
          <strong>{item.organization}</strong>
          <p>{item.details}</p>
        </>
      )}
      {item.media_id && (
        <img
          src={`/api/v1/staff/queue/${item.id}/image`}
          alt={t("Фото на проверке", "Photo for review")}
          className="review-image"
        />
      )}
      <label>
        {t("Решение", "Decision")}
        <select name="decision" required defaultValue="">
          <option value="">{t("Выберите", "Choose")}</option>
          <option value="yes">{t("Одобрить", "Approve")}</option>
          <option value="no">{t("Отклонить", "Reject")}</option>
        </select>
      </label>
      <label>
        {t("Обоснование для автора", "Reason for the author")}
        <input name="reason" minLength={3} maxLength={240} required />
      </label>
      {action.feedback}
      <Busy busy={action.busy}>{t("Применить", "Apply")}</Busy>
    </form>
  );
}
function Moderation() {
  const queue = useQuery({
    queryKey: ["queue"],
    queryFn: () => take(api.GET("/api/v1/staff/queue")),
    refetchInterval: 20000,
  });
  return (
    <Remote query={queue}>
      {(list) =>
        list.length ? (
          list.map((item) => <Review key={item.id + item.revision} item={item} />)
        ) : (
          <Empty
            title={t("Очередь пуста", "Queue empty")}
            icon={CheckCheck}
            text={t("Здесь появятся новые публикации.", "New submissions will appear here.")}
          />
        )
      }
    </Remote>
  );
}

function Proof({ item }: { item: Model<"ProofCard"> }) {
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={(e) => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        const expires = data.get("expires");
        void action.run(async () => {
          await take(
            api.POST("/api/v1/staff/proofs/{item}/decide", {
              ...params(item.id),
              body: {
                approved: data.get("decision") === "yes",
                reason: String(data.get("reason")),
                checks: data.getAll("check").map(String),
                lineage_ids: String(data.get("refs"))
                  .split(/[,\s]+/)
                  .filter(Boolean),
                expires: expires ? new Date(String(expires)).toISOString() : null,
              },
            }),
          );
          refresh("proofs");
        });
      }}
    >
      <h3>
        {item.name} · {item.version}
      </h3>
      <p>
        {item.breed} · {item.sex} · {item.born}
      </p>
      <a href={`/api/v1/staff/proofs/${item.id}/image`} target="_blank" rel="noreferrer">
        {t("Открыть документ с записью в журнал", "Open document with audit log")}
      </a>
      {item.required_checks.map((c) => (
        <label key={c} className="tick">
          <input type="checkbox" name="check" value={c} />
          {c}
        </label>
      ))}
      <label>
        {t(
          "Коды родословной и общих предков через запятую",
          "Lineage and ancestor references separated by commas",
        )}
        <input name="refs" />
      </label>
      <label>
        {t("Действует до", "Valid until")}
        <input type="date" name="expires" />
      </label>
      <label>
        {t("Решение", "Decision")}
        <select name="decision" required defaultValue="">
          <option value="">{t("Выберите", "Choose")}</option>
          <option value="yes">{t("Подтвердить", "Verify")}</option>
          <option value="no">{t("Отклонить", "Reject")}</option>
        </select>
      </label>
      <label>
        {t("Обоснование", "Reason")}
        <textarea name="reason" required minLength={3} maxLength={240} />
      </label>
      {action.feedback}
      <Busy busy={action.busy}>{t("Сохранить решение", "Record decision")}</Busy>
    </form>
  );
}
function Proofs() {
  const queue = useQuery({ queryKey: ["proofs"], queryFn: () => take(api.GET("/api/v1/staff/proofs")) });
  return (
    <Remote query={queue}>
      {(list) =>
        list.length ? (
          list.map((item) => <Proof item={item} key={item.id} />)
        ) : (
          <p>{t("Нет документов на проверке", "No documents pending")}</p>
        )
      }
    </Remote>
  );
}

function Admin() {
  const audit = useQuery({
    queryKey: ["staff", "audit"],
    queryFn: () => take(api.GET("/api/v1/staff/audit")),
  });
  const rules = useQuery({
    queryKey: ["staff", "rules"],
    queryFn: () => take(api.GET("/api/v1/staff/rules")),
  });
  const action = useAction();
  return (
    <>
      <CredentialChecks />
      <PaymentDesk admin />
      <div className="panel stack">
        <h2>{t("Версии правил", "Rule versions")}</h2>
        <Remote query={rules}>
          {(list) =>
            list.length ? (
              list.map((r) => (
                <div key={r.id}>
                  <strong>
                    {r.breed} · {r.version}
                  </strong>
                  <p>
                    {r.approval} · {formatDate(r.expires)}
                  </p>
                  {!r.revoked_at && (
                    <button
                      type="button"
                      className="danger"
                      onClick={() =>
                        void action.run(async () => {
                          await take(api.DELETE("/api/v1/staff/rules/{item}", params(r.id)));
                          refresh("staff");
                        })
                      }
                    >
                      {t("Отозвать", "Revoke")}
                    </button>
                  )}
                </div>
              ))
            ) : (
              <p>{t("Нет утверждённых правил.", "No approved policies.")}</p>
            )
          }
        </Remote>
        {action.feedback}
      </div>
      <div className="panel stack">
        <h2>{t("Журнал действий", "Audit log")}</h2>
        <Remote query={audit}>
          {(list) =>
            list.map((r) => (
              <div key={r.id}>
                <b>{r.action}</b>
                <p>
                  {formatDate(r.created_at)} · {r.reason}
                </p>
                <small>{r.target}</small>
              </div>
            ))
          }
        </Remote>
      </div>
    </>
  );
}
export function Staff() {
  const { me } = useApp();
  return (
    <>
      <Title>{t("Управление", "Staff")}</Title>
      {!me.step_up ? (
        <MFA />
      ) : me.role === "moderator" ? (
        <>
          <Cases />
          <Moderation />
        </>
      ) : me.role === "reviewer" ? (
        <Proofs />
      ) : me.role === "support" ? (
        <PaymentDesk />
      ) : me.role === "admin" ? (
        <Admin />
      ) : (
        <p>{t("Нет доступных очередей", "No available queues")}</p>
      )}
    </>
  );
}

function CaseForm({ item }: { item: Model<"Case"> }) {
  const action = useAction();
  return (
    <form
      className="panel stack"
      onSubmit={(e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        void action.run(async () => {
          await take(
            api.POST("/api/v1/staff/reports/{item}/resolve", {
              ...params(item.id),
              body: {
                outcome: form.get("outcome") as Model<"Resolution">["outcome"],
                decision: String(form.get("decision")),
              },
            }),
          );
          refresh("cases", "queue");
        });
      }}
    >
      <h3>{item.reason}</h3>
      <small>
        {formatDate(item.created_at)} ·{" "}
        {item.kind === "message" ? t("Сообщение", "Message") : kindName(item.kind)}
      </small>
      <p className="body-text">{item.excerpt}</p>
      <label>
        {t("Действие по жалобе", "Report action")}
        <select required defaultValue="" name="outcome">
          <option value="">{t("Выберите", "Choose")}</option>
          <option value="dismiss">{t("Отклонить жалобу", "Dismiss")}</option>
          <option value="hide">
            {t("Скрыть публикацию или закрыть разговор", "Hide item or close chat")}
          </option>
          <option value="suspend">{t("Приостановить доступ владельца", "Suspend owner access")}</option>
        </select>
      </label>
      <label>
        {t("Основание решения", "Resolution reason")}
        <input name="decision" minLength={3} maxLength={240} required />
      </label>
      {action.feedback}
      <Busy busy={action.busy}>{t("Закрыть жалобу", "Resolve report")}</Busy>
    </form>
  );
}
function Cases() {
  const items = useQuery({
    queryKey: ["cases"],
    queryFn: () => take(api.GET("/api/v1/staff/reports")),
    refetchInterval: 20000,
  });
  return (
    <>
      <h2>{t("Жалобы", "Reports")}</h2>
      <Remote query={items}>
        {(list) =>
          list.length ? (
            list.map((item) => <CaseForm key={item.id} item={item} />)
          ) : (
            <p>{t("Открытых жалоб нет", "No open reports")}</p>
          )
        }
      </Remote>
      <h2>{t("Публикации", "Submissions")}</h2>
    </>
  );
}
