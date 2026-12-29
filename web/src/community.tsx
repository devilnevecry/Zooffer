import { useState } from "react";
import {
  items,
  t,
  fmt,
  fd,
  useData,
  useSubmit,
  type Row,
  type User,
} from "./api";
import {
  A,
  Icon,
  Empty,
  Err,
  Btn,
  Field,
  Area,
  Select,
  Data,
  PageHead,
} from "./ui";
export const CP = "/community";
function Post({ p, reload }: { p: Row; reload: () => void }) {
  const [open, O] = useState(false);
  const c = useData(open ? CP + "/feed/" + p.id + "/comments" : null),
    a = useSubmit(reload),
    b = useSubmit(c.reload);
  return (
    <article className="card post">
      <div className="post-head">
        <span className="avatar">
          <Icon name="paw" />
        </span>
        <div>
          <b>{p.author_name ?? p.author?.name ?? "Участник"}</b>
          <small>
            {p.city} · {fmt(p.created_at)}
          </small>
        </div>
        <span className="pill">
          {p.kind === "story"
            ? "История"
            : p.kind === "question"
              ? "Вопрос"
              : "Пост"}
        </span>
      </div>
      <p className="body-text">{p.body}</p>
      {p.moderation_status === "pending" && (
        <p className="note">На модерации</p>
      )}
      <div className="social-actions">
        <Btn
          disabled={a.busy}
          onClick={() =>
            a.act(CP + "/feed/" + p.id + "/reaction", "PUT", {
              active: !(p.reacted ?? p.liked),
            })
          }
        >
          <Icon name="heart" size={19} /> {p.likes ?? 0}
        </Btn>
        <Btn onClick={() => O(!open)}>
          <Icon name="chat" size={19} /> Комментарии
        </Btn>
        <Btn
          disabled={a.busy}
          onClick={() =>
            a.act(CP + "/feed/" + p.id + "/bookmark", "PUT", {
              active: !p.bookmarked,
            })
          }
        >
          <Icon name="book" size={19} />{" "}
          {p.bookmarked ? "Сохранено" : "Сохранить"}
        </Btn>
        <Btn
          onClick={() => {
            const reason = prompt("Причина жалобы");
            if (reason)
              void a.act(CP + "/reports", "POST", {
                kind: p.kind,
                target_id: p.id,
                reason,
              });
          }}
        >
          Пожаловаться
        </Btn>
      </div>
      {a.error && <Err error={a.error} />}
      {open && (
        <div className="comments">
          <Data state={c}>
            {(r) =>
              items(r).map((x) => (
                <div className="comment" key={x.id}>
                  <b>{x.author_name ?? x.author?.name ?? "Участник"}</b>
                  <p>{x.body}</p>
                </div>
              ))
            }
          </Data>
          <form
            className="compose"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              if (
                await b.act(CP + "/feed/" + p.id + "/comments", "POST", fd(e))
              )
                form.reset();
            }}
          >
            <input
              name="body"
              required
              placeholder="Комментарий"
              aria-label="Комментарий"
            />
            <Btn kind="yellow" type="submit" disabled={b.busy}>
              Отправить
            </Btn>
          </form>
          {b.error && <Err error={b.error} />}
        </div>
      )}
    </article>
  );
}
export function Feed({
  user,
  bookmarks = false,
}: {
  user: User;
  bookmarks?: boolean;
}) {
  const s = useData(bookmarks ? CP + "/bookmarks" : CP + "/feed"),
    a = useSubmit(s.reload);
  return (
    <>
      <PageHead
        kicker="03 / СООБЩЕСТВО"
        title={bookmarks ? "Сохранённое" : "Свои рядом."}
        desc={
          bookmarks
            ? "Записи, к которым хочется вернуться."
            : "Истории владельцев, вопросы и маленькие радости."
        }
        action={
          !bookmarks && (
            <A to="/app/bookmarks" cls="btn outline">
              <Icon name="book" /> Закладки
            </A>
          )
        }
      />
      {!bookmarks && (
        <form
          className="card form"
          onSubmit={async (e) => {
            e.preventDefault();
            const form = e.currentTarget;
            if (
              await a.act(CP + "/feed", "POST", { ...fd(e), city: user.city })
            )
              form.reset();
          }}
        >
          <div className="post-head">
            <span className="avatar">
              <Icon name="paw" />
            </span>
            <b>{user.name}, что нового?</b>
          </div>
          <Area name="body" label="Расскажите свою историю" />
          <div className="actions">
            <Select
              name="kind"
              label="Тип записи"
              options={[
                ["post", "Пост"],
                ["story", "История"],
                ["question", "Вопрос"],
              ]}
            />
            <Btn kind="yellow" type="submit" disabled={a.busy}>
              На модерацию <Icon name="arrow" />
            </Btn>
          </div>
          {a.error && <Err error={a.error} />}
        </form>
      )}
      <Data state={s}>
        {(r) =>
          items(r).length ? (
            items(r).map((p) => <Post p={p} key={p.id} reload={s.reload} />)
          ) : (
            <Empty
              title={
                bookmarks ? "Пока нет закладок" : "Тут появятся первые истории"
              }
              detail="Публикации проходят модерацию. Делитесь опытом или задавайте вопросы."
            />
          )
        }
      </Data>
    </>
  );
}
export function Groups({ user }: { user: User }) {
  const s = useData(CP + "/groups"),
    a = useSubmit(s.reload);
  const [current, C] = useState<number | null>(null);
  const m = useData(current ? CP + "/groups/" + current + "/messages" : null),
    b = useSubmit(m.reload);
  return (
    <>
      <PageHead
        kicker="СОБЕСЕДНИКИ"
        title="Группы"
        desc="Люди вашего города и владельцы любимой породы."
      />
      <details className="card">
        <summary>Создать группу</summary>
        <form
          className="form"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = fd(e);
            await a.act(CP + "/groups", "POST", { ...f, city: user.city });
          }}
        >
          <Field name="name" label="Название" />
          <Select
            name="kind"
            label="Тип"
            options={[
              ["city", "Город"],
              ["breed", "Порода"],
            ]}
          />
          <Field name="breed" label="Порода (если нужно)" required={false} />
          <Btn kind="yellow" type="submit" disabled={a.busy}>
            На модерацию
          </Btn>
        </form>
      </details>
      {a.error && <Err error={a.error} />}
      <Data state={s}>
        {(r) =>
          items(r).length ? (
            <div className="list">
              {items(r).map((x) => (
                <div className="list-row" key={x.id}>
                  <div>
                    <b>{x.name}</b>
                    <p>
                      {x.city} · {x.breed ?? ""}
                    </p>
                  </div>
                  <Btn
                    onClick={() =>
                      a.act(CP + "/groups/" + x.id + "/membership", "PUT", {
                        active: !x.joined,
                      })
                    }
                  >
                    {x.joined ? "Покинуть" : "Вступить"}
                  </Btn>
                  <Btn onClick={() => C(x.id)}>Чат</Btn>
                </div>
              ))}
            </div>
          ) : (
            <Empty title="Групп пока нет" />
          )
        }
      </Data>
      {current && (
        <div className="card chat">
          <Data state={m}>
            {(r) =>
              items(r).map((x) => (
                <div className="comment" key={x.id}>
                  <b>{x.author_name ?? "Участник"}</b>
                  <p>{x.body}</p>
                </div>
              ))
            }
          </Data>
          <form
            className="compose"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              if (
                await b.act(
                  CP + "/groups/" + current + "/messages",
                  "POST",
                  fd(e),
                )
              )
                form.reset();
            }}
          >
            <input
              name="body"
              placeholder="Сообщение"
              required
              aria-label="Сообщение группы"
            />
            <Btn type="submit" kind="yellow" disabled={b.busy}>
              Отправить
            </Btn>
          </form>
          {b.error && <Err error={b.error} />}
        </div>
      )}
    </>
  );
}
export function Lost({ user }: { user: User }) {
  const s = useData(CP + "/lost"),
    a = useSubmit(s.reload);
  const [current, C] = useState<number | null>(null),
    v = useData(current ? CP + "/lost/" + current + "/sightings" : null),
    b = useSubmit(v.reload);
  return (
    <>
      <PageHead
        kicker="ПОМОЩЬ СОСЕДЯМ"
        title="Потеряшки"
        desc="Помогите питомцам вернуться домой. Публично отображаем только район."
      />
      <details className="card">
        <summary>Сообщить о пропаже</summary>
        <form
          className="form"
          onSubmit={async (e) => {
            e.preventDefault();
            const form = e.currentTarget;
            if (
              await a.act(CP + "/lost", "POST", { ...fd(e), city: user.city })
            )
              form.reset();
          }}
        >
          <Field label="Заголовок объявления" name="title" />
          <Field label="Кличка" name="pet_name" />
          <Field label="Район" name="district" />
          <Area label="Описание и приметы" name="description" />
          <Btn kind="yellow" type="submit" disabled={a.busy}>
            На модерацию
          </Btn>
        </form>
      </details>
      {a.error && <Err error={a.error} />}
      <Data state={s}>
        {(r) =>
          items(r).length ? (
            items(r).map((x) => (
              <article className="card listing" key={x.id}>
                <div className="chips">
                  <span>{x.status}</span>
                  <span>
                    {x.city} · {x.district}
                  </span>
                </div>
                <h2>{x.title}</h2>
                <p>{x.description}</p>
                <Btn onClick={() => C(x.id)}>Видели питомца?</Btn>
                {x.owner_id === user.id && (
                  <Btn
                    onClick={() =>
                      a.act(CP + "/lost/" + x.id, "PATCH", {
                        status: x.status === "resolved" ? "open" : "resolved",
                      })
                    }
                  >
                    {x.status === "resolved" ? "Возобновить" : "Питомец найден"}
                  </Btn>
                )}
              </article>
            ))
          ) : (
            <Empty
              title="Нет активных объявлений"
              detail="Если питомец пропал, опубликуйте объявление с приметами и районом."
            />
          )
        }
      </Data>
      {current && (
        <div className="card form">
          <h2>Сведения о встрече</h2>
          <Data state={v}>
            {(r) =>
              items(r).map((x) => (
                <p key={x.id}>
                  {x.district}: {x.description}
                </p>
              ))
            }
          </Data>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              if (
                await b.act(
                  CP + "/lost/" + current + "/sightings",
                  "POST",
                  fd(e),
                )
              )
                form.reset();
            }}
          >
            <Field label="Район" name="district" />
            <Area label="Что вы заметили?" name="description" />
            <Btn kind="yellow" type="submit" disabled={b.busy}>
              Передать сведения
            </Btn>
          </form>
          {b.error && <Err error={b.error} />}
        </div>
      )}
    </>
  );
}
export const directory: Record<string, [string, string, string]> = {
  places: ["place", "Места", "Прогулочные площадки и полезные места."],
  services: [
    "service",
    "Специалисты",
    "Ветеринары, грумеры, кинологи и передержка.",
  ],
  shelters: ["shelter", "Приюты", "Помощь и пристройство животных."],
  events: ["event", "События", "Встречи и мероприятия в вашем городе."],
  market: [
    "shop",
    "Маркет",
    "Каталог магазинов и товаров; покупки пока выключены.",
  ],
};
export function Directory({ page, user }: { page: string; user: User }) {
  const [kind, title, desc] = directory[page];
  const [marketKind, M] = useState("shop");
  const k = page === "market" ? marketKind : kind;
  const s = useData(CP + "/directory?kind=" + k),
    a = useSubmit(s.reload),
    [inquiry, I] = useState<number | null>(null);
  return (
    <>
      <PageHead kicker="ЖИЗНЬ С ПИТОМЦЕМ" title={title} desc={desc} />
      {page === "market" && (
        <div className="actions">
          <Btn
            kind={marketKind === "shop" ? "yellow" : ""}
            onClick={() => M("shop")}
          >
            Магазины
          </Btn>
          <Btn
            kind={marketKind === "product" ? "yellow" : ""}
            onClick={() => M("product")}
          >
            Товары
          </Btn>
        </div>
      )}
      <details className="card">
        <summary>Предложить запись</summary>
        <form
          className="form"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = fd(e),
              data: Row = {
                kind: k,
                title: f.title,
                description: f.description,
                city: user.city,
                district: f.district,
              };
            if (f.parent_id) data.parent_id = Number(f.parent_id);
            await a.act(CP + "/directory", "POST", data);
          }}
        >
          <Field label="Название" name="title" />
          <Field label="Район" name="district" />
          {k === "product" && (
            <Field label="ID магазина" type="number" name="parent_id" />
          )}
          <Area label="Описание" name="description" />
          <Btn kind="yellow" type="submit" disabled={a.busy}>
            На модерацию
          </Btn>
        </form>
      </details>
      {a.error && <Err error={a.error} />}
      <Data state={s}>
        {(r) =>
          items(r).length ? (
            <div className="list">
              {items(r).map((x) => (
                <article className="card listing" key={x.id}>
                  <div className="chips">
                    <span>
                      {x.city} · {x.district}
                    </span>
                    <span>#{x.id}</span>
                  </div>
                  <h2>{x.title}</h2>
                  <p>{x.description}</p>
                  {["shop", "product", "service"].includes(k) && (
                    <span className="note">
                      Коммерческие запросы пока выключены.
                    </span>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <Empty
              title="Здесь нет записей"
              detail="Предложите полезное место или организацию."
            />
          )
        }
      </Data>
      {inquiry && (
        <form
          className="card form"
          onSubmit={async (e) => {
            e.preventDefault();
            if (
              await a.act(
                CP + "/directory/" + inquiry + "/inquiries",
                "POST",
                fd(e),
              )
            )
              I(null);
          }}
        >
          <Area name="body" label="Ваш вопрос" />
          <Btn type="submit" disabled={a.busy} kind="yellow">
            Отправить запрос
          </Btn>
          <Btn onClick={() => I(null)}>Отмена</Btn>
          {a.error && <Err error={a.error} />}
        </form>
      )}
    </>
  );
}
export function Nearby({ user }: { user: User }) {
  const s = useData(CP + "/walks"),
    a = useSubmit(s.reload);
  return (
    <>
      <PageHead
        kicker="НА СВЕЖЕМ ВОЗДУХЕ"
        title="Рядом."
        desc="Договаривайтесь о прогулках. Встречи по району, без слежки за точным местоположением."
      />
      <div className="map-card">
        <div className="map-grid">
          <span className="map-road" />
          <span className="map-road two" />
          <span className="map-park" />
          <Icon name="pin" size={64} />
        </div>
        <p>
          <Icon name="pin" size={18} /> {user.city} · Схема, не географическая
          карта
        </p>
      </div>
      <details className="card">
        <summary>Предложить встречу</summary>
        <form
          className="form"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = fd(e);
            await a.act(CP + "/walks", "POST", {
              title: f.title,
              city: user.city,
              district: f.district,
              starts_at: new Date(t(f.starts_at)).toISOString(),
              ends_at: new Date(t(f.ends_at)).toISOString(),
            });
          }}
        >
          <Field label="Название встречи" name="title" />
          <Field label="Район" name="district" />
          <Field type="datetime-local" label="Начало" name="starts_at" />
          <Field type="datetime-local" label="Конец" name="ends_at" />
          <Btn type="submit" kind="yellow" disabled={a.busy}>
            Предложить
          </Btn>
        </form>
      </details>
      {a.error && <Err error={a.error} />}
      <Data state={s}>
        {(r) =>
          items(r).length ? (
            items(r).map((x) => (
              <article className="card listing" key={x.id}>
                <h2>{x.title}</h2>
                <p>
                  {x.city}, {x.district} · {fmt(x.starts_at)}
                </p>
                <div className="actions">
                  <Btn
                    onClick={() =>
                      a.act(CP + "/walks/" + x.id + "/join", "PUT", {
                        active: !x.joined,
                      })
                    }
                  >
                    {x.joined ? "Не пойду" : "Присоединиться"}
                  </Btn>
                  {x.owner_id === user.id && (
                    <Btn onClick={() => a.act(CP + "/walks/" + x.id, "DELETE")}>
                      Отменить встречу
                    </Btn>
                  )}
                </div>
              </article>
            ))
          ) : (
            <Empty
              title="Нет запланированных прогулок"
              detail="Предложите встречу соседям."
            />
          )
        }
      </Data>
    </>
  );
}
