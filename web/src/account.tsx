import { CP } from "./community";
import { useState } from "react";
import {
  items,
  fmt,
  fd,
  setToken,
  request,
  useData,
  useSubmit,
  type Row,
  type User,
  type BillingStatus,
  type BillingPlans,
} from "./api";
import { A, Icon, Empty, Err, Btn, Field, Data, PageHead } from "./ui";
export function Premium() {
  const s = useData<BillingPlans>("/billing/plans"),
    status = useData<BillingStatus>("/billing/status"),
    orders = useData("/billing/orders");
  const [error, E] = useState(""),
    [busy, B] = useState(false);
  async function buy(code: string) {
    const tg = window.Telegram?.WebApp;
    if (!tg?.openInvoice) {
      E("Для оплаты откройте Zooffer в Telegram Mini App.");
      return;
    }
    B(true);
    E("");
    try {
      const x = await request("/billing/invoice", "POST", { plan_code: code });
      if (!/^https:\/\/t\.me\//.test(x.invoice_url))
        throw new Error("Недопустимый адрес счёта");
      tg.openInvoice(x.invoice_url, () => {
        status.reload();
        orders.reload();
        B(false);
      });
    } catch (e) {
      E((e as Error).message);
      B(false);
    }
  }
  return (
    <>
      <section className="premium-hero">
        <Icon name="star" size={44} />
        <h1>Zooffer Plus.</h1>
        <p>
          Помогите проекту развиваться. Бесплатные функции остаются доступны.
        </p>
      </section>
      <Data state={status}>
        {(r) => (
          <div className="card listing">
            <b>{r.active ? "Подписка активна" : "Нет активной подписки"}</b>
            <p>
              {r.active
                ? "Действует до " + fmt(r.expires_at ?? "")
                : "Продление вручную. Оплата через Telegram Stars."}
            </p>
          </div>
        )}
      </Data>
      <Data state={s}>
        {(r) =>
          !r.enabled ? (
            <Empty
              title="Оплата пока закрыта"
              detail="Тарифы появятся после подтверждения оператором."
            />
          ) : (
            <div className="pet-grid">
              {(r.plans ?? []).map((x: Row) => (
                <article className="card listing" key={x.code}>
                  <h2>{x.title}</h2>
                  <p>{x.description}</p>
                  <h3>
                    {x.price_xtr} ★ / {x.duration_days} дн.
                  </h3>
                  <Btn
                    kind="yellow"
                    disabled={busy}
                    onClick={() => buy(x.code)}
                  >
                    Открыть счёт
                  </Btn>
                </article>
              ))}
            </div>
          )
        }
      </Data>
      {error && <Err error={error} />}
      <Data state={orders}>
        {(r) =>
          items(r).length ? (
            <div className="list">
              {items(r).map((x) => (
                <div className="list-row" key={x.id}>
                  <b>{x.plan_code}</b>
                  <span>
                    {x.price_xtr} XTR · {x.status}
                  </span>
                </div>
              ))}
            </div>
          ) : null
        }
      </Data>
      <Btn
        onClick={() => {
          status.reload();
          orders.reload();
        }}
      >
        Обновить статус
      </Btn>
    </>
  );
}
export function Profile({
  user,
  onLogout,
}: {
  user: User;
  onLogout: () => void;
}) {
  const [error, E] = useState("");
  return (
    <>
      <PageHead kicker="ВАШ АККАУНТ" title={user.name} desc={user.city} />
      <div className="tiles">
        <A to="/app/pets" cls="tile">
          <Icon name="paw" />
          <h3>Мои питомцы</h3>
        </A>
        <A to="/app/bookmarks" cls="tile">
          <Icon name="book" />
          <h3>Закладки</h3>
        </A>
        <A to="/app/premium" cls="tile">
          <Icon name="star" />
          <h3>Подписка</h3>
        </A>
      </div>
      <div className="card form">
        <h2>Приватность и данные</h2>
        <Btn
          onClick={async () => {
            try {
              const x = await request("/me/export");
              const url = URL.createObjectURL(
                new Blob([JSON.stringify(x, null, 2)], {
                  type: "application/json",
                }),
              );
              const a = document.createElement("a");
              a.href = url;
              a.download = "zooffer-export.json";
              a.click();
              URL.revokeObjectURL(url);
            } catch (e) {
              E((e as Error).message);
            }
          }}
        >
          Экспортировать данные
        </Btn>
        <Btn onClick={onLogout}>Выйти из аккаунта</Btn>
        <Btn
          onClick={async () => {
            if (
              confirm(
                "Удалить ваш аккаунт и связанные данные? Это нельзя отменить.",
              )
            )
              try {
                await request("/me", "DELETE");
                onLogout();
              } catch (e) {
                E((e as Error).message);
              }
          }}
        >
          Удалить аккаунт
        </Btn>
        {error && <Err error={error} />}
      </div>
    </>
  );
}
export function Admin() {
  const [ready, R] = useState(false),
    [error, E] = useState("");
  const s = useData(ready ? CP + "/admin/review" : null),
    p = useData(ready ? "/billing/admin/orders" : null),
    a = useSubmit(s.reload),
    b = useSubmit(p.reload);
  return (
    <>
      <PageHead
        kicker="STAFF"
        title="Модерация"
        desc="Доступ только уполномоченным сотрудникам."
      />
      {!ready ? (
        <form
          className="card form"
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              const x = await request("/auth/mfa", "POST", fd(e));
              if (x?.token) {
                setToken(x.token);
              }
              R(true);
            } catch (e) {
              E((e as Error).message);
            }
          }}
        >
          <Field label="Код TOTP" name="code" />
          <Btn kind="yellow" type="submit">
            Подтвердить
          </Btn>
          {error && <Err error={error} />}
        </form>
      ) : (
        <>
          <Data state={s}>
            {(r) =>
              items(r).length ? (
                items(r).map((x) => (
                  <article key={x.kind + "-" + x.id} className="card listing">
                    <h3>
                      {x.kind} #{x.id}
                    </h3>
                    <p>{x.title ?? x.body ?? x.description}</p>
                    <div className="actions">
                      {["approved", "rejected"].map((status) => (
                        <Btn
                          key={status}
                          disabled={a.busy}
                          onClick={() => {
                            const reason = prompt("Обоснование");
                            if (reason)
                              void a.act(
                                CP + "/admin/review/" + x.kind + "/" + x.id,
                                "PATCH",
                                { status, reason },
                              );
                          }}
                        >
                          {status === "approved" ? "Одобрить" : "Отклонить"}
                        </Btn>
                      ))}
                    </div>
                  </article>
                ))
              ) : (
                <Empty title="Нет ожидающих записей" />
              )
            }
          </Data>
          {a.error && <Err error={a.error} />}
          <h2>Платежи Stars</h2>
          <Data state={p}>
            {(r) =>
              items(r).map((x) => (
                <div key={x.id} className="list-row">
                  <b>
                    #{x.id} · {x.price_xtr} XTR
                  </b>
                  <span>{x.status}</span>
                  {x.status === "paid" && (
                    <Btn
                      onClick={() => {
                        const reason = prompt("Причина возврата");
                        if (
                          reason &&
                          confirm("Запросить реальный возврат Stars?")
                        )
                          void b.act(
                            "/billing/admin/orders/" + x.id + "/refund",
                            "POST",
                            { confirm: true, reason },
                          );
                      }}
                    >
                      Возврат
                    </Btn>
                  )}
                </div>
              ))
            }
          </Data>
          {b.error && <Err error={b.error} />}
        </>
      )}
    </>
  );
}
