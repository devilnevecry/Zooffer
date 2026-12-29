import { useState } from "react";
import {
  Plus,
  ShieldCheck,
  ChevronRight,
  UserRound,
  FileLock2,
} from "lucide-react";
import {
  Area,
  Art,
  Form,
  Options,
  Empty,
  Safety,
  action,
  api,
  breeds,
  date,
  id,
  labels,
  local,
  path,
  remove,
  t,
  url,
  useData,
  type User,
  type Pet,
} from "./shared";
const add = t("Добавить питомца", "Add a pet");
const telegram = new URLSearchParams(location.hash.slice(1)).get(
  "tgWebAppData",
);
export function Login() {
  const [signup, set] = useState(
    !new URLSearchParams(location.search).has("login"),
  );
  return (
    <main id="main" className="login panel stack">
      <Art />
      <h1>
        {telegram
          ? "Telegram"
          : signup
            ? t("Создать профиль", "Create account")
            : t("Вход", "Sign in")}
      </h1>
      {local && (
        <p>
          {t(
            "Локальная среда. Используйте только тестовые данные.",
            "Local environment. Use synthetic data only.",
          )}
        </p>
      )}
      {!local && !telegram ? (
        <p>
          {t(
            "Откройте приложение в Telegram. Регистрация ограничена.",
            "Open inside Telegram. Registration is restricted.",
          )}
        </p>
      ) : (
        <>
          {local && !telegram && (
            <div className="tabs">
              <button aria-pressed={signup} onClick={() => set(true)}>
                {t("Регистрация", "Register")}
              </button>
              <button aria-pressed={!signup} onClick={() => set(false)}>
                {t("Вход", "Sign in")}
              </button>
            </div>
          )}
          <Form
            next={signup ? "/app/pets" : "/app/feed"}
            label={t("Продолжить", "Continue")}
            submit={(f) =>
              api(telegram ? "auth/telegram" : "auth/web", "POST", {
                area: f.get("area") || "center",
                agree: true,
                adult: true,
                ...(telegram
                  ? { raw: telegram }
                  : {
                      login: f.get("login"),
                      password: f.get("password"),
                      signup,
                    }),
              })
            }
          >
            {!telegram && (
              <>
                <label>
                  {t("Логин", "Username")}
                  <input
                    name="login"
                    required
                    pattern="[a-z0-9_\-]{4,40}"
                    autoComplete="username"
                    placeholder="zooffer_01"
                  />
                  <small>
                    {t(
                      "4–40 символов, a–z, 0–9, _ или -",
                      "4–40 characters, a–z, 0–9, _ or -",
                    )}
                  </small>
                </label>
                <label>
                  {t("Пароль", "Password")}
                  <input
                    name="password"
                    autoComplete={signup ? "new-password" : "current-password"}
                    type="password"
                    required
                    minLength={12}
                    maxLength={128}
                  />
                  <small>
                    {t("Минимум 12 символов", "12 characters minimum")}
                  </small>
                </label>
              </>
            )}
            {signup && (
              <>
                <Area />
                <label>
                  <input type="checkbox" required />
                  {t("Мне есть 18 лет", "I am 18 or older")}
                </label>
                <label>
                  <input type="checkbox" required />
                  <span>
                    {t(
                      "Принимаю условия обработки данных",
                      "I agree to data processing",
                    )}{" "}
                    ·{" "}
                    <a href="/privacy" target="_blank">
                      {t("Условия", "Privacy")} v1
                    </a>
                  </span>
                </label>
              </>
            )}
          </Form>
        </>
      )}
    </main>
  );
}
const files: Record<string, string> = {
  photo: t("Фото для анкеты", "Profile photo"),
  proof: t("Подтверждение для проверки", "Evidence for review"),
  vault: t("Личный документ", "Private document"),
};
function PetForm({ pet }: { pet?: Pet }) {
  const route = pet ? "pets/" + pet.id : "pets";
  return (
    <>
      <section className="panel stack">
        <h2>{pet?.name || add}</h2>
        <Form
          next={() => location.assign("/app/pets")}
          submit={async (f) => {
            const saved = await api<Pet>(route, pet ? "PUT" : "POST", {
              name: f.get("name"),
              breed: f.get("breed"),
              sex: f.get("sex"),
              born: f.get("born"),
              intact: f.has("intact"),
              friendship: f.has("friendship"),
              breeding: f.has("breeding"),
            });
            const file = f.get("photo");
            if (file instanceof File && file.size > 0) {
              try {
                await api(
                  "pets/" + saved.id + "/media?kind=photo",
                  "POST",
                  file,
                );
              } catch {
                alert(
                  t(
                    "Анкета сохранена без фото. Проверьте размер и формат.",
                    "Profile saved without photo. Check size and format.",
                  ),
                );
              }
            }
          }}
        >
          <label>
            {t("Кличка", "Pet name")}
            <input
              name="name"
              maxLength={32}
              required
              defaultValue={pet?.name}
            />
          </label>
          <label>
            {t("Вид и порода", "Species and breed")}
            <select name="breed" defaultValue={pet?.breed}>
              <Options items={breeds} />
            </select>
          </label>
          <label>
            {t("Дата рождения", "Date of birth")}
            <input
              type="date"
              name="born"
              required
              defaultValue={pet?.born}
              max={new Date().toISOString().slice(0, 10)}
            />
          </label>
          <label>
            {t("Пол", "Sex")}
            <select name="sex" defaultValue={pet?.sex}>
              <option value="f">{t("Самка", "Female")}</option>
              <option value="m">{t("Самец", "Male")}</option>
            </select>
          </label>
          {!pet && (
            <label>
              {files.photo}
              <input
                name="photo"
                type="file"
                accept="image/jpeg,image/png,image/webp"
              />
            </label>
          )}
          <label>
            <input type="checkbox" name="intact" defaultChecked={pet?.intact} />
            {t("Не стерилизован", "Not spayed or neutered")}
          </label>
          <p>
            {t(
              "Разрешаю показывать кличку, возраст, пол, породу и одобренное фото участникам подбора",
              "Show name, age, sex, breed and approved photo to matching participants",
            )}
          </p>
          <label>
            <input
              type="checkbox"
              name="friendship"
              defaultChecked={pet?.friendship}
            />
            {t("Для дружбы", "For friendship")}
          </label>
          <label>
            <input
              type="checkbox"
              name="breeding"
              defaultChecked={pet?.breeding}
            />
            {t(
              "Для вязки, только при допуске",
              "For breeding, only when eligible",
            )}
          </label>
          {pet && (
            <p>
              {t(
                "Изменения закроют чаты и отправят анкету на повторную проверку.",
                "Changes close chats and restart review.",
              )}
            </p>
          )}
        </Form>
      </section>
      {pet && (
        <>
          <section className="panel stack">
            <h2>{t("Фото и документы", "Photos and files")}</h2>
            <small>JPEG, PNG, WebP · 4 MB · 8 MP</small>
            {Object.entries(files).map(([k, v]) => {
              const f = pet.files?.[k];
              return (
                <div key={k} className="stack">
                  <label>
                    {v}
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file)
                          action(() =>
                            api(route + "/media?kind=" + k, "POST", file),
                          );
                      }}
                    />
                  </label>
                  {f && (
                    <div className="row">
                      <a target="_blank" href={url + "media/" + f.id}>
                        {k === "vault" ? t("Открыть", "Open") : labels[f.state]}
                      </a>
                      <button
                        className="danger"
                        onClick={() =>
                          confirm(remove + "?") &&
                          action(() => api("media/" + f.id, "DELETE"))
                        }
                      >
                        {remove}
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </section>
          <button
            className="danger"
            onClick={() =>
              confirm(remove + "?") &&
              action(() => api(route, "DELETE"), "/app/pets")
            }
          >
            {remove} · {pet.name}
          </button>
        </>
      )}
    </>
  );
}
export function Pets() {
  const { data, waiting } = useData<Pet[]>("pets");
  if (!data) return waiting;
  const pet = data.find((x) => x.id === id);
  if (id && id !== "new" && !pet)
    return <p>{t("Анкета не найдена", "Profile not found")}</p>;
  if (id) return <PetForm pet={pet} />;
  return (
    <>
      {data.length ? (
        data.map((p) => (
          <a className="row panel link" href={"/app/pets/" + p.id} key={p.id}>
            {p.files?.photo ? (
              <img
                className="avatar"
                alt=""
                src={url + "media/" + p.files.photo.id}
              />
            ) : (
              <UserRound />
            )}
            <span>
              <strong>{p.name}</strong>
              <br />
              <small>
                {breeds[p.breed]} ·{" "}
                {p.reviewed
                  ? t("Проверено", "Reviewed")
                  : p.rejected
                    ? labels.rejected
                    : labels.pending}
              </small>
            </span>
            <ChevronRight />
          </a>
        ))
      ) : (
        <Empty
          title={t("Познакомимся?", "Meet your pet")}
          text={t(
            "Создайте первую анкету. Показывать её другим можно только с вашего согласия.",
            "Add a profile. Sharing with others needs your consent.",
          )}
        />
      )}
      <a className="btn" href="/app/pets/new">
        <Plus />
        {add}
      </a>
      <a className="panel row link" href="/app/settings">
        <FileLock2 />
        {t("Настройки и данные", "Settings and privacy")}
        <ChevronRight />
      </a>
      <a className="panel row link" href="/app/plus">
        Zooffer Plus
        <ChevronRight />
      </a>
    </>
  );
}
export function Discover() {
  const params = new URLSearchParams(location.search);
  const [goal, set] = useState(
      params.get("goal") === "friend" ? "friend" : "breed",
    ),
    [pet, choose] = useState(params.get("pet") || "");
  const { data: pets, waiting } = useData<Pet[]>("pets");
  const mine = pet || pets?.[0]?.id;
  const query = "?pet=" + mine + "&goal=" + goal;
  const result = useData<{
    items: (Pet & { months: number; photo: string | null })[];
    reason?: string;
  }>(mine ? "discovery" + query : "");
  const other = result.data?.items[0];
  const reasons: Record<string, string> = {
    rejected: t(
      "Анкета отклонена. Проверьте данные.",
      "Profile declined. Check your details.",
    ),
    consent: t(
      "В анкете нет согласия на эту цель.",
      "Enable this goal in the profile.",
    ),
    review: t("Анкета ожидает проверки.", "Profile pending review."),
    closed: t(
      "Для этой породы пока нет утверждённых правил. Подбор для вязки закрыт.",
      "Breeding is unavailable until rules are approved.",
    ),
    age: t("Возраст вне разрешённых границ.", "Age outside approved limits."),
    intact: t(
      "Не подтверждён репродуктивный статус.",
      "Reproductive status unconfirmed.",
    ),
    proof: t(
      "Нужны актуальные документы и правила.",
      "Current proof and rules required.",
    ),
  };
  function vote(like: boolean) {
    action(
      () =>
        api<{ match: string | null }>(
          "votes" + query + "&target=" + other?.id + "&like=" + like,
          "POST",
        ).then((r) => {
          location.assign(
            r.match
              ? "/app/matches/" + r.match
              : "/app/discover?goal=" + goal + "&pet=" + mine,
          );
        }),
      () => {},
    );
  }
  if (!pets) return waiting;
  return (
    <>
      <div className="tabs">
        {["breed", "friend"].map((g, i) => (
          <button key={g} aria-pressed={goal === g} onClick={() => set(g)}>
            {i ? t("Для дружбы", "Friendship") : t("Для вязки", "Breeding")}
          </button>
        ))}
      </div>
      {!mine ? (
        <Empty
          title={t("Сначала — о питомце", "Start with your pet")}
          text={t(
            "Укажите породу, пол и возраст. Вы сами выбираете, кому показывать анкету.",
            "Add breed, sex and age. You decide when to share your profile.",
          )}
          href="/app/pets/new"
          label={add}
        />
      ) : (
        <>
          <label>
            {t("Мой питомец", "My pet")}
            <select value={mine} onChange={(e) => choose(e.target.value)}>
              {pets.map((p) => (
                <option value={p.id} key={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          {!result.data ? (
            result.waiting
          ) : other ? (
            <article className="panel stack">
              {other.photo ? (
                <img
                  className="portrait"
                  alt={other.name}
                  src={url + "discovery/photo/" + other.id + query}
                />
              ) : (
                <Art />
              )}
              <h2>{other.name}</h2>
              <p>
                {breeds[other.breed]} · {other.months} {t("мес.", "months")} ·{" "}
                {other.sex === "f" ? t("Самка", "Female") : t("Самец", "Male")}
              </p>
              <div className="row">
                <button className="soft" onClick={() => vote(false)}>
                  {t("Пропустить", "Pass")}
                </button>
                <button onClick={() => vote(true)}>
                  {t("Нравится", "Like")}
                </button>
              </div>
              <Safety subject={other.id} />
            </article>
          ) : (
            <Empty
              title={t("Пока нет подходящих анкет", "No profiles yet")}
              text={
                reasons[result.data.reason || ""] ||
                t(
                  "Попробуйте позже. Критерии безопасности остаются прежними.",
                  "Check back later. Safety rules still apply.",
                )
              }
              href={"/app/pets/" + mine}
              label={t("Открыть анкету", "View profile")}
            />
          )}
        </>
      )}
      <p className="status">
        <ShieldCheck size={18} />{" "}
        {t(
          "Чат откроется по взаимному согласию. Знакомство не заменяет консультацию ветеринара.",
          "Both owners must agree to chat. A match does not replace a vet consultation.",
        )}
      </p>
    </>
  );
}
function Blocks() {
  const { data, waiting } =
    useData<{ id: string; created: string }[]>("blocks");
  return (
    <details>
      <summary>{t("Заблокированные", "Blocked owners")}</summary>
      {!data ? (
        waiting
      ) : data.length === 0 ? (
        <p>{t("Блокировок нет", "No blocked owners")}</p>
      ) : (
        data.map((b) => (
          <div className="row" key={b.id}>
            <small>
              {date(b.created)} · {b.id.slice(0, 6)}
            </small>
            <button
              className="soft"
              onClick={() => action(() => api("blocks/" + b.id, "DELETE"))}
            >
              {t("Снять блокировку", "Unblock")}
            </button>
          </div>
        ))
      )}
    </details>
  );
}
function Billing() {
  const { data, waiting } = useData<
    {
      id: string;
      amount: number;
      currency: string;
      created: string;
      cancelled: string | null;
      checked: string | null;
      paid: boolean;
      refunded: boolean;
    }[]
  >("billing");
  if (!data) return waiting;
  return (
    <>
      {data.map((i) => (
        <div className="stack" key={i.id}>
          <strong>
            {i.amount} {i.currency} · {date(i.created)}
          </strong>
          <span>
            {i.refunded
              ? t("Возврат", "Refunded")
              : i.paid
                ? t("Оплачено", "Paid")
                : i.cancelled
                  ? labels.cancelled
                  : labels.open}
          </span>
          {!i.cancelled && !i.checked && !i.paid && !i.refunded && (
            <button
              className="soft"
              onClick={() =>
                action(() => api("billing/invoice/" + i.id, "DELETE"))
              }
            >
              {t("Отменить счёт", "Cancel invoice")}
            </button>
          )}
        </div>
      ))}
    </>
  );
}
export function Settings({ user }: { user: User }) {
  if (path === "plus")
    return (
      <section className="panel stack">
        <h2>Zooffer Plus</h2>
        <Billing />
        <p>
          {t(
            "Продажи закрыты. Автопродления и списаний нет. Для вопросов об отмене или возврате оставьте обращение.",
            "Sales are closed. No automatic renewals or charges. Submit a cancellation or refund enquiry below.",
          )}
        </p>
        <Form
          label={t("Сохранить обращение", "Save request")}
          submit={(f) => api("support", "POST", { body: f.get("body") })}
          next={() => alert(t("Обращение сохранено", "Request recorded"))}
        >
          <label>
            {t("Помощь с оплатой", "Payment support")}
            <textarea name="body" required minLength={2} />
          </label>
        </Form>
      </section>
    );
  return (
    <section className="panel stack">
      <Form
        submit={(f) =>
          api("me", "PUT", { area: f.get("area"), alerts: f.has("alerts") })
        }
      >
        <Area value={user.area} />
        <label>
          <input type="checkbox" name="alerts" defaultChecked={user.alerts} />
          {t(
            "Уведомлять в приложении о потеряшках района, ответах и парах",
            "In-app alerts for lost pets nearby, replies and matches",
          )}
        </label>
      </Form>
      <Blocks />
      {telegram && !user.linked && (
        <button
          onClick={() =>
            confirm(t("Привязать Telegram?", "Link Telegram?")) &&
            action(() =>
              api("auth/link", "POST", { raw: telegram, confirm: true }),
            )
          }
        >
          {t("Привязать Telegram", "Link Telegram")}
        </button>
      )}
      <a className="btn soft" href={url + "me/export"} download="zooffer.json">
        {t("Скачать мои данные", "Export my data")}
      </a>
      {user.staff && <a href="/staff">{t("Модерация", "Staff")}</a>}
      <button
        className="soft"
        onClick={() => action(() => api("logout", "POST"), "/")}
      >
        {t("Выйти на всех устройствах", "Sign out everywhere")}
      </button>
      <button
        className="danger"
        onClick={() => {
          if (
            prompt(
              t(
                "Введите DELETE для удаления аккаунта и всех анкет",
                "Type DELETE to erase your account and pets",
              ),
            ) === "DELETE"
          )
            action(() => api("me?confirm=DELETE", "DELETE"), "/");
        }}
      >
        {t("Удалить аккаунт", "Delete account")}
      </button>
    </section>
  );
}
