import { useQuery } from "@tanstack/react-query";
import {
  BadgeCheck,
  Building2,
  ClipboardList,
  HeartHandshake,
  Package,
  Plus,
  Search,
} from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, NavLink, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, formatDate, label, type Model, params, refresh, t, take, upload } from "./client";
import { SafetyTools } from "./feed";
import { AreaFilter, DistrictField, isoTime, localTime, MapPanel } from "./local";
import { Badge, Busy, Confirm, Empty, Picture, Remote, Title, useAction, useApp } from "./ui";

type Kind = Model<"ListingKind">;
type Category = Model<"ListingCategory">;
type Listing = Model<"Listing">;
export const paths = { service: "/app/services", shelter: "/app/shelters", product: "/app/market" };
const icons = { service: Building2, shelter: HeartHandshake, product: Package };
const categories: Record<Kind, Category[]> = {
  service: ["grooming", "training", "sitting", "veterinary"],
  shelter: ["shelter"],
  product: ["food", "gear", "care"],
};
export function categoryName(category: Category) {
  return {
    grooming: t("Груминг", "Grooming"),
    training: t("Кинология", "Dog training"),
    sitting: t("Передержка", "Pet sitting"),
    veterinary: t("Ветеринария", "Veterinary care"),
    shelter: t("Приют", "Shelter"),
    food: t("Питание", "Food"),
    gear: t("Амуниция", "Accessories"),
    care: t("Уход", "Care supplies"),
  }[category];
}
function section(kind: Kind) {
  return {
    service: t("Услуги", "Services"),
    shelter: t("Приюты", "Shelters"),
    product: t("Каталог", "Products"),
  }[kind];
}
function detailLabel(kind: Kind) {
  return {
    service: t("График и стоимость", "Hours and pricing"),
    shelter: t("Потребности и помощь", "Verified needs and help"),
    product: t("Происхождение и наличие", "Origin and availability"),
  }[kind];
}
function applyLabel(kind: Kind) {
  return {
    service: t("Предложить услугу", "Offer a service"),
    shelter: t("Добавить приют", "List a shelter"),
    product: t("Добавить товар", "List a product"),
  }[kind];
}
function Closed() {
  return (
    <>
      <Title back="/app/services">{section("product")}</Title>
      <Empty
        icon={Package}
        title={t("Каталог пока закрыт", "Catalogue closed")}
        text={t(
          "Сейчас доступны заявки на услуги и помощь приютам.",
          "You can request a service or help a shelter.",
        )}
      >
        <Link to="/app/shelters">{section("shelter")}</Link>
      </Empty>
    </>
  );
}
function Summary({ item: p, full = false }: { item: Listing; full?: boolean }) {
  const { refData } = useApp();
  const Icon = icons[p.kind];
  return (
    <article className="panel stack area-card">
      <div className="row">
        <span className="stamp">
          <Icon />
        </span>
        <div className="grow">
          <small>
            {categoryName(p.category)} · {label(refData.districts.find((d) => d.id === p.district))}
          </small>
          {full ? (
            <strong>{p.organization}</strong>
          ) : (
            <h2>
              <Link to={`${paths[p.kind]}/${p.id}`}>{p.title}</Link>
            </h2>
          )}
        </div>
        {p.mine && <Badge state={p.state} />}
      </div>
      {!full && <strong>{p.organization}</strong>}
      {p.verified && p.verified_until && (
        <div>
          <span className="badge good">
            <BadgeCheck />
            {t("Проверка до", "Verified until")} {formatDate(p.verified_until, false)}
          </span>
        </div>
      )}
      <p className="body-text">{p.body}</p>
      <div>
        <strong>{detailLabel(p.kind)}</strong>
        <p className="body-text">{p.details}</p>
      </div>
      {!p.available && <p className="notice">{t("Заявки временно закрыты", "Requests paused")}</p>}
      {full && !p.mine && (
        <SafetyTools
          submit={(body) => take(api.POST("/api/v1/directory/{item}/flag", { ...params(p.id), body }))}
        />
      )}
    </article>
  );
}
export function Directory({ kind }: { kind: Kind }) {
  const { refData } = useApp();
  const [query, set] = useSearchParams();
  const [cursor, page] = useState<string>();
  const district = query.get("district") ?? "";
  const category = categories[kind].find((v) => v === query.get("category"));
  const mine = query.get("mine") === "1";
  const search = query.get("search") ?? "";
  const map = query.get("map") === "1";
  const enabled = kind !== "product" || refData.catalog;
  const list = useQuery({
    queryKey: ["directory", kind, district, category, mine, search, cursor],
    queryFn: () =>
      take(
        api.GET("/api/v1/directory", {
          params: { query: { kind, district: district || undefined, category, mine, search, cursor } },
        }),
      ),
    enabled,
  });
  function change(key: string, value: string) {
    const next = new URLSearchParams(query);
    if (value) next.set(key, value);
    else next.delete(key);
    page(undefined);
    set(next, { replace: true });
  }
  if (!enabled) return <Closed />;
  return (
    <>
      <Title back={map ? "/app/map" : "/app/feed"}>{section(kind)}</Title>
      <div className="segment tabs">
        {(Object.keys(paths) as Kind[])
          .filter((k) => k !== "product" || refData.catalog)
          .map((k) => (
            <NavLink key={k} to={paths[k]}>
              {section(k)}
            </NavLink>
          ))}
      </div>
      <div className="row between">
        <Link to="/app/requests">
          <ClipboardList />
          {t("Заявки", "Requests")}
        </Link>
        <Link className="button" to={`${paths[kind]}/new`}>
          <Plus />
          {applyLabel(kind)}
        </Link>
      </div>
      <form
        className="panel stack tight"
        onSubmit={(e) => {
          e.preventDefault();
          change("search", String(new FormData(e.currentTarget).get("term")).trim());
        }}
      >
        <label>
          {t("Поиск", "Search")}
          <input name="term" type="search" defaultValue={search} maxLength={80} />
        </label>
        {kind !== "shelter" && (
          <label>
            {t("Категория", "Category")}
            <select value={category ?? ""} onChange={(e) => change("category", e.target.value)}>
              <option value="">{t("Все категории", "All categories")}</option>
              {categories[kind].map((c) => (
                <option key={c} value={c}>
                  {categoryName(c)}
                </option>
              ))}
            </select>
          </label>
        )}
        <AreaFilter value={district} change={(v) => change("district", v)} />
        <label className="tick">
          <input
            type="checkbox"
            checked={mine}
            onChange={(e) => change("mine", e.target.checked ? "1" : "")}
          />
          {t("Мои карточки, включая заявки на проверку", "My listings, including applications")}
        </label>
        <button className="primary" type="submit">
          <Search />
          {t("Найти", "Search")}
        </button>
      </form>
      <Remote query={list}>
        {(items) => (
          <>
            {map && <MapPanel items={items} select={(v) => change("district", v)} />}
            {cursor && (
              <button type="button" onClick={() => page(undefined)}>
                {t("К началу", "First page")}
              </button>
            )}
            {items.length ? (
              items.map((p) => <Summary item={p} key={p.id} />)
            ) : (
              <Empty
                icon={icons[kind]}
                title={t("Карточек пока нет", "No listings here")}
                text={t(
                  "Попробуйте другой район. Новые карточки появятся после проверки.",
                  "Try another district. Listings appear after review.",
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
      {kind === "service" && (
        <small>
          {t(
            "Сервис не оказывает экстренную ветеринарную помощь. В срочных случаях позвоните в клинику.",
            "This service cannot provide urgent care. In an emergency call a veterinary clinic.",
          )}
        </small>
      )}
    </>
  );
}
export function Application({ kind }: { kind: Kind }) {
  const { refData } = useApp();
  const action = useAction();
  const navigate = useNavigate();
  const [file, pick] = useState<File | null>(null);
  const [key] = useState(() => crypto.randomUUID());
  if (kind === "product" && !refData.catalog) return <Closed />;
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    void action.run(async () => {
      const result = await take(
        api.POST("/api/v1/directory", {
          body: {
            kind,
            key,
            district: String(data.get("district")),
            title: String(data.get("title")),
            organization: String(data.get("organization")),
            category: data.get("category") as Category,
            body: String(data.get("body")),
            details: String(data.get("details")),
            media_id: file ? await upload(file, "photo") : null,
            representative: data.has("representative"),
          },
        }),
      );
      refresh("directory");
      navigate(`${paths[kind]}/${result.id}`, { replace: true });
    });
  }
  return (
    <>
      <Title back={paths[kind]}>{applyLabel(kind)}</Title>
      <form className="panel stack" onSubmit={submit}>
        <p>
          {t(
            "Оператор проверит полномочия представителя и основания работы. Затем модератор рассмотрит текст и фото.",
            "An operator checks representation and credentials before a moderator reviews the text and image.",
          )}
        </p>
        <label>
          {t("Название карточки", "Listing title")}
          <input name="title" minLength={2} maxLength={90} required />
        </label>
        <label>
          {t("Организация или специалист", "Organization or provider")}
          <input name="organization" minLength={2} maxLength={100} required />
        </label>
        <DistrictField />
        <label>
          {t("Категория", "Category")}
          <select name="category">
            {categories[kind].map((c) => (
              <option key={c} value={c}>
                {categoryName(c)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {kind === "shelter"
            ? t("О приюте и питомцах, которые ищут дом", "Shelter and pets awaiting adoption")
            : t("Описание", "Description")}
          <textarea name="body" rows={4} minLength={10} maxLength={1000} required />
        </label>
        <label>
          {detailLabel(kind)}
          <textarea name="details" rows={3} minLength={3} maxLength={500} required />
        </label>
        <small>
          {t(
            "Без адресов, ссылок, реквизитов и личных данных. Не прикрепляйте документы к карточке.",
            "Leave out addresses, links, payment and personal details. Do not attach documents to listings.",
          )}
        </small>
        <Picture onPick={pick} />
        <label className="tick">
          <input type="checkbox" name="representative" required />
          {t(
            "Я вправе представлять организацию и публиковать эти сведения",
            "I am authorized to represent the organization and publish this information",
          )}
        </label>
        {action.feedback}
        <Busy busy={action.busy}>{t("Отправить на проверку", "Send for review")}</Busy>
      </form>
    </>
  );
}
function Manage({ item: p }: { item: Listing }) {
  const action = useAction();
  const navigate = useNavigate();
  return (
    <section className="panel stack">
      <h2>{t("Управление карточкой", "Manage listing")}</h2>
      {p.state === "pending" && (
        <p>
          {p.verified
            ? t(
                "Полномочия подтверждены. Карточка на модерации.",
                "Credentials checked. Publication review pending.",
              )
            : t(
                "Ожидает проверки полномочий. Номер обращения",
                "Awaiting credential check. Application reference",
              )}{" "}
          {!p.verified && <code>{p.id}</code>}
        </p>
      )}
      {p.reason && p.state !== "published" && p.reason !== "withdrawn" && <p>{p.reason}</p>}
      {p.state === "published" &&
        (!p.verified ? (
          <p>{t("Проверка истекла. Карточка скрыта.", "Verification expired. Listing hidden.")}</p>
        ) : (
          <button
            type="button"
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => {
                await take(
                  api.PUT("/api/v1/directory/{item}/availability", {
                    ...params(p.id),
                    body: { enabled: !p.available },
                  }),
                );
                refresh("directory");
              })
            }
          >
            {p.available
              ? t("Приостановить приём заявок", "Pause requests")
              : t("Возобновить приём заявок", "Resume requests")}
          </button>
        ))}
      <Link to="/app/requests">{t("Посмотреть заявки", "View requests")}</Link>
      {p.state !== "closed" && (
        <Confirm
          busy={action.busy}
          title={t("Закрыть карточку", "Close listing")}
          body={t(
            "Все текущие заявки будут отменены. Вернуть карточку в каталог можно через новую проверку.",
            "Open requests will be cancelled. Submit a new application to list again.",
          )}
          action={() =>
            void action.run(async () => {
              await take(api.POST("/api/v1/directory/{item}/close", params(p.id)));
              refresh("directory", "requests");
              navigate(paths[p.kind], { replace: true });
            })
          }
        />
      )}
      {action.feedback}
    </section>
  );
}
function RequestForm({ item: p }: { item: Listing }) {
  const [key] = useState(() => crypto.randomUUID());
  const action = useAction();
  const navigate = useNavigate();
  if (!p.available) return null;
  const service = p.kind === "service";
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void action.run(async () => {
      const result = await take(
        api.POST("/api/v1/directory/{item}/requests", {
          ...params(p.id),
          body: {
            key,
            channel: data.get("channel") === "onsite" ? "onsite" : "app",
            body: String(data.get("body")),
            slot: service ? isoTime(data, "slot") : null,
          },
        }),
      );
      refresh("requests");
      navigate(`/app/requests/${result.id}`);
    });
  }
  return (
    <form className="panel stack" onSubmit={submit}>
      <h2>
        {service
          ? t("Запросить время", "Request appointment")
          : p.kind === "shelter"
            ? t("Предложить помощь", "Offer help")
            : t("Уточнить наличие", "Ask about availability")}
      </h2>
      {service && (
        <>
          <label>
            {t("Желаемое время", "Preferred time")}
            <input type="datetime-local" name="slot" step={1800} required />
            <small>
              {t(
                "Выберите начало или середину часа в ближайшие 90 дней. Часовой пояс",
                "Choose the hour or half-hour within 90 days. Time zone",
              )}{" "}
              · {Intl.DateTimeFormat().resolvedOptions().timeZone}
            </small>
          </label>
          <label>
            {t("Формат услуги", "Format")}
            <select name="channel">
              <option value="onsite">{t("Лично", "In person")}</option>
              <option value="app">{t("В приложении", "In app")}</option>
            </select>
          </label>
        </>
      )}
      <label>
        {t("Текст заявки", "Request details")}
        <textarea name="body" rows={4} minLength={3} maxLength={600} required />
        <small>
          {t(
            "Оставьте контакты и адрес при себе. После принятия доступна личная переписка.",
            "Leave out contact details and your address. You can exchange private notes after acceptance.",
          )}
        </small>
      </label>
      <p>
        {service
          ? t(
              "Время нужно подтвердить. Цена по согласованию. Проверка специалиста не гарантирует качество услуги.",
              "The provider must confirm the time and price. Credential review does not guarantee quality.",
            )
          : t(
              "Это запрос для связи. Оплата, оформление заказа и сбор пожертвований недоступны.",
              "This is a contact request. Checkout, payments and donations are unavailable.",
            )}
      </p>
      {action.feedback}
      <Busy busy={action.busy}>{t("Отправить заявку", "Send request")}</Busy>
      <Link to="/app/requests">{t("Мои заявки", "My requests")}</Link>
    </form>
  );
}
function Reviews({ item }: { item: string }) {
  const [cursor, page] = useState<string>();
  const query = useQuery({
    queryKey: ["reviews", item, cursor],
    queryFn: () =>
      take(
        api.GET("/api/v1/directory/{item}/reviews", { params: { path: { item }, query: { cursor } } }),
      ),
  });
  return (
    <section className="panel stack">
      <h2>{t("Отзывы", "Reviews")}</h2>
      <Remote query={query}>
        {(list) => (
          <>
            {cursor && (
              <button type="button" onClick={() => page(undefined)}>
                {t("К началу", "First page")}
              </button>
            )}
            {list.length ? (
              list.map((r) => (
                <div className="comment" key={r.id}>
                  <small>
                    {formatDate(r.created_at, false)} ·{" "}
                    {t("Взаимодействие подтверждено", "Confirmed visit")}
                  </small>
                  <p className="body-text">{r.body}</p>
                  {!r.mine && (
                    <SafetyTools
                      submit={(body) =>
                        take(
                          api.POST("/api/v1/directory/{item}/reviews/{entry}/flag", {
                            params: { path: { item, entry: r.id } },
                            body,
                          }),
                        )
                      }
                    />
                  )}
                </div>
              ))
            ) : (
              <p>
                {t(
                  "Отзывов пока нет. Оставить отзыв можно после подтверждения услуги обеими сторонами.",
                  "No reviews yet. Both parties must confirm the service before a review can be submitted.",
                )}
              </p>
            )}
            {list.length === 50 && (
              <button type="button" onClick={() => page(list.at(-1)?.id)}>
                {t("Ещё", "More")}
              </button>
            )}
          </>
        )}
      </Remote>
    </section>
  );
}
export function ListingDetail() {
  const item = useParams().id ?? "";
  const query = useQuery({
    queryKey: ["directory", "item", item],
    queryFn: () => take(api.GET("/api/v1/directory/{item}", params(item))),
    staleTime: 0,
  });
  return (
    <Remote query={query}>
      {(p) => (
        <>
          <Title back={paths[p.kind]}>{p.title}</Title>
          {p.photo && (
            <img src={`/api/v1/directory/${p.id}/image`} className="post-photo" alt={p.title} />
          )}
          <Summary item={p} full />
          {p.mine ? <Manage item={p} /> : <RequestForm key={p.id} item={p} />}
          {p.kind === "service" && p.state === "published" && <Reviews item={p.id} />}
        </>
      )}
    </Remote>
  );
}
function VerifyListing({ item: p, active }: { item: Model<"ApplicationCard">; active: boolean }) {
  const [verify, set] = useState(false);
  const action = useAction();
  const { refData } = useApp();
  return (
    <form
      className="panel stack"
      onSubmit={(e) => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        void action.run(async () => {
          await take(
            api.POST("/api/v1/staff/directory/{item}/check", {
              ...params(p.id),
              body: {
                revision: p.revision,
                action: active ? "revoke" : verify ? "verify" : "reject",
                reason: String(data.get("reason")),
                check_ref: verify ? String(data.get("reference")) : null,
                until: verify ? isoTime(data, "until") : null,
              },
            }),
          );
          refresh("staff", "directory");
        });
      }}
    >
      <small>
        {categoryName(p.category)} · {label(refData.districts.find((d) => d.id === p.district))}
      </small>
      <h3>{p.title}</h3>
      <strong>{p.organization}</strong>
      <code>{p.id}</code>
      <p>{p.body}</p>
      <p>{p.details}</p>
      {active ? (
        <p>
          {t(
            "При отзыве карточка закроется и текущие заявки отменятся.",
            "Revoking verification closes the listing and cancels open requests.",
          )}
        </p>
      ) : (
        <>
          <label>
            {t("Решение о полномочиях", "Credential decision")}
            <select defaultValue="" required onChange={(e) => set(e.target.value === "yes")}>
              <option value="">{t("Выберите", "Choose")}</option>
              <option value="yes">{t("Проверено по документам", "Credentials verified")}</option>
              <option value="no">{t("Отклонить", "Reject")}</option>
            </select>
          </label>
          {verify && (
            <>
              <label>
                {t("Код проверки в реестре оператора", "Operator check reference")}
                <input
                  name="reference"
                  pattern="(?:[a-zA-Z0-9_]|-){4,48}"
                  minLength={4}
                  maxLength={48}
                  required
                />
                <small>
                  {t(
                    "Код без личной информации. Для регулируемой услуги проверьте разрешения и срок.",
                    "No personal information. Check permits and expiry for regulated work.",
                  )}
                </small>
              </label>
              <label>
                {t("Проверка действует до", "Valid until")}
                <input type="datetime-local" min={localTime(new Date())} name="until" required />
              </label>
            </>
          )}
        </>
      )}
      <label>
        {t("Основание проверки", "Reason for decision")}
        <input name="reason" minLength={3} maxLength={240} required />
      </label>
      {action.feedback}
      <Busy className={active ? "danger" : "primary"} busy={action.busy}>
        {active
          ? t("Отозвать проверку", "Revoke verification")
          : t("Сохранить решение", "Save decision")}
      </Busy>
    </form>
  );
}
export function CredentialChecks() {
  const [active, set] = useState(false);
  const [cursor, page] = useState<string>();
  const query = useQuery({
    queryKey: ["staff", "credentials", active, cursor],
    queryFn: () => take(api.GET("/api/v1/staff/directory", { params: { query: { active, cursor } } })),
  });
  return (
    <>
      <h2>{t("Проверка организаций", "Organization checks")}</h2>
      <div className="segment tabs">
        {[false, true].map((v) => (
          <button
            type="button"
            key={String(v)}
            aria-pressed={active === v}
            onClick={() => {
              set(v);
              page(undefined);
            }}
          >
            {v ? t("Действующие", "Current") : t("На проверке", "Pending")}
          </button>
        ))}
      </div>
      <Remote query={query}>
        {(items) => (
          <>
            {cursor && (
              <button type="button" onClick={() => page(undefined)}>
                {t("К началу", "First page")}
              </button>
            )}
            {items.length ? (
              items.map((p) => <VerifyListing key={p.id} active={active} item={p} />)
            ) : (
              <p>{t("Заявок нет.", "No applications.")}</p>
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
