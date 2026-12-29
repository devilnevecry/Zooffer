import { useEffect, useRef, useState } from "react";
import {
  Heart,
  MessageCircle,
  Plus,
  Bell,
  Compass,
  Search,
  UsersRound,
  Footprints,
  Store,
  House,
  ArrowUpRight,
  MapPin,
} from "lucide-react";
import {
  Area,
  Options,
  Form,
  action,
  api,
  areas,
  breeds,
  date,
  edit,
  id,
  labels,
  meta,
  path,
  remove,
  send,
  t,
  url,
  useData,
  Safety,
  type User,
  type Entry,
  type Pet,
} from "./shared";
import "leaflet/dist/leaflet.css";
const routes: Record<string, Entry["kind"]> = {
  walks: "walk",
  lost: "lost",
  services: "service",
  groups: "group",
  shelters: "shelter",
  market: "catalog",
  posts: "post",
};
const types: Record<string, string> = {
  walk: "walks",
  lost: "lost",
  service: "services",
  group: "groups",
  shelter: "shelters",
  catalog: "market",
  post: "posts",
  question: "posts",
  story: "posts",
  place: "map",
  hazard: "map",
  comment: "posts",
};
export const shortcuts = [
  ["lost", Search],
  ["walk", Footprints],
  ["service", Store],
  ["shelter", House],
  ["group", UsersRound],
] as const;
export function Quick() {
  return (
    <div className="quick">
      {shortcuts.map(([k, Icon]) => (
        <a key={k} href={"/app/" + types[k]}>
          <Icon />
          <span>{labels[k]}</span>
        </a>
      ))}
    </div>
  );
}
function Compose({
  kind,
  user,
  parent,
}: {
  kind: Entry["kind"];
  user: User;
  parent?: string;
}) {
  const { data: pets } = useData<Pet[]>("pets");
  const key = [user.id, kind, parent].join("-");
  const [text, set] = useState(sessionStorage.getItem(key) || "");
  return (
    <details className="panel">
      <summary>
        <Plus size={20} />
        {kind === "comment"
          ? t("Ответить", "Reply")
          : t("Создать", "Create")} · {labels[kind]}
      </summary>
      <Form
        label={t("На проверку", "Submit for review")}
        submit={async (f) => {
          const body: Entry["body"] = String(f.get("body"));
          await api("entries", "POST", {
            area: f.get("area") || user.area,
            body,
            parent,
            kind,
            photo: f.get("photo") || null,
            breed: f.get("breed") || null,
            ...(kind === "walk"
              ? {
                  starts: new Date(String(f.get("starts"))).toISOString(),
                  capacity: Number(f.get("capacity")),
                }
              : {}),
          });
          sessionStorage.removeItem(key);
        }}
      >
        {kind !== "comment" && <Area value={user.area} />}
        {kind === "group" && (
          <label>
            {t("Порода", "Breed")}
            <select name="breed">
              <option value="">{t("Весь город", "Entire city")}</option>
              <Options items={breeds} />
            </select>
          </label>
        )}
        {kind === "walk" && (
          <>
            <label>
              {t("Начало встречи", "Start time")}
              <input name="starts" type="datetime-local" required />
            </label>
            <label>
              {t("Свободные места", "Places available")}
              <input name="capacity" type="number" required min={1} max={100} />
            </label>
          </>
        )}
        <label>
          {kind === "lost"
            ? t("Приметы и время пропажи", "Description and time last seen")
            : t("Текст", "Text")}
          <textarea
            name="body"
            required
            minLength={2}
            maxLength={1800}
            rows={4}
            value={text}
            onChange={(e) => {
              set(e.target.value);
              sessionStorage.setItem(key, e.target.value);
            }}
          />
        </label>
        <small>
          {t(
            "Без адресов и контактов. После проверки текст будет виден участникам.",
            "Do not include addresses or contacts. Members will see reviewed submissions.",
          )}
        </small>
        {pets?.some((p) => p.files?.photo?.state === "approved") && (
          <label>
            {t("Добавить одобренное фото", "Attach approved photo")}
            <select name="photo">
              <option value="">{t("Без фото", "None")}</option>
              {pets.map(
                (p) =>
                  p.files?.photo?.state === "approved" && (
                    <option key={p.id} value={p.files.photo.id}>
                      {p.name}
                    </option>
                  ),
              )}
            </select>
          </label>
        )}
      </Form>
    </details>
  );
}
function EntryCard({
  item: e,
  detail = false,
}: {
  item: Entry;
  detail?: boolean;
}) {
  const route = "entries/" + e.id;
  const href = "/app/" + types[e.kind] + "/" + e.id;
  function toggle(key: string, off: string, on: string) {
    const active = e.actions.includes(key);
    return (
      <button
        className="soft"
        aria-pressed={active}
        onClick={() =>
          action(() => api(route + "/" + key, active ? "DELETE" : "PUT"))
        }
      >
        {key === "react" && (
          <Heart size={17} fill={active ? "currentColor" : "none"} />
        )}
        {active ? on : off}
      </button>
    );
  }
  return (
    <article className="panel stack">
      <small>
        {labels[e.kind]} · {areas[e.area]} · {date(e.created)}{" "}
        {e.state !== "approved" && " · " + labels[e.state]}
      </small>
      {e.photo && e.state === "approved" && (
        <img
          className="wide"
          src={url + route + "/photo"}
          alt={t("Фото питомца", "Pet photo")}
        />
      )}
      <div className="copy">{e.body}</div>
      {e.breed && <strong>{breeds[e.breed]}</strong>}
      {e.kind === "walk" && e.starts && (
        <p>
          {date(e.starts)} · {e.participants}/{e.capacity}
        </p>
      )}
      {e.state === "approved" && (
        <div className="row">
          {["post", "question", "story", "comment"].includes(e.kind) &&
            toggle("react", String(e.reactions), String(e.reactions))}
          {!e.mine &&
            ["post", "question"].includes(e.kind) &&
            toggle(
              "follow",
              t("Подписаться", "Follow"),
              t("Отписаться", "Unfollow"),
            )}
          {!e.mine &&
            ["group", "walk"].includes(e.kind) &&
            toggle("join", t("Участвовать", "Join"), t("Выйти", "Leave"))}
          {!detail && e.kind !== "comment" && (
            <a className="btn plain" href={href}>
              <MessageCircle size={18} />
              {t("Открыть", "Open")}
            </a>
          )}
          {!e.mine &&
            ["service", "shelter", "lost", "catalog"].includes(e.kind) &&
            (e.actions.some((k) => k === "request" || k === "sighting") ? (
              <a className="btn soft" href="/app/inbox">
                {t("К сообщениям", "Open inbox")}
              </a>
            ) : (
              <details>
                <summary>
                  {e.kind === "lost"
                    ? t("Я видел питомца", "Report sighting")
                    : t("Оставить заявку", "Send request")}
                </summary>
                <Form
                  label={send}
                  next="/app/inbox"
                  submit={(f) =>
                    api(
                      route + (e.kind === "lost" ? "/sighting" : "/request"),
                      "PUT",
                      {
                        body: f.get("body"),
                        slot: f.get("slot")
                          ? new Date(String(f.get("slot"))).toISOString()
                          : null,
                      },
                    )
                  }
                >
                  <label>
                    {t(
                      "Личное сообщение без адреса и телефона",
                      "Private note without address or phone",
                    )}
                    <textarea
                      name="body"
                      minLength={2}
                      maxLength={1800}
                      required
                    />
                  </label>
                  {e.kind === "service" && (
                    <label>
                      {t(
                        "Желаемое время (необязательно)",
                        "Preferred time (optional)",
                      )}
                      <input type="datetime-local" name="slot" />
                    </label>
                  )}
                </Form>
              </details>
            ))}
        </div>
      )}
      {e.mine ? (
        <div className="row">
          {e.state !== "closed" && (
            <>
              <button
                className="plain"
                onClick={() => {
                  const body = prompt(edit, e.body);
                  if (body) action(() => api(route, "PUT", { body }));
                }}
              >
                {edit}
              </button>
              {["walk", "lost"].includes(e.kind) && (
                <button
                  className="soft"
                  onClick={() => action(() => api(route + "/close", "POST"))}
                >
                  {t("Закрыть", "Close")}
                </button>
              )}
            </>
          )}
          <button
            className="danger"
            onClick={() =>
              confirm(remove + "?") &&
              action(
                () => api(route, "DELETE"),
                detail ? "/app/feed" : undefined,
              )
            }
          >
            {remove}
          </button>
        </div>
      ) : (
        <Safety subject={e.id} />
      )}
    </article>
  );
}
function Detail({ user }: { user: User }) {
  const { data, waiting } = useData<Entry[]>("entries?item=" + id);
  const e = data?.[0],
    child = e?.kind === "group" ? "post" : "comment";
  const children = useData<Entry[]>("entries?parent=" + id);
  if (!data) return waiting;
  if (!e) return <p>{t("Запись недоступна", "Unavailable")}</p>;
  return (
    <>
      <EntryCard item={e} detail />
      {e.state === "approved" &&
        (["post", "question"].includes(e.kind) ||
          (e.kind === "group" && (e.actions.includes("join") || e.mine))) && (
          <>
            <Compose parent={e.id} user={user} kind={child} />
            {children.data?.map((i) => <EntryCard key={i.id} item={i} />) ??
              children.waiting}
          </>
        )}
    </>
  );
}
function MapView({ items }: { items: Entry[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const tiles = meta("tiles");
  const [failed, set] = useState(false);
  useEffect(() => {
    if (!tiles || !ref.current || failed) return;
    let active = true,
      clear = () => {};
    void import("leaflet").then((L) => {
      if (!active || !ref.current) return;
      const map = L.map(ref.current, { scrollWheelZoom: false }).setView(
        [51.53, 46.02],
        11,
      );
      L.tileLayer(tiles, {
        attribution: (meta("credit") || "").replace(/[<>]/g, ""),
        maxZoom: 13,
      })
        .on("tileerror", () => set(true))
        .addTo(map);
      for (const [i, k] of (["north", "center", "south"] as const).entries()) {
        const count = items.filter((e) => e.area === k).length;
        if (count)
          L.circle([51.53 + (1 - i) * 0.04, 46.02], { radius: 1500 })
            .addTo(map)
            .bindTooltip(areas[k] + " · " + count, { permanent: true });
      }
      clear = () => {
        map.remove();
      };
    });
    return () => {
      active = false;
      clear();
    };
  }, [items, tiles, failed]);
  return tiles && !failed ? (
    <div
      ref={ref}
      className="map"
      role="region"
      aria-label={t("Карта районов", "Area map")}
    />
  ) : (
    <div className="status">
      <MapPin size={18} />{" "}
      {t(
        "Карта недоступна. Выберите район в списке, геолокация не нужна.",
        "Map unavailable. Choose an area below. No GPS required.",
      )}
    </div>
  );
}
export function Community({ user }: { user: User }) {
  const [tab, select] = useState(0),
    [area, filter] = useState(""),
    [query, search] = useState("");
  const map = path === "map",
    home = path === "feed";
  const kind: Entry["kind"] =
    (map
      ? (["place", "walk", "lost", "hazard", "service"] as const)[tab]
      : home
        ? (["post", "post", "question", "story"] as const)[tab]
        : routes[path]) || "post";
  const { data, waiting } = useData<Entry[]>(
    "entries?kind=" +
      kind +
      (area ? "&area=" + area : "") +
      (home && tab === 1 ? "&following=true" : ""),
  );
  if (id) return <Detail user={user} />;
  if (kind === "catalog")
    return (
      <p className="status">
        {t(
          "Каталог закрыт до проверки продавцов. Покупки недоступны.",
          "Catalogue pending seller review. Purchases unavailable.",
        )}
      </p>
    );
  const list = data?.filter((e) =>
    e.body.toLowerCase().includes(query.toLowerCase()),
  );
  const tabs = map
    ? ["place", "walk", "lost", "hazard", "service"].map((k) => labels[k])
    : [
        t("Рядом", "Nearby"),
        t("Подписки", "Following"),
        t("Вопросы", "Questions"),
        t("Истории", "Stories"),
      ];
  return (
    <>
      {home && <Quick />}
      {(home || map) && (
        <div className="tabs">
          {tabs.map((v, i) => (
            <button key={i} aria-pressed={tab === i} onClick={() => select(i)}>
              {v}
            </button>
          ))}
        </div>
      )}
      {map && data && <MapView items={data} />}
      {!home && (
        <div className="row filter">
          <label>
            {t("Район", "Area")}
            <select onChange={(e) => filter(e.target.value)}>
              <option value="">{t("Все районы", "All areas")}</option>
              <Options items={areas} />
            </select>
          </label>
          <label>
            {t("Поиск", "Search")}
            <input type="search" onChange={(e) => search(e.target.value)} />
          </label>
        </div>
      )}
      <Compose user={user} key={kind} kind={kind} />
      {!list ? (
        waiting
      ) : list.length ? (
        list.map((e) => <EntryCard key={e.id} item={e} />)
      ) : (
        <section className="emptylist stack panel">
          <Compass size={40} />
          <h2>{t("Здесь пока тихо", "Nothing here yet")}</h2>
          <p>
            {t(
              "Когда участники опубликуют записи, вы увидите их здесь.",
              "You’ll see community posts here once they are published.",
            )}
          </p>
        </section>
      )}
    </>
  );
}
type Room = { id: string; name: string; target: string };
type RequestItem = {
  slot: string | null;
  id: string;
  body: string;
  title: string;
  mine: boolean;
  kind: string;
  state: string;
};
export function Inbox() {
  const rooms = useData<Room[]>("matches", 8000);
  const requests = useData<RequestItem[]>("requests", 8000);
  const messages = useData<RequestItem[]>(id ? "matches/" + id : "", 2500);
  const [text, set] = useState("");
  const room = rooms.data?.find((r) => r.id === id);
  if (id)
    return room ? (
      <section className="panel stack">
        <h2>{room.name}</h2>
        <p>
          {t(
            "Обсудите документы, происхождение и встречу в общественном месте.",
            "Discuss evidence, lineage and a meeting in a public place.",
          )}
        </p>
        <div className="stack" role="log">
          {messages.data?.map((m) => (
            <div key={m.id} className={m.mine ? "status" : "copy"}>
              {m.body}
            </div>
          )) ?? messages.waiting}
        </div>
        <Form
          label={send}
          submit={() =>
            api("matches/" + id, "POST", {
              body: text,
              nonce: crypto.randomUUID(),
            })
          }
          next={() => set("")}
        >
          <label>
            {t("Сообщение", "Message")}
            <textarea
              required
              maxLength={1500}
              value={text}
              onChange={(e) => set(e.target.value)}
            />
          </label>
        </Form>
        <Safety subject={room.target} />
        <button
          className="danger"
          onClick={() =>
            confirm(t("Закрыть чат?", "Close chat?")) &&
            action(() => api("matches/" + id, "DELETE"), "/app/inbox")
          }
        >
          {t("Закрыть чат", "Close chat")}
        </button>
      </section>
    ) : rooms.data ? (
      <p>{t("Чат закрыт", "Chat closed")}</p>
    ) : (
      rooms.waiting
    );
  return (
    <>
      <h2>{t("Знакомства", "Matches")}</h2>
      {rooms.data?.map((r) => (
        <a key={r.id} className="panel row link" href={"/app/matches/" + r.id}>
          {r.name}
          <ArrowUpRight />
        </a>
      )) ?? rooms.waiting}
      {rooms.data?.length === 0 && (
        <p>
          {t(
            "Чаты появятся после взаимной симпатии.",
            "Chats open after mutual likes.",
          )}
        </p>
      )}
      <h2>{t("Заявки и наблюдения", "Requests and sightings")}</h2>
      {requests.data?.map((r) => (
        <article key={r.id} className="panel stack">
          <small>
            {labels[r.kind]} · {labels[r.state]}
          </small>
          <strong>{r.title}</strong>
          {r.slot && <p>{date(r.slot)}</p>}
          <p>{r.body}</p>
          {r.kind === "request" && (
            <div className="row">
              {(r.mine
                ? ["open", "accepted"].includes(r.state)
                  ? ["cancelled"]
                  : []
                : r.state === "open"
                  ? ["accepted", "declined"]
                  : r.state === "accepted"
                    ? ["done"]
                    : []
              ).map((state) => (
                <button
                  key={state}
                  onClick={() =>
                    action(() =>
                      api("requests/" + r.id + "?state=" + state, "POST"),
                    )
                  }
                >
                  {labels[state]}
                </button>
              ))}
            </div>
          )}
        </article>
      )) ?? requests.waiting}
      {requests.data?.length === 0 && (
        <p>{t("Новых заявок нет", "No requests")}</p>
      )}
    </>
  );
}
export function Notices() {
  const { data, waiting } =
    useData<{ id: string; kind: string; subject: string; seen: boolean }[]>(
      "notices",
    );
  return !data ? (
    waiting
  ) : data.length ? (
    <>
      {data.map((n) => (
        <a
          key={n.id}
          className="panel row link"
          href={
            "/app/" +
            (n.kind === "match"
              ? "matches"
              : n.kind === "lost"
                ? "lost"
                : "posts") +
            "/" +
            n.subject
          }
        >
          <Bell />
          {labels[n.kind]}
          {!n.seen && " •"}
        </a>
      ))}
      <button onClick={() => action(() => api("notices", "POST"))}>
        {t("Прочитано", "Mark read")}
      </button>
    </>
  ) : (
    <a href="/app/settings">
      {t("Настроить уведомления", "Notification settings")}
    </a>
  );
}
export function Staff({ user }: { user: User }) {
  const { data, waiting } = useData<
    { category: string; title: string; id: string }[]
  >(user.elevated && user.staff === "moderator" ? "staff" : "");
  const support = useData<{ tickets: { id: string; body: string }[] }>(
    user.elevated && user.staff === "support" ? "staff/support" : "",
  );
  if (!user.staff) return <p>{t("Доступ ограничен", "Access restricted")}</p>;
  if (!user.elevated)
    return (
      <Form submit={(f) => api("auth/mfa", "POST", { code: f.get("code") })}>
        <label>
          {t("Одноразовый код", "One-time code")}
          <input inputMode="numeric" name="code" required pattern="[0-9]{6}" />
        </label>
      </Form>
    );
  if (user.staff === "support")
    return support.data ? (
      <>
        {support.data.tickets.map((s) => (
          <p key={s.id}>{s.body}</p>
        ))}
        {!support.data.tickets.length && t("Обращений нет", "No tickets")}
      </>
    ) : (
      support.waiting
    );
  return !data ? (
    waiting
  ) : !data.length ? (
    <p>{t("Очередь пуста", "Queue empty")}</p>
  ) : (
    <>
      {data.map((x) => (
        <section className="panel stack" key={x.id}>
          <strong>{labels[x.category]}</strong>
          <p>{x.title}</p>
          {x.category === "media" && (
            <img alt={labels.media} src={url + "media/" + x.id} />
          )}
          <Form
            submit={(f) =>
              api("staff/" + x.category + "/" + x.id, "POST", {
                reason: f.get("reason"),
                approve: f.get("decision") === "yes",
                ...(f.get("revision")
                  ? {
                      revision: f.get("revision"),
                      expires: new Date(String(f.get("expires"))).toISOString(),
                      lineage: String(f.get("lineage")).split(","),
                    }
                  : {}),
              })
            }
          >
            <label>
              {t("Решение", "Decision")}
              <select required name="decision">
                <option value="">—</option>
                <option value="yes">
                  {x.category === "report"
                    ? t("Скрыть", "Hide")
                    : t("Одобрить", "Approve")}
                </option>
                <option value="no">{t("Отклонить", "Reject")}</option>
              </select>
            </label>
            {x.category === "media" && x.title.startsWith("proof") && (
              <>
                <label>
                  {t("Версия правил", "Policy revision")}
                  <input name="revision" />
                </label>
                <label>
                  {t("Срок", "Expiry")}
                  <input type="datetime-local" name="expires" />
                </label>
                <label>
                  {t(
                    "Коды предков через запятую",
                    "Ancestor IDs, comma separated",
                  )}
                  <input name="lineage" />
                </label>
              </>
            )}
            <label>
              {t("Основание", "Reason")}
              <input required minLength={3} name="reason" />
            </label>
          </Form>
        </section>
      ))}
    </>
  );
}
