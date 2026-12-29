import { useState, useEffect, useRef } from "react";
import {
  items,
  t,
  fmt,
  fd,
  token,
  request,
  useData,
  type Row,
  type User,
  type AuthConfig,
  type Pet,
  type Match,
  type Message,
  type Presets,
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
  Check,
  Data,
  PageHead,
} from "./ui";
import { go } from "./navigation";
function PetPhoto({ pet }: { pet: Pet | Row }) {
  const [url, U] = useState("");
  useEffect(() => {
    let cancelled = false,
      object = "";
    if (pet.photo_url && String(pet.photo_url).startsWith("/api/media/"))
      fetch(pet.photo_url, {
        headers: token ? { Authorization: "Bearer " + token } : {},
      })
        .then((r) => {
          if (!r.ok) throw Error();
          return r.blob();
        })
        .then((b) => {
          if (!cancelled) {
            object = URL.createObjectURL(b);
            U(object);
          }
        })
        .catch(() => {});
    return () => {
      cancelled = true;
      if (object) URL.revokeObjectURL(object);
      U("");
    };
  }, [pet.photo_url]);
  return (
    <div className="pet-photo">
      {url ? (
        <img src={url} alt={t(pet.name)} />
      ) : (
        <>
          <Icon name="paw" size={64} />
          <span>Без фото</span>
        </>
      )}
    </div>
  );
}
function PetEditor({ pet, onDone }: { pet?: Row; onDone: () => void }) {
  const [error, E] = useState(""),
    [busy, B] = useState(false);
  return (
    <form
      className="card form"
      onSubmit={async (e) => {
        e.preventDefault();
        const f = fd(e);
        B(true);
        E("");
        try {
          const booleans = [
            "breeding",
            "health_checked",
            "vaccinated",
            "pedigree",
            "welfare_agreed",
          ];
          const payload: Row = {
            name: f.name,
            species: f.species,
            breed: f.breed,
            sex: f.sex,
            age_months: Number(f.age_months),
            city: f.city,
            bio: f.bio,
          };
          for (const k of booleans) payload[k] = f[k] === "on";
          const x = await request(
            pet ? "/pets/" + pet.id : "/pets",
            pet ? "PATCH" : "POST",
            payload,
          );
          const photo = f.photo;
          if (photo instanceof File && photo.size) {
            const form = new FormData();
            form.append("file", photo);
            await request("/pets/" + x.id + "/photo", "POST", form);
          }
          onDone();
        } catch (e) {
          E((e as Error).message);
        } finally {
          B(false);
        }
      }}
    >
      <h2>{pet ? "Редактировать анкету" : "Новый питомец"}</h2>
      <div className="form-grid">
        <Field label="Кличка" name="name" value={pet?.name} />
        <Field label="Город" name="city" value={pet?.city} />
        <Select
          label="Вид"
          name="species"
          options={[
            ["cat", "Кошка"],
            ["dog", "Собака"],
          ]}
          value={pet?.species}
        />
        <Field label="Порода" name="breed" value={pet?.breed} />
        <Select
          label="Пол"
          name="sex"
          options={[
            ["female", "Самка"],
            ["male", "Самец"],
          ]}
          value={pet?.sex}
        />
        <Field
          label="Возраст, месяцев"
          name="age_months"
          type="number"
          value={pet?.age_months}
        />
      </div>
      <Area label="О питомце" name="bio" required={false} value={pet?.bio} />
      <label className="field">
        Фото (JPEG/PNG)
        <input
          name="photo"
          type="file"
          accept="image/jpeg,image/png,image/webp"
        />
      </label>
      <div className="note">
        Для ответственного подбора нужны все подтверждения владельца. Возрастной
        диапазон 24–84 мес. Подтверждения не являются проверкой специалистом.
        Необходима консультация ветеринара.
      </div>
      {[
        ["breeding", "Ищем пару для ответственной вязки"],
        ["health_checked", "Здоровье проверено ветеринаром"],
        ["vaccinated", "Прививки актуальны"],
        ["pedigree", "Происхождение документально подтверждено"],
        ["welfare_agreed", "Обязуюсь соблюдать благополучие животного"],
      ].map(([k, l]) => (
        <Check key={k} name={k} label={l} value={pet?.[k]} />
      ))}
      {error && <Err error={error} />}
      <div className="actions">
        <Btn kind="yellow" type="submit" disabled={busy}>
          Сохранить анкету
        </Btn>
        <Btn onClick={onDone}>Отмена</Btn>
      </div>
    </form>
  );
}
export function Pets() {
  const s = useData<Pet[]>("/pets");
  const [edit, X] = useState<Row | null | undefined>(),
    [error, E] = useState("");
  return (
    <>
      <PageHead
        kicker="МОИ ХВОСТЫ"
        title="Питомцы"
        desc="Анкеты, здоровье и история ваших питомцев."
        action={
          <Btn kind="yellow" onClick={() => X(null)}>
            <Icon name="plus" /> Добавить
          </Btn>
        }
      />
      {edit !== undefined && (
        <PetEditor
          pet={edit ?? undefined}
          onDone={() => {
            X(undefined);
            s.reload();
          }}
        />
      )}
      {error && <Err error={error} />}
      <Data state={s}>
        {(r) =>
          items(r).length ? (
            <div className="pet-grid">
              {items(r).map((p) => (
                <article className="card pet" key={p.id}>
                  <PetPhoto pet={p} />
                  <div className="pet-content">
                    <span className="kicker">
                      {p.breed} · {p.age_months} мес.
                    </span>
                    <h2>{p.name}</h2>
                    <p>{p.bio}</p>
                    <div className="chips">
                      <span>{p.breeding ? "Ищет пару" : "Анкета"}</span>
                      <span>{p.city}</span>
                    </div>
                    <div className="actions">
                      <Btn onClick={() => X(p)}>Изменить</Btn>
                      <Btn
                        onClick={async () => {
                          if (confirm("Удалить анкету питомца?"))
                            try {
                              await request("/pets/" + p.id, "DELETE");
                              s.reload();
                            } catch (e) {
                              E((e as Error).message);
                            }
                        }}
                      >
                        Удалить
                      </Btn>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <Empty
              title="Здесь будут ваши питомцы"
              action={
                <Btn kind="yellow" onClick={() => X(null)}>
                  Первый питомец
                </Btn>
              }
            />
          )
        }
      </Data>
    </>
  );
}
export function Discovery() {
  const config = useData<AuthConfig>("/auth/config");
  const presets = useData<Presets>("/billing/presets");
  const p = useData<Pet[]>("/pets");
  const [selected, S] = useState(""),
    [city, C] = useState(""),
    [breed, B] = useState(""),
    [idx, I] = useState(0),
    [err, E] = useState(""),
    [match, M] = useState<number | null>(null),
    [busy, Q] = useState(false);
  const g = useData(
    selected && config.data?.matching_enabled === true
      ? "/discovery?" + new URLSearchParams({ pet_id: selected, city, breed })
      : null,
  );
  const list = items(g.data ?? []);
  const current = list[idx];
  async function swipe(action: string) {
    if (!current || busy) return;
    Q(true);
    E("");
    try {
      const r = await request("/swipes", "POST", {
        pet_id: Number(selected),
        target_id: current.id,
        action,
      });
      if (r.match_id) M(r.match_id);
      I((i) => i + 1);
    } catch (e) {
      E((e as Error).message);
    } finally {
      Q(false);
    }
  }
  const pointer = useRef<number | null>(null);
  return (
    <>
      <PageHead
        kicker="01 / ЗНАКОМСТВА"
        title="Найти пару."
        desc="Встречи, основанные на совместимости и ответственном отношении."
      />
      {config.data?.matching_enabled !== true && (
        <div className="note">
          Подбор пока закрыт до подтверждения условий оператором.
        </div>
      )}
      <Data state={p}>
        {(r) =>
          items(r).length ? (
            <label className="field">
              Для кого ищем пару?
              <select
                value={selected}
                onChange={(e) => {
                  S(e.target.value);
                  I(0);
                  M(null);
                }}
              >
                <option value="">Выбрать питомца</option>
                {items(r).map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name} · {x.breed}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <Empty
              title="Сначала создайте анкету"
              action={
                <A to="/app/pets" cls="btn yellow">
                  Добавить питомца
                </A>
              }
            />
          )
        }
      </Data>
      <div className="filter">
        <label className="field">
          Город
          <input
            value={city}
            onChange={(e) => {
              C(e.target.value);
              I(0);
            }}
            placeholder="Любой"
          />
        </label>
        <label className="field">
          Порода
          <input
            value={breed}
            onChange={(e) => {
              B(e.target.value);
              I(0);
            }}
            placeholder="Любая"
          />
        </label>
      </div>
      <Data state={presets}>
        {(r) => (
          <details className="card saved-filters">
            <summary>Сохранённые фильтры</summary>
            <div className="form">
              <p>
                Использовано {items(r).length} из {r.limit}
              </p>
              <div className="actions">
                {items(r).map((x) => (
                  <div key={x.id} className="actions">
                    <Btn
                      onClick={() => {
                        C(x.city ?? "");
                        B(x.breed ?? "");
                        I(0);
                      }}
                    >
                      {x.name}
                    </Btn>
                    <Btn
                      onClick={async () => {
                        try {
                          await request("/billing/presets/" + x.id, "DELETE");
                          presets.reload();
                        } catch (e) {
                          E((e as Error).message);
                        }
                      }}
                    >
                      ×
                    </Btn>
                  </div>
                ))}
              </div>
              <Btn
                onClick={async () => {
                  const name = prompt("Название фильтра");
                  if (name)
                    try {
                      await request("/billing/presets", "POST", {
                        name,
                        city,
                        breed,
                      });
                      presets.reload();
                    } catch (e) {
                      E((e as Error).message);
                    }
                }}
              >
                Сохранить фильтр
              </Btn>
            </div>
          </details>
        )}
      </Data>
      {match && (
        <div className="match" role="status">
          <Icon name="heart" size={40} />
          <h2>Это взаимно!</h2>
          <A to={"/app/matches/" + match} cls="btn ink">
            Открыть чат
          </A>
          <button onClick={() => M(null)}>Продолжить поиск</button>
        </div>
      )}
      {err && <Err error={err} />}
      <Data state={g}>
        {() =>
          current ? (
            <div className="discovery">
              <article
                className="card swipe-card"
                tabIndex={0}
                aria-label="Анкета. Стрелка влево — пропустить, вправо — нравится"
                onKeyDown={(e) => {
                  if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
                    e.preventDefault();
                    if (!e.repeat)
                      void swipe(e.key === "ArrowLeft" ? "pass" : "like");
                  }
                }}
                onPointerDown={(e) => (pointer.current = e.clientX)}
                onPointerCancel={() => (pointer.current = null)}
                onPointerUp={(e) => {
                  if (pointer.current === null) return;
                  const d = e.clientX - pointer.current;
                  pointer.current = null;
                  if (Math.abs(d) > 110) void swipe(d > 0 ? "like" : "pass");
                }}
              >
                <PetPhoto pet={current} />
                <div className="pet-content">
                  <span className="kicker">
                    {current.breed} · {current.age_months} мес.
                  </span>
                  <h2>{current.name}</h2>
                  <p>
                    {current.city} ·{" "}
                    {current.sex === "male" ? "Самец" : "Самка"}
                  </p>
                  <p>{current.bio}</p>
                  <div className="note">
                    Здоровье и родословная заявлены владельцем. Проверьте
                    документы и обсудите риски с ветеринаром.
                  </div>
                </div>
              </article>
              <div className="swipe-actions">
                <Btn disabled={busy} onClick={() => swipe("pass")}>
                  <Icon name="close" /> Пропустить
                </Btn>
                <Btn
                  disabled={busy}
                  kind="yellow"
                  onClick={() => swipe("like")}
                >
                  <Icon name="heart" /> Нравится
                </Btn>
              </div>
            </div>
          ) : (
            <Empty
              title="Подходящих анкет пока нет"
              detail="Попробуйте другой город или вернитесь позже."
            />
          )
        }
      </Data>
    </>
  );
}
export function Matches({ id, user }: { id?: string; user: User }) {
  const s = useData<Match[]>("/matches"),
    m = useData<Message[]>(id ? "/matches/" + id + "/messages" : null);
  const [error, E] = useState(""),
    [busy, B] = useState(false),
    [extra, X] = useState<Row[]>([]);
  useEffect(() => X([]), [id]);
  return (
    <>
      <PageHead
        kicker="02 / ДИАЛОГИ"
        title="Сообщения"
        desc="Только взаимные знакомства."
      />
      <Data state={s}>
        {(r) =>
          items(r).length ? (
            <div className="list">
              {items(r).map((x) => (
                <A key={x.id} to={"/app/matches/" + x.id} cls="list-row">
                  <Icon name="chat" />
                  <div>
                    <b>{x.other_pet?.name ?? "Совпадение"}</b>
                    <p>{x.other_pet?.breed ?? ""}</p>
                  </div>
                  <Icon name="arrow" />
                </A>
              ))}
            </div>
          ) : (
            <Empty
              title="Пока ни одного совпадения"
              action={
                <A to="/app/discovery" cls="btn yellow">
                  Найти пару
                </A>
              }
            />
          )
        }
      </Data>
      {id && (
        <div className="card chat">
          <Data state={m}>
            {(r) => (
              <div className="messages">
                {[...items(r), ...extra]
                  .filter(
                    (x, i, all) => all.findIndex((v) => v.id === x.id) === i,
                  )
                  .map((x) => (
                    <div
                      className={
                        "bubble " + (x.sender_id === user.id ? "mine" : "")
                      }
                      key={x.id}
                    >
                      {x.text}
                      <small>{fmt(x.created_at)}</small>
                    </div>
                  ))}
              </div>
            )}
          </Data>
          {error && <Err error={error} />}
          <form
            className="compose"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const f = fd(e);
              B(true);
              try {
                await request("/matches/" + id + "/messages", "POST", {
                  text: f.text,
                });
                form.reset();
                const all = [...items(m.data ?? []), ...extra];
                const after = Math.max(0, ...all.map((x) => x.id));
                const next = await request(
                  "/matches/" + id + "/messages?after=" + after,
                );
                X((prev) => [...prev, ...items(next)]);
              } catch (e) {
                E((e as Error).message);
              } finally {
                B(false);
              }
            }}
          >
            <input
              name="text"
              required
              maxLength={3000}
              placeholder="Ваше сообщение"
              aria-label="Сообщение"
            />
            <Btn kind="yellow" type="submit" disabled={busy}>
              <Icon name="arrow" />
            </Btn>
          </form>
          <div className="actions">
            <Btn
              onClick={() => {
                const match = items(s.data ?? []).find(
                  (x) => String(x.id) === id,
                );
                const target = match?.other_pet?.owner_id;
                const reason = prompt("Причина жалобы");
                if (target && reason)
                  request("/reports", "POST", {
                    target_user_id: target,
                    reason,
                  })
                    .then(() => alert("Жалоба отправлена"))
                    .catch((e) => E(e.message));
              }}
            >
              Пожаловаться
            </Btn>
            <Btn
              onClick={() => {
                const match = items(s.data ?? []).find(
                  (x) => String(x.id) === id,
                );
                const target = match?.other_pet?.owner_id;
                if (target && confirm("Заблокировать пользователя?"))
                  request("/blocks/" + target, "POST")
                    .then(() => go("/app/matches"))
                    .catch((e) => E(e.message));
              }}
            >
              Заблокировать
            </Btn>
          </div>
          <Btn
            onClick={async () => {
              try {
                const all = [...items(m.data ?? []), ...extra];
                const after = Math.max(0, ...all.map((x) => x.id));
                const next = await request(
                  "/matches/" + id + "/messages?after=" + after,
                );
                X((prev) => [...prev, ...items(next)]);
              } catch (e) {
                E((e as Error).message);
              }
            }}
          >
            Загрузить новые сообщения
          </Btn>
        </div>
      )}
    </>
  );
}
