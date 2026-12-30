import { useQuery } from "@tanstack/react-query";
import {
  Check,
  Footprints,
  LocateFixed,
  Map as MapIcon,
  MapPin,
  Plus,
  Search,
  TriangleAlert,
} from "lucide-react";
import { type FormEvent, lazy, Suspense, useState } from "react";
import { Link, NavLink, useNavigate, useParams } from "react-router-dom";
import { api, formatDate, label, locale, type Model, params, refresh, t, take, upload } from "./client";
import { SafetyTools } from "./feed";
import { Badge, Busy, Confirm, Empty, Loading, Picture, Remote, Title, useAction, useApp } from "./ui";

const DistrictMap = lazy(() => import("./DistrictMap"));
type Card = Model<"LocalCard">;
type Kind = Card["kind"];
const icon = { lost: Search, walk: Footprints, place: MapPin, hazard: TriangleAlert };
function prefix(kind: Kind | "map") {
  return kind === "map"
    ? "/app/map"
    : kind === "walk"
      ? "/app/walks"
      : kind === "lost"
        ? "/app/lost"
        : "/app/places";
}
function category(kind: Kind) {
  return {
    lost: t("Потеряшки", "Lost & found"),
    walk: t("Прогулки", "Walks"),
    place: t("Места", "Places"),
    hazard: t("Опасности", "Hazards"),
  }[kind];
}
function heading(p: Card) {
  if (!p.lost_kind) return category(p.kind);
  const what = p.species === "dog" ? t("собака", "Dog") : t("кошка", "Cat");
  return p.lost_kind === "found"
    ? t(`Найдена ${what}`, `${what} found`)
    : t(`Пропала ${what}`, `${what} missing`);
}
function useAreas() {
  const { refData, me } = useApp();
  return refData.districts.filter((v) => v.city === me.city);
}
export function DistrictField({ initial }: { initial?: string }) {
  const { me } = useApp();
  return (
    <label>
      {t("Район", "District")}
      <select name="district" defaultValue={initial ?? me.district} required>
        {useAreas().map((d) => (
          <option key={d.id} value={d.id}>
            {label(d)}
          </option>
        ))}
      </select>
    </label>
  );
}
export function AreaFilter({ value, change }: { value: string; change: (v: string) => void }) {
  const areas = useAreas();
  const [info, show] = useState("");
  const [busy, set] = useState(false);
  function locate() {
    const manual = () => {
      show(
        t(
          "Геолокация недоступна. Выберите район вручную.",
          "Location unavailable. Select a district manually.",
        ),
      );
      set(false);
    };
    if (!navigator.geolocation) {
      manual();
      return;
    }
    set(true);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        // Keep GPS inside this callback. Use a coarse approximation only to suggest a district.
        const nearest = areas
          .map((d) => ({
            d,
            distance: Math.hypot(
              (coords.latitude - d.lat) * 111,
              (coords.longitude - d.lon) * 111 * Math.cos((d.lat * Math.PI) / 180),
            ),
          }))
          .sort((a, b) => a.distance - b.distance)[0];
        if (!nearest || nearest.distance > 20) {
          manual();
          return;
        }
        change(nearest.d.id);
        show(
          t(
            "Ближайший район определён приблизительно. Уточните его в списке.",
            "Approximate district selected. Check the list to confirm.",
          ),
        );
        set(false);
      },
      manual,
      { enableHighAccuracy: false, timeout: 6000, maximumAge: 0 },
    );
  }
  return (
    <>
      <label>
        {t("Район", "District")}
        <select
          value={value}
          onChange={(e) => {
            change(e.target.value);
            show("");
          }}
        >
          <option value="">{t("Весь город", "Citywide")}</option>
          {areas.map((d) => (
            <option key={d.id} value={d.id}>
              {label(d)}
            </option>
          ))}
        </select>
      </label>
      <div>
        <button type="button" className="link" disabled={busy} onClick={locate}>
          <LocateFixed />
          {busy ? t("Определяем…", "Locating…") : t("Подсказать район", "Suggest district")}
        </button>
        <small role="status">
          {info ||
            t(
              "Координаты обрабатываются только на этом устройстве.",
              "Coordinates are processed on this device only.",
            )}
        </small>
      </div>
    </>
  );
}
export function MapPanel({
  items,
  select,
}: {
  items: { district: string }[];
  select: (v: string) => void;
}) {
  const query = useQuery({ queryKey: ["source"], queryFn: () => take(api.GET("/api/v1/map/source")) });
  const [active, set] = useState(false);
  return (
    <Remote query={query}>
      {(source) => (
        <div className="stack location-tile">
          <div>
            <strong className="row">
              <MapIcon />
              {t("Карта районов", "District map")}
            </strong>
            <p>
              {!source.enabled
                ? t(
                    "Подложка карты пока недоступна. Районы и объявления доступны в списке.",
                    "Map tiles are unavailable. Browse districts and notices in the list.",
                  )
                : t(
                    "Метки показывают число записей на странице по районам. Точные места встреч скрыты.",
                    "Markers count entries on this page by district. Exact meeting points stay hidden.",
                  )}
            </p>
          </div>
          {source.enabled && (
            <>
              {active && (
                <Suspense fallback={<Loading />}>
                  <DistrictMap items={items} select={select} attribution={source.attribution} />
                </Suspense>
              )}
              <button
                className="primary"
                type="button"
                onClick={() => set(!active)}
                aria-expanded={active}
              >
                {active ? t("Скрыть карту", "Hide map") : t("Показать карту", "Show map")}
              </button>
              <small>
                {source.fixture
                  ? t("Тестовая сетка без данных провайдера.", "Test grid without provider data.")
                  : t(
                      "При открытии сервер запросит карту города у поставщика.",
                      "Opening the map requests city tiles through our server.",
                    )}
              </small>
            </>
          )}
        </div>
      )}
    </Remote>
  );
}
function LocalCard({ data: p, full = false }: { data: Card; full?: boolean }) {
  const Icon = icon[p.kind];
  const area = label(useAreas().find((v) => v.id === p.district));
  return (
    <article className="panel stack area-card">
      <div className="row">
        <span className={`stamp ${p.kind === "hazard" ? "bad" : ""}`}>
          <Icon />
        </span>
        <div className="grow">
          <small>
            {heading(p)} · {area}
          </small>
          {full ? (
            <strong>{p.title}</strong>
          ) : (
            <h2>
              <Link to={`${prefix(p.kind)}/${p.id}`}>{p.title}</Link>
            </h2>
          )}
        </div>
        {p.mine && <Badge state={p.state} />}
      </div>
      {p.photo && <img src={`/api/v1/local/${p.id}/image`} className="post-photo" alt={p.title} />}
      <p className="body-text">{p.body}</p>
      {p.kind === "walk" ? (
        <div className="row between">
          <strong>{formatDate(p.starts)}</strong>
          <span className="badge">
            {p.going && <Check />}
            {t("Участники", "Attending")} · {p.participants} / {p.capacity}
          </span>
        </div>
      ) : (
        <>
          {p.kind === "lost" && (
            <small>
              {t("Последняя встреча", "Last seen")} · {formatDate(p.starts)}
            </small>
          )}
          {p.state !== "closed" && (
            <small>
              {t("Действует до", "Expires on")} {formatDate(p.ends)}
            </small>
          )}
        </>
      )}
      {full && !p.mine && (
        <SafetyTools
          submit={(body) => take(api.POST("/api/v1/local/{item}/flag", { ...params(p.id), body }))}
        />
      )}
    </article>
  );
}
export function LocalList({ mode }: { mode: "map" | "walk" | "lost" }) {
  const [district, setArea] = useState("");
  const [mine, personal] = useState(false);
  const [kind, filter] = useState<Kind>();
  const [cursor, page] = useState<string>();
  const effective = mode === "map" ? kind : mode;
  function select(v: string) {
    page(undefined);
    setArea(v);
  }
  const query = useQuery({
    queryKey: ["local", mode, effective, district, mine, cursor],
    queryFn: () =>
      take(
        api.GET("/api/v1/local", {
          params: { query: { kind: effective, district: district || undefined, mine, cursor } },
        }),
      ),
    refetchInterval: 30000,
  });
  const create =
    mode === "walk"
      ? t("Создать прогулку", "Plan a walk")
      : mode === "lost"
        ? t("Добавить объявление", "Create notice")
        : t("Добавить место или опасность", "Add a place or hazard");
  return (
    <>
      <Title>{mode === "map" ? t("Рядом с вами", "Around you") : category(mode)}</Title>
      <div className="segment tabs">
        <NavLink to="/app/map">{t("Карта", "Map")}</NavLink>
        <NavLink to="/app/walks">{category("walk")}</NavLink>
        <NavLink to="/app/lost">{category("lost")}</NavLink>
      </div>
      <Link className="primary" to={`${mode === "map" ? "/app/places" : prefix(mode)}/new`}>
        <Plus />
        {create}
      </Link>
      {mode === "map" && (
        <div className="row between">
          <Link to="/app/services?map=1">{t("Услуги на карте", "Map of services")}</Link>
          <Link to="/app/shelters?map=1">{t("Приюты на карте", "Shelter map")}</Link>
        </div>
      )}
      <section className="panel stack tight">
        {mode === "map" && (
          <label>
            {t("Показывать", "Show")}
            <select
              value={kind ?? ""}
              onChange={(e) => {
                page(undefined);
                filter((Object.keys(icon) as Kind[]).find((k) => k === e.target.value));
              }}
            >
              <option value="">{t("Все категории", "All categories")}</option>
              {(Object.keys(icon) as Kind[]).map((k) => (
                <option key={k} value={k}>
                  {category(k)}
                </option>
              ))}
            </select>
          </label>
        )}
        <AreaFilter value={district} change={select} />
        <label className="tick">
          <input
            type="checkbox"
            checked={mine}
            onChange={(e) => {
              page(undefined);
              personal(e.target.checked);
            }}
          />
          {t("Мои записи, включая закрытые", "My notices, including closed")}
        </label>
      </section>
      <Remote query={query}>
        {(items) => (
          <>
            {mode === "map" && <MapPanel items={items} select={select} />}
            {cursor && (
              <button type="button" onClick={() => page(undefined)}>
                {t("К началу", "First page")}
              </button>
            )}
            {items.length ? (
              items.map((item) => <LocalCard key={item.id} data={item} />)
            ) : (
              <Empty
                icon={mode === "walk" ? Footprints : Search}
                title={t("Здесь пока пусто", "Nothing here yet")}
                text={t(
                  "Выберите другой район или вернитесь позже.",
                  "Try another area or come back later.",
                )}
              />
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
export function localTime(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
export function isoTime(data: FormData, name: string) {
  return new Date(String(data.get(name))).toISOString();
}
export function LocalCreate({ mode }: { mode: "lost" | "walk" | "place" }) {
  const action = useAction();
  const [key] = useState(() => crypto.randomUUID());
  const [file, setFile] = useState<File | null>(null);
  const navigate = useNavigate();
  const lost = mode === "lost",
    walk = mode === "walk";
  const now = localTime(new Date());
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const body = {
      key,
      title: String(data.get("title")),
      body: String(data.get("body")),
      district: String(data.get("district")),
    };
    void action.run(async () => {
      const result = lost
        ? await take(
            api.POST("/api/v1/lost", {
              body: {
                ...body,
                starts: isoTime(data, "starts"),
                species: data.get("species") === "cat" ? "cat" : "dog",
                lost_kind: data.get("kind") === "found" ? "found" : "missing",
                alerts: data.has("alerts"),
                shared: data.has("shared"),
                media_id: file ? await upload(file, "photo") : null,
              },
            }),
          )
        : walk
          ? await take(
              api.POST("/api/v1/walks", {
                body: {
                  ...body,
                  starts: isoTime(data, "starts"),
                  capacity: Number(data.get("capacity")),
                  public_place: data.has("public"),
                },
              }),
            )
          : await take(
              api.POST("/api/v1/places", {
                body: { ...body, kind: data.get("kind") === "place" ? "place" : "hazard" },
              }),
            );
      refresh("local");
      navigate(`${prefix(mode)}/${result.id}`, { replace: true });
    });
  }
  return (
    <>
      <Title back={mode === "place" ? "/app/map" : prefix(mode)}>
        {lost
          ? t("Поиск питомца", "Pet search")
          : walk
            ? t("Новая прогулка", "New walk")
            : t("Место на карте", "Map entry")}
      </Title>
      <form className="panel stack" onSubmit={submit}>
        <p>
          {lost
            ? t(
                "Поиск действует 72 часа с момента создания. Наблюдения увидите только вы.",
                "The search lasts 72 hours from creation. Only you can read sightings.",
              )
            : walk
              ? t(
                  "Договоритесь о встрече в людном месте. Держите животных под присмотром.",
                  "Meet in a busy public place and keep pets under supervision.",
                )
              : t(
                  "Предупреждения видны два дня, места — год. Все записи проходят проверку.",
                  "Hazards stay visible for two days and places for one year. All entries are reviewed.",
                )}
        </p>
        {lost && (
          <div className="fields">
            <label>
              {t("Ситуация", "Situation")}
              <select name="kind">
                <option value="missing">{t("Пропал", "Missing")}</option>
                <option value="found">{t("Нашёлся", "Found")}</option>
              </select>
            </label>
            <label>
              {t("Вид", "Species")}
              <select name="species">
                <option value="dog">{t("Собака", "Dog")}</option>
                <option value="cat">{t("Кошка", "Cat")}</option>
              </select>
            </label>
          </div>
        )}
        {mode === "place" && (
          <label>
            {t("Категория", "Category")}
            <select name="kind">
              <option value="place">{t("Полезное место", "Useful place")}</option>
              <option value="hazard">{t("Опасность", "Hazard")}</option>
            </select>
          </label>
        )}
        <DistrictField />
        {(lost || walk) && (
          <label>
            {walk ? t("Начало прогулки", "Walk starts") : t("Когда видели", "Last seen")}
            <input
              type="datetime-local"
              name="starts"
              min={walk ? now : undefined}
              max={lost ? now : undefined}
              required
            />
            <small>
              {t("Время на вашем устройстве", "Time on your device")} ·{" "}
              {Intl.DateTimeFormat().resolvedOptions().timeZone}
            </small>
          </label>
        )}
        <label>
          {t("Заголовок", "Title")}
          <input name="title" required minLength={2} maxLength={90} />
        </label>
        <label>
          {t("Описание", "Description")}
          <textarea name="body" rows={4} minLength={3} maxLength={900} required />
          <small>
            {t(
              "Не указывайте адрес, координаты и контакты. Можно назвать общественное место.",
              "Skip addresses, coordinates and contacts. You can name a public landmark.",
            )}
          </small>
        </label>
        {walk && (
          <>
            <label>
              {t("Участники, включая вас", "Capacity, including you")}
              <input type="number" min={2} max={40} defaultValue={4} name="capacity" required />
            </label>
            <label className="tick">
              <input type="checkbox" name="public" required />
              {t("Встреча пройдёт в общественном месте", "We will meet in a public place")}
            </label>
          </>
        )}
        {lost && (
          <>
            <Picture onPick={setFile} />
            <label className="tick">
              <input type="checkbox" name="alerts" />
              {t(
                "Оповестить подписчиков района после проверки",
                "Alert subscribers in this district after review",
              )}
            </label>
            <label className="tick">
              <input type="checkbox" name="shared" />
              {t(
                "Открыть объявление с фото по ссылке без входа до закрытия поиска. Ссылкой можно поделиться.",
                "Allow anyone with a link to see this notice and photo until the search ends. The link can be shared.",
              )}
            </label>
          </>
        )}
        {action.feedback}
        <Busy busy={action.busy}>{t("Отправить на проверку", "Send for review")}</Busy>
      </form>
    </>
  );
}
function SightingForm({ data: p }: { data: Card }) {
  const action = useAction();
  const [key, renew] = useState(() => crypto.randomUUID());
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      data = new FormData(form);
    void action.run(
      async () => {
        await take(
          api.POST("/api/v1/lost/{item}/sightings", {
            ...params(p.id),
            body: {
              key,
              body: String(data.get("body")),
              district: String(data.get("district")),
              seen_at: isoTime(data, "seen_at"),
            },
          }),
        );
        form.reset();
        renew(crypto.randomUUID());
      },
      t("Наблюдение отправлено лично автору.", "Sighting sent privately to the author."),
    );
  }
  return (
    <form className="panel stack" onSubmit={submit}>
      <h2>{t("Видели питомца?", "Seen this pet?")}</h2>
      <DistrictField initial={p.district} />
      <label>
        {t("Время встречи", "Seen at")}
        <input
          name="seen_at"
          type="datetime-local"
          min={localTime(new Date(p.starts))}
          max={localTime(new Date())}
          required
        />
      </label>
      <label>
        {t("Что заметили", "What did you notice?")}
        <textarea name="body" rows={3} minLength={3} maxLength={500} required />
      </label>
      <small>
        {t(
          "Только для автора. Не указывайте адрес и контакты. Остерегайтесь просьб перевести деньги.",
          "Private to the author. Leave out addresses and contacts. Beware of requests for money.",
        )}
      </small>
      {action.feedback}
      <Busy busy={action.busy}>{t("Сообщить о встрече", "Report sighting")}</Busy>
    </form>
  );
}
function Sightings({ item }: { item: string }) {
  const areas = useAreas();
  const query = useQuery({
    queryKey: ["sightings", item],
    queryFn: () => take(api.GET("/api/v1/lost/{item}/sightings", params(item))),
    refetchInterval: 15000,
    staleTime: 0,
  });
  return (
    <section className="panel stack">
      <h2>{t("Личные наблюдения", "Private sightings")}</h2>
      <Remote query={query}>
        {(items) =>
          items.length ? (
            items.map((v) => (
              <article className="stack comment" key={v.id}>
                <small>
                  {label(areas.find((d) => d.id === v.district))} · {formatDate(v.seen_at)}
                </small>
                <p className="body-text">{v.body}</p>
                <SafetyTools
                  submit={(body) =>
                    take(
                      api.POST("/api/v1/lost/{item}/sightings/{entry}/flag", {
                        params: { path: { item, entry: v.id } },
                        body,
                      }),
                    )
                  }
                />
              </article>
            ))
          ) : (
            <p>{t("Пока никто не откликнулся.", "No sightings yet.")}</p>
          )
        }
      </Remote>
    </section>
  );
}
function EditSearch({ data: p }: { data: Card }) {
  const action = useAction();
  return (
    <details>
      <summary>{t("Изменить описание или доступ", "Edit description or access")}</summary>
      <form
        className="panel stack"
        onSubmit={(event) => {
          event.preventDefault();
          const fields = new FormData(event.currentTarget);
          void action.run(
            async () => {
              await take(
                api.PATCH("/api/v1/lost/{item}", {
                  ...params(p.id),
                  body: {
                    revision: p.revision,
                    body: String(fields.get("body")),
                    shared: fields.has("shared"),
                  },
                }),
              );
              refresh("local");
            },
            t("Изменения сохранены.", "Changes saved."),
          );
        }}
      >
        <label>
          {t("Описание", "Description")}
          <textarea name="body" minLength={3} maxLength={900} required defaultValue={p.body} rows={4} />
        </label>
        <label className="tick">
          <input type="checkbox" name="shared" defaultChecked={p.shared} />
          {t(
            "Открыть объявление и фото по ссылке без входа",
            "Allow public access to this notice and photo by link",
          )}
        </label>
        <small>
          {t(
            "Изменения текста требуют новой проверки. Срок не продлевается, повторных оповещений нет.",
            "Text edits require review. The expiry stays the same and no repeat alerts are sent.",
          )}
        </small>
        {action.feedback}
        <Busy busy={action.busy}>{t("Сохранить изменения", "Save changes")}</Busy>
      </form>
    </details>
  );
}

function Manage({ data: p }: { data: Card }) {
  const action = useAction();
  const walk = p.kind === "walk",
    lost = p.kind === "lost";
  if (p.state === "closed")
    return (
      <p className="notice" role="status">
        {p.outcome === "home"
          ? t("Питомец дома. Поиск завершён.", "Pet home. Search ended.")
          : t("Запись закрыта. Другие её уже не видят.", "Closed. No longer visible to others.")}
      </p>
    );
  function close(home: boolean) {
    void action.run(async () => {
      await take(api.POST("/api/v1/local/{item}/close", { ...params(p.id), body: { home } }));
      refresh("local", "alerts");
    });
  }
  return (
    <>
      {p.state === "pending" && (
        <p className="notice">
          {t(
            "Пока запись видите только вы. Она станет доступна после проверки.",
            "Only you can see this entry until review.",
          )}
        </p>
      )}
      {p.state === "rejected" && (
        <p className="notice bad">
          {t(
            "Объявление отклонено. Проверьте правила и создайте новую запись.",
            "Entry declined. Check the rules and submit again.",
          )}
        </p>
      )}
      {lost && <EditSearch data={p} />}
      {p.shared && p.state === "published" && (
        <a className="button" href={`/lost/${p.id}?lang=${locale()}`}>
          {t("Открыть публичную ссылку", "View public link")}
        </a>
      )}
      <div className="row">
        {lost && (
          <Confirm
            busy={action.busy}
            title={t("Питомец дома", "Pet home")}
            body={t(
              "Ссылка перестанет работать, наблюдения будут удалены.",
              "The link will stop working and sightings will be deleted.",
            )}
            action={() => close(true)}
          />
        )}
        <Confirm
          busy={action.busy}
          title={
            walk
              ? t("Отменить прогулку", "Cancel walk")
              : lost
                ? t("Завершить поиск", "End search")
                : t("Закрыть запись", "Close entry")
          }
          body={
            lost
              ? t(
                  "Поиск остановится, личные наблюдения будут удалены.",
                  "This stops the search and deletes sightings.",
                )
              : t(
                  "Запись перестанет быть видна в городе.",
                  "The entry will disappear from the city list.",
                )
          }
          action={() => close(false)}
        />
      </div>
      {action.feedback}
      {lost && p.state === "published" && <Sightings item={p.id} />}
    </>
  );
}
function RSVP({ data: p }: { data: Card }) {
  const action = useAction();
  if (new Date(p.starts).getTime() < Date.now())
    return <p>{t("Прогулка уже началась.", "Walk already started.")}</p>;
  if (!p.going && p.capacity === p.participants)
    return <p>{t("Все места заняты.", "No places left.")}</p>;
  return (
    <>
      <p>
        {t(
          "Выбирайте людное место. Если передумали, освободите место для других.",
          "Meet in public. If you change your mind, free your place for others.",
        )}
      </p>
      <button
        className={p.going ? "button" : "primary"}
        type="button"
        disabled={action.busy}
        onClick={() =>
          void action.run(async () => {
            try {
              await take(
                api.PUT("/api/v1/walks/{item}/rsvp", { ...params(p.id), body: { enabled: !p.going } }),
              );
            } finally {
              refresh("local");
            }
          })
        }
      >
        {p.going ? t("Отменить участие", "Leave walk") : t("Я пойду", "Join walk")}
      </button>
      {action.feedback}
    </>
  );
}
export function LocalDetail() {
  const id = useParams().id ?? "";
  const query = useQuery({
    queryKey: ["local", "entry", id],
    queryFn: () => take(api.GET("/api/v1/local/{item}", params(id))),
    refetchInterval: 15000,
    staleTime: 0,
  });
  return (
    <Remote query={query}>
      {(p) => (
        <>
          <Title back={p.kind === "lost" || p.kind === "walk" ? prefix(p.kind) : "/app/map"}>
            {heading(p)}
          </Title>
          <LocalCard data={p} full />
          {p.mine ? (
            <Manage data={p} />
          ) : p.kind === "walk" ? (
            <RSVP data={p} />
          ) : p.kind === "lost" ? (
            <SightingForm key={p.id} data={p} />
          ) : null}
        </>
      )}
    </Remote>
  );
}
