import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Cat,
  CheckCircle2,
  ChevronRight,
  Dog,
  FileLock2,
  Flag,
  Heart,
  MessagesSquare,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { type FormEvent, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, formatDate, label, type Model, petsQuery, refresh, t, take } from "./client";
import { SavedFilters } from "./plus";
import { age, gateName } from "./profiles";
import { Busy, Confirm, Empty, Remote, Title, useAction, useApp } from "./ui";

export function Report({ submit }: { submit: (reason: string) => Promise<unknown> }) {
  const action = useAction();
  const [open, setOpen] = useState(false);
  return (
    <div>
      {open ? (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            const data = new FormData(e.currentTarget);
            void action.run(
              async () => {
                await submit(String(data.get("reason")));
                setOpen(false);
              },
              t("Жалоба передана модератору", "Report sent to a moderator"),
            );
          }}
        >
          <label>
            {t("Что случилось?", "What happened?")}
            <textarea name="reason" required minLength={3} maxLength={300} />
          </label>
          <small>
            {t(
              "Модератор увидит причину и текст, на который вы жалуетесь.",
              "A moderator can see this reason and the reported content.",
            )}
          </small>
          <div className="row">
            <Busy busy={action.busy}>{t("Отправить жалобу", "Submit report")}</Busy>
            <button type="button" onClick={() => setOpen(false)}>
              {t("Отмена", "Cancel")}
            </button>
          </div>
        </form>
      ) : (
        <button
          className="link"
          type="button"
          onClick={() => {
            setOpen(true);
            action.clear();
          }}
        >
          <Flag />
          {t("Пожаловаться", "Report")}
        </button>
      )}
      {action.feedback}
    </div>
  );
}

export const goalName = (goal: Model<"Goal">) =>
  goal === "friendship" ? t("Дружба", "Friendship") : t("Вязка", "Breeding");

function Before({ goal }: { goal: Model<"Goal"> }) {
  return (
    <section className="panel stack">
      <h2 className="row">
        <ShieldCheck />
        {t("До знакомства", "Before meeting")}
      </h2>
      <p>
        {goal === "friendship"
          ? t(
              "Сначала добавьте питомца и выберите дружбу в анкете.",
              "Add your first pet and select friendship.",
            )
          : t(
              "Оба владельца должны выбрать подбор пары. Документы и правила для породы проверяются до знакомства.",
              "Both owners must opt in. Breed rules and evidence are checked before introductions.",
            )}
      </p>
      <div className="row">
        <Dog />
        {t("Анкета питомца", "Pet profile")}
      </div>
      {goal === "breeding" && (
        <div className="row">
          <FileLock2 />
          {t("Частная проверка документов", "Private evidence review")}
        </div>
      )}
      <div className="row">
        <MessagesSquare />
        {t("Чат по взаимному выбору", "Chat by mutual choice")}
      </div>
      <Link className="primary" to="/app/pets/new">
        {t("Добавить питомца", "Add a pet")}
        <ArrowRight />
      </Link>
    </section>
  );
}
export function Discovery() {
  const pets = useQuery(petsQuery);
  const [params, set] = useSearchParams();
  const goal: Model<"Goal"> = params.get("goal") === "breeding" ? "breeding" : "friendship";
  return (
    <>
      <Title>{t("Подбор", "Discover")}</Title>
      <div className="segment">
        {(["friendship", "breeding"] as const).map((g) => (
          <button
            type="button"
            key={g}
            aria-pressed={g === goal}
            onClick={() => {
              params.set("goal", g);
              set(params);
            }}
          >
            {goalName(g)}
          </button>
        ))}
      </div>
      <Remote query={pets}>
        {(list) => {
          const pet = list.find((p) => p.id === params.get("pet")) ?? list[0];
          if (!pet) return <Before goal={goal} />;
          return (
            <>
              <label>
                {t("Мой питомец", "My pet")}
                <select
                  value={pet.id}
                  onChange={(e) => {
                    params.set("pet", e.target.value);
                    set(params);
                  }}
                >
                  {list.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
              <Deck key={pet.id + goal} pet={pet} goal={goal} />
            </>
          );
        }}
      </Remote>
    </>
  );
}

function Deck({ pet, goal }: { pet: Model<"MyPet">; goal: Model<"Goal"> }) {
  const { refData } = useApp();
  const [local, near] = useState(false);
  const [breed, filter] = useState("");
  const [size, pick] = useState<Model<"Size"> | "">("");
  const [cursor, page] = useState<string>();
  const [match, matched] = useState("");
  const action = useAction();
  const query = useQuery({
    queryKey: ["discovery", pet.id, goal, breed, local, size, cursor],
    queryFn: () =>
      take(
        api.GET("/api/v1/discovery", {
          params: {
            query: {
              goal,
              pet: pet.id,
              breed: breed || undefined,
              size: size || undefined,
              local,
              cursor,
            },
          },
        }),
      ),
    staleTime: 0,
  });
  const drag = useRef<{ x: number; y: number } | null>(null);
  function choose(target: string, liked: boolean) {
    void action.run(
      async () => {
        const result = await take(
          api.POST("/api/v1/votes", { body: { source: pet.id, target, goal, liked } }),
        );
        if (result.match_id) {
          matched(result.match_id);
          refresh("matches");
        }
        await query.refetch();
      },
      liked ? t("Выбор сохранён", "Choice saved") : t("Анкета пропущена", "Profile passed"),
    );
  }
  function filters(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    filter(String(data.get("breed") ?? ""));
    pick(data.get("size") as Model<"Size"> | "");
    near(data.has("local"));
    page(undefined);
  }
  return (
    <>
      <details className="panel">
        <summary>
          <SlidersHorizontal />
          {t("Фильтры", "Filters")} ·{" "}
          {local ? t("Мой район", "My district") : t("Весь город", "Whole city")}
        </summary>
        <form key={JSON.stringify([breed, size, local])} className="stack" onSubmit={filters}>
          <div className="fields">
            {goal === "friendship" && (
              <label>
                {t("Порода", "Breed")}
                <select name="breed" defaultValue={breed}>
                  <option value="">{t("Любая", "All")}</option>
                  {refData.breeds
                    .filter((b) => b.species === pet.species)
                    .map((b) => (
                      <option key={b.id} value={b.id}>
                        {label(b)}
                      </option>
                    ))}
                </select>
              </label>
            )}
            <label>
              {t("Размер", "Size")}
              <select name="size" defaultValue={size}>
                <option value="">{t("Любой", "Any")}</option>
                <option value="small">{t("Маленький", "Small")}</option>
                <option value="medium">{t("Средний", "Medium")}</option>
                <option value="large">{t("Крупный", "Large")}</option>
              </select>
            </label>
          </div>
          <label className="tick">
            <input type="checkbox" name="local" defaultChecked={local} />
            {t("Только мой район", "Only my district")}
          </label>
          <button type="submit">{t("Применить", "Apply")}</button>
        </form>
        <SavedFilters
          pet={pet.id}
          goal={goal}
          size={size}
          breed={breed}
          local={local}
          apply={(v) => {
            filter(v.breed ?? "");
            pick(v.size ?? "");
            near(v.local);
            page(undefined);
          }}
        />
      </details>
      {goal === "breeding" && (
        <p className="notice">
          {t(
            "Проверка документов не гарантирует здоровье. Обсудите происхождение, риски и разрешения с врачом и клубом.",
            "Document review cannot guarantee health. Check lineage, risks and permissions with a vet and breed club.",
          )}
        </p>
      )}
      {match && (
        <section className="panel stack" role="status">
          <h2>{t("Взаимный выбор", "Mutual choice")}</h2>
          <Link className="primary" to={`/app/matches/${match}`}>
            {t("Начать разговор", "Start chatting")}
          </Link>
          <button type="button" onClick={() => matched("")}>
            {t("Продолжить подбор", "Continue browsing")}
          </button>
        </section>
      )}
      {action.feedback}
      {!match && (
        <Remote query={query}>
          {(data) => {
            const candidate = data.cards[0];
            if (data.exclusions.length)
              return (
                <section className="panel stack">
                  <h2>{t("Что нужно для подбора", "Before you can browse")}</h2>
                  <ul>
                    {data.exclusions.map((x) => (
                      <li key={x}>{gateName(x)}</li>
                    ))}
                  </ul>
                  <Link className="button" to={`/app/pets/${pet.id}`}>
                    {t("Открыть анкету", "View profile")}
                    <ChevronRight />
                  </Link>
                </section>
              );
            if (!candidate)
              return (
                <Empty
                  icon={Search}
                  title={t("Нет подходящих анкет", "No eligible profiles")}
                  text={t(
                    "Проверьте фильтры или загляните позже. Требования к документам остаются в силе.",
                    "Review filters or try later. Evidence requirements stay in effect.",
                  )}
                >
                  {data.next_cursor ? (
                    <button type="button" onClick={() => page(data.next_cursor ?? undefined)}>
                      {t("Искать дальше", "See more")}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => {
                        page(undefined);
                        void query.refetch();
                      }}
                    >
                      {t("Обновить", "Refresh")}
                    </button>
                  )}
                </Empty>
              );
            const Icon = candidate.species === "dog" ? Dog : Cat;
            const pair = { source: pet.id, target: candidate.id, goal };
            return (
              <article key={candidate.id} className="panel stack">
                <figure
                  className="candidate"
                  onPointerDown={(e) => {
                    drag.current = { x: e.clientX, y: e.clientY };
                  }}
                  onPointerCancel={() => {
                    drag.current = null;
                  }}
                  onPointerUp={(e) => {
                    const start = drag.current;
                    drag.current = null;
                    if (
                      start &&
                      Math.abs(e.clientX - start.x) > 100 &&
                      Math.abs(e.clientY - start.y) < 48 &&
                      !query.isFetching
                    )
                      choose(candidate.id, e.clientX > start.x);
                  }}
                >
                  {candidate.photo ? (
                    <img
                      draggable={false}
                      src={`/api/v1/discovery/${candidate.id}/image?pet=${pet.id}&goal=${goal}`}
                      alt={candidate.name}
                    />
                  ) : (
                    <div className="neutral">
                      <Icon />
                      <span>{t("Нет фотографии", "No photo")}</span>
                    </div>
                  )}
                </figure>
                <div>
                  <h2>
                    {candidate.name} · {age(candidate.age_months)}
                  </h2>
                  <p>
                    {label(refData.breeds.find((b) => b.id === candidate.breed))} ·{" "}
                    {label(refData.cities.find((c) => c.id === candidate.city))}
                  </p>
                  <p>
                    {candidate.sex === "male"
                      ? t("Самец", "Male")
                      : candidate.sex === "female"
                        ? t("Самка", "Female")
                        : t("Пол не указан", "Sex unspecified")}{" "}
                    ·{" "}
                    {candidate.size === "small"
                      ? t("Маленький", "Small")
                      : candidate.size === "large"
                        ? t("Крупный", "Large")
                        : t("Средний", "Medium")}
                  </p>
                </div>
                {candidate.verified_until && (
                  <p className="row">
                    <CheckCircle2 />
                    {t("Документы проверены до", "Evidence reviewed until")}{" "}
                    {formatDate(candidate.verified_until, false)}
                  </p>
                )}
                <p className="body-text">{candidate.notes}</p>
                <div className="choices">
                  <button
                    type="button"
                    disabled={action.busy || query.isFetching}
                    onClick={() => choose(candidate.id, false)}
                  >
                    <X />
                    {t("Пропустить", "Pass")}
                  </button>
                  <button
                    type="button"
                    className="primary"
                    disabled={action.busy || query.isFetching}
                    onClick={() => choose(candidate.id, true)}
                  >
                    <Heart />
                    {t("Нравится", "Like")}
                  </button>
                </div>
                <div className="row between">
                  <Report
                    submit={(reason) =>
                      take(
                        api.POST("/api/v1/discovery/flag", {
                          body: { ...pair, action: "report", reason },
                        }),
                      )
                    }
                  />
                  <Confirm
                    title={t("Заблокировать", "Block")}
                    body={t(
                      "Владелец и его питомцы больше не будут видны. Переписка закроется.",
                      "This hides the owner and their pets and closes conversations.",
                    )}
                    busy={action.busy}
                    action={() =>
                      void action.run(async () => {
                        await take(
                          api.POST("/api/v1/discovery/flag", {
                            body: { ...pair, action: "block", reason: "" },
                          }),
                        );
                        refresh("discovery", "matches", "blocks");
                      })
                    }
                  />
                </div>
              </article>
            );
          }}
        </Remote>
      )}
    </>
  );
}
