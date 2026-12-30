import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  Building2,
  Check,
  ChevronRight,
  Copy,
  Footprints,
  Heart,
  HeartHandshake,
  MessageSquare,
  MessagesSquare,
  NotebookPen,
  PenLine,
  Plus,
  Search,
  UsersRound,
} from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, formatDate, type Model, params, petsQuery, refresh, t, take, upload } from "./client";
import { Report } from "./introductions";
import { Badge, Busy, Confirm, Empty, Picture, Remote, Title, useAction, useApp } from "./ui";

export const noticeQuery = {
  queryKey: ["alerts"],
  queryFn: () => take(api.GET("/api/v1/notifications")),
  refetchInterval: 20000,
};
const category = (v: Model<"Category">) =>
  v === "story"
    ? t("История", "Story")
    : v === "question"
      ? t("Вопрос", "Question")
      : t("Запись", "Post");
const alias = (v: string) => `${t("Владелец", "Owner")} · ${v}`;
const refreshSocial = () => refresh("feed", "post", "comments", "alerts", "groups");
type Tab = "nearby" | "following" | "questions" | "mine";

export function Home() {
  const notices = useQuery(noticeQuery);
  const pending = notices.data?.filter((n) => !n.seen_at).length ?? 0;
  const [search, set] = useSearchParams();
  const tabs: { id: Tab; title: string }[] = [
    { id: "nearby", title: t("Рядом", "Nearby") },
    { id: "following", title: t("Подписки", "Following") },
    { id: "questions", title: t("Вопросы", "Questions") },
    { id: "mine", title: t("Мои", "Mine") },
  ];
  const tab = tabs.find((v) => v.id === search.get("tab"))?.id ?? "nearby";
  return (
    <>
      <Title
        action={
          <Link
            className="button"
            to="/app/notifications"
            aria-label={`${t("Уведомления", "Notifications")} ${pending}`}
          >
            <Bell />
            {pending || null}
          </Link>
        }
      >
        {t("Главная", "Home")}
      </Title>
      <div className="shortcuts">
        <Link to="/app/lost">
          <Search />
          {t("Потеряшки", "Lost & found")}
        </Link>
        <Link to="/app/walks">
          <Footprints />
          {t("Прогулки", "Walks")}
        </Link>
        <Link to="/app/services">
          <Building2 />
          {t("Услуги", "Services")}
        </Link>
        <Link to="/app/shelters">
          <HeartHandshake />
          {t("Приюты", "Shelters")}
        </Link>
        <Link to="/app/groups">
          <UsersRound />
          {t("Группы", "Groups")}
        </Link>
        <Link to="/app/pets">
          <Heart />
          {t("Питомцы", "Pets")}
        </Link>
      </div>
      <div className="segment tabs">
        {tabs.map((v) => (
          <button
            type="button"
            aria-pressed={tab === v.id}
            key={v.id}
            onClick={() => set({ tab: v.id })}
          >
            {v.title}
          </button>
        ))}
      </div>
      <Link className="post-new" to="/app/posts/new">
        <PenLine />
        {t("Что нового у вашего питомца?", "What’s new with your pet?")}
        <Plus />
      </Link>
      <Timeline key={tab} tab={tab} />
    </>
  );
}

export function Timeline({ tab = "nearby", group }: { tab?: Tab; group?: string }) {
  const [cursor, page] = useState<string>();
  const query = useQuery({
    queryKey: ["feed", tab, group, cursor],
    queryFn: () =>
      take(api.GET("/api/v1/feed", { params: { query: { group_id: group, tab, cursor } } })),
    refetchInterval: 30000,
  });
  return (
    <Remote query={query}>
      {(list) => (
        <>
          {cursor && (
            <button type="button" onClick={() => page(undefined)}>
              {t("К свежим записям", "Latest posts")}
            </button>
          )}
          {list.length ? (
            list.map((p) => <PostCard key={p.id} post={p} />)
          ) : (
            <Empty
              icon={tab === "following" ? UsersRound : MessagesSquare}
              title={
                tab === "following"
                  ? t("Здесь будут записи по подписке", "Follow owners to see their posts")
                  : t("Пока нет записей", "No posts yet")
              }
              text={
                tab === "following"
                  ? t(
                      "Откройте запись в разделе «Рядом» и подпишитесь на автора.",
                      "Browse Nearby and follow someone from their post.",
                    )
                  : t(
                      "Начните с вопроса о прогулках или поделитесь историей питомца. Публикации проходят проверку.",
                      "Ask about walks or share your pet's story. We review posts before they appear.",
                    )
              }
            >
              {tab === "following" ? (
                <Link className="primary" to="/app/feed">
                  {t("Смотреть рядом", "Browse nearby")}
                </Link>
              ) : (
                <Link
                  className="primary"
                  to={group ? `/app/posts/new?group=${group}` : "/app/posts/new"}
                >
                  <NotebookPen />
                  {t("Написать", "Create post")}
                </Link>
              )}
            </Empty>
          )}
          {list.length === 20 && (
            <button type="button" onClick={() => page(list.at(-1)?.id)}>
              {t("Более ранние записи", "Earlier posts")}
            </button>
          )}
        </>
      )}
    </Remote>
  );
}

export function SafetyTools({ submit }: { submit: (action: Model<"Concern">) => Promise<unknown> }) {
  const action = useAction();
  const navigate = useNavigate();
  return (
    <details className="safety-tools">
      <summary>{t("Безопасность", "Safety")}</summary>
      <div className="stack">
        <Report submit={(reason) => submit({ action: "report", reason })} />
        <Confirm
          title={t("Заблокировать владельца", "Block owner")}
          busy={action.busy}
          body={t(
            "Существующие чаты и знакомства закроются.",
            "This closes all introductions and chats with this owner.",
          )}
          action={() =>
            void action.run(async () => {
              await submit({ action: "block", reason: "" });
              refreshSocial();
              refresh(
                "matches",
                "discovery",
                "blocks",
                "local",
                "directory",
                "requests",
                "reviews",
                "sightings",
              );
              navigate("/app/feed", { replace: true });
            })
          }
        />
        {action.feedback}
      </div>
    </details>
  );
}
function CommunitySafety({ id }: { id: string }) {
  return (
    <SafetyTools
      submit={(body) => take(api.POST("/api/v1/community/{item}/flag", { ...params(id), body }))}
    />
  );
}
function PostCard({ post: p, full = false }: { post: Model<"Post">; full?: boolean }) {
  const navigate = useNavigate();
  const action = useAction();
  const path = `/app/posts/${p.id}`;
  return (
    <article className="panel stack">
      <div className="row between">
        <div>
          <strong>
            {p.mine ? t("Вы", "You") : alias(p.author)}
            {p.title ? ` · ${p.title}` : ""}
          </strong>
          <small>
            {category(p.category)} · {formatDate(p.created_at)}
            {p.updated_at !== p.created_at ? t(" · изменено", " · edited") : ""}
          </small>
        </div>
        {p.mine ? (
          <Badge state={p.state} />
        ) : (
          <button
            type="button"
            className="link"
            aria-pressed={p.following}
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => {
                await take(
                  api.PUT("/api/v1/posts/{item}/follow", {
                    ...params(p.id),
                    body: { enabled: !p.following },
                  }),
                );
                refreshSocial();
              })
            }
          >
            {p.following ? t("Отписаться", "Unfollow") : t("Подписаться", "Follow")}
          </button>
        )}
      </div>
      {p.group_id && (
        <Link className="text-link" to={`/app/groups/${p.group_id}`}>
          <UsersRound />
          {p.group_name}
        </Link>
      )}
      <p className="body-text">{p.body}</p>
      {p.photo && (
        <img
          className="post-photo"
          src={`/api/v1/posts/${p.id}/image?v=${p.revision}`}
          alt={p.title || t("Фотография к записи", "Post attachment")}
        />
      )}
      {p.expires && (
        <small>
          {t("История доступна до", "Story expires")} {formatDate(p.expires)}
        </small>
      )}
      {p.state === "published" ? (
        <div className="row between post-actions">
          <button
            className="link"
            type="button"
            aria-label={`${t("Нравится", "Like")} ${p.reactions}`}
            aria-pressed={p.reacted}
            disabled={action.busy}
            onClick={() =>
              void action.run(async () => {
                await take(
                  api.PUT("/api/v1/posts/{item}/reaction", {
                    ...params(p.id),
                    body: { enabled: !p.reacted },
                  }),
                );
                refreshSocial();
              })
            }
          >
            <Heart fill={p.reacted ? "currentColor" : "none"} />
            {p.reactions}
          </button>
          {!full && (
            <Link to={path} aria-label={`${t("Комментарии", "Comments")} ${p.comments}`}>
              <MessageSquare />
              {p.comments}
            </Link>
          )}
          <button
            type="button"
            className="link"
            onClick={() =>
              void action.run(
                async () => {
                  await navigator.clipboard.writeText(location.origin + path);
                },
                t("Ссылка для участников скопирована", "Member link copied"),
              )
            }
          >
            <Copy />
            {t("Ссылка", "Copy link")}
          </button>
        </div>
      ) : (
        <p className="notice">
          {p.state === "pending"
            ? t("Видите только вы. Идёт проверка.", "Only you can see this during review.")
            : p.reason}
        </p>
      )}
      {p.mine ? (
        <div className="row between">
          {p.state !== "closed" && (
            <Link to={`${path}/edit`}>
              <PenLine />
              {t("Изменить", "Edit")}
            </Link>
          )}
          <Confirm
            title={t("Удалить запись", "Delete post")}
            body={t("Запись и ответы будут удалены.", "This removes the post and all replies.")}
            busy={action.busy}
            action={() =>
              void action.run(async () => {
                await take(api.DELETE("/api/v1/posts/{item}", params(p.id)));
                refreshSocial();
                if (full) navigate("/app/feed", { replace: true });
              })
            }
          />
        </div>
      ) : (
        <CommunitySafety id={p.id} />
      )}
      {action.feedback}
    </article>
  );
}

export function PostForm({ post }: { post?: Model<"Post"> }) {
  const { me } = useApp();
  const [search] = useSearchParams();
  const group = post?.group_id ?? search.get("group");
  const draft = `zooffer:${me.id}:post:${post?.id ?? group ?? "local"}`;
  const [value, setValue] = useState(() => sessionStorage.getItem(draft) ?? post?.body ?? "");
  const [file, pick] = useState<File | null>(null);
  const [key] = useState(() => crypto.randomUUID());
  const pets = useQuery(petsQuery);
  const navigate = useNavigate();
  const action = useAction();
  const back = group ? `/app/groups/${group}` : "/app/feed";
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    void action.run(async () => {
      const media_id = file ? await upload(file, "photo") : form.has("detach") ? null : post?.media_id;
      const body = { body: value, media_id, pet_id: String(form.get("pet") ?? "") || null };
      let id = post?.id;
      if (post)
        await take(
          api.PATCH("/api/v1/posts/{item}", {
            ...params(post.id),
            body: { ...body, revision: post.revision },
          }),
        );
      else
        id = (
          await take(
            api.POST("/api/v1/posts", {
              body: {
                ...body,
                key,
                category: form.get("category") as Model<"Category">,
                group_id: group,
              },
            }),
          )
        ).id;
      sessionStorage.removeItem(draft);
      refreshSocial();
      navigate(`/app/posts/${id}`, { replace: true });
    });
  }
  return (
    <>
      <Title back={back}>
        {post ? t("Изменить запись", "Edit post") : t("Новая запись", "New post")}
      </Title>
      <form onSubmit={submit} className="panel stack">
        {!post && (
          <label>
            {t("Формат", "Format")}
            <select name="category">
              {(["post", "question", "story"] as const).map((v) => (
                <option key={v} value={v}>
                  {category(v)}
                  {v === "story" ? t(" на 24 часа", " for 24 hours") : ""}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          {t("Текст записи", "Post text")}
          <textarea
            value={value}
            onChange={(e) => {
              setValue(e.target.value);
              sessionStorage.setItem(draft, e.target.value);
            }}
            rows={6}
            required
            maxLength={2500}
          />
          <small>
            {t(
              "Черновик текста остаётся в этой вкладке. Не указывайте контакты.",
              "Text drafts stay in this tab. Leave out contact details.",
            )}
          </small>
        </label>
        <Remote query={pets}>
          {(list) =>
            list.length > 0 && (
              <label>
                {t("Добавить имя питомца к записи", "Include a pet name")}
                <select name="pet" defaultValue={post?.pet_id ?? ""}>
                  <option value="">{t("Без имени", "No pet name")}</option>
                  {list.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
            )
          }
        </Remote>
        {post?.photo && (
          <label className="tick">
            <input type="checkbox" name="detach" />
            {t("Убрать фотографию", "Remove picture")}
          </label>
        )}
        <Picture onPick={pick} />
        <p className="notice">
          {group
            ? t(
                "Запись появится в группе после проверки.",
                "This will appear in the group after review.",
              )
            : t(
                "Запись увидят владельцы в вашем городе после проверки.",
                "Owners in your city will see this after review.",
              )}
        </p>
        {action.feedback}
        <Busy busy={action.busy}>{t("Отправить на проверку", "Submit for review")}</Busy>
      </form>
    </>
  );
}

function Reply({ item }: { item: Model<"Comment"> }) {
  const [edit, set] = useState(false);
  const action = useAction();
  return (
    <div className="stack comment">
      <div className="row">
        <strong>{item.mine ? t("Вы", "You") : alias(item.author)}</strong>
        <small>{formatDate(item.updated_at)}</small>
        {item.state !== "published" && <Badge state={item.state} />}
      </div>
      {edit ? (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            const body = String(new FormData(e.currentTarget).get("reply"));
            void action.run(async () => {
              await take(
                api.PATCH("/api/v1/comments/{item}", {
                  ...params(item.id),
                  body: { revision: item.revision, body },
                }),
              );
              refreshSocial();
              set(false);
            });
          }}
        >
          <label>
            {t("Ответ", "Reply")}
            <textarea required name="reply" defaultValue={item.body} maxLength={1000} />
          </label>
          <Busy busy={action.busy}>{t("Сохранить", "Save")}</Busy>
        </form>
      ) : (
        <p className="body-text">{item.body}</p>
      )}
      {item.mine ? (
        <div className="row between">
          <button type="button" className="link" onClick={() => set(!edit)}>
            {edit ? t("Отмена", "Cancel") : t("Изменить", "Edit")}
          </button>
          <Confirm
            title={t("Удалить ответ", "Delete reply")}
            body={t("Это действие нельзя отменить.", "This cannot be undone.")}
            busy={action.busy}
            action={() =>
              void action.run(async () => {
                await take(api.DELETE("/api/v1/comments/{item}", params(item.id)));
                refreshSocial();
              })
            }
          />
        </div>
      ) : (
        <CommunitySafety id={item.id} />
      )}
      {action.feedback}
    </div>
  );
}
function Replies({ id }: { id: string }) {
  const [cursor, more] = useState<string>();
  const replies = useQuery({
    queryKey: ["comments", id, cursor],
    queryFn: () =>
      take(
        api.GET("/api/v1/posts/{item}/comments", { params: { path: { item: id }, query: { cursor } } }),
      ),
    refetchInterval: 20000,
  });
  const action = useAction();
  return (
    <section className="panel stack">
      <h2>{t("Комментарии", "Comments")}</h2>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const body = String(new FormData(form).get("comment"));
          void action.run(
            async () => {
              await take(
                api.POST("/api/v1/posts/{item}/comments", {
                  ...params(id),
                  body: { body, key: crypto.randomUUID() },
                }),
              );
              form.reset();
              more(undefined);
              refreshSocial();
            },
            t("Ответ на проверке", "Reply submitted for review"),
          );
        }}
      >
        <label>
          {t("Ваш ответ", "Your reply")}
          <textarea rows={2} name="comment" maxLength={1000} required />
        </label>
        {action.feedback}
        <Busy busy={action.busy}>{t("Ответить", "Reply")}</Busy>
      </form>
      <Remote query={replies}>
        {(items) => (
          <>
            {items.map((c) => (
              <Reply key={c.id} item={c} />
            ))}
            {items.length === 50 && (
              <button type="button" onClick={() => more(items.at(-1)?.id)}>
                {t("Ранее", "Older")}
              </button>
            )}
          </>
        )}
      </Remote>
    </section>
  );
}
export function PostRoute({ edit = false }: { edit?: boolean }) {
  const { id = "" } = useParams();
  const post = useQuery({
    queryKey: ["post", id],
    queryFn: () => take(api.GET("/api/v1/posts/{item}", params(id))),
    refetchInterval: edit ? false : 15000,
  });
  return (
    <Remote query={post}>
      {(p) =>
        edit && p.mine ? (
          <PostForm post={p} />
        ) : (
          <>
            <Title back={p.group_id ? `/app/groups/${p.group_id}` : "/app/feed"}>
              {category(p.category)}
            </Title>
            <PostCard full post={p} />
            {p.state === "published" && <Replies id={id} />}
          </>
        )
      }
    </Remote>
  );
}

export function Notifications() {
  const query = useQuery(noticeQuery);
  const action = useAction();
  const names: Record<string, [string, string]> = {
    match: [t("Взаимный выбор", "Mutual choice"), "matches"],
    message: [t("Новое сообщение", "New message"), "matches"],
    comment: [t("Ответ на вашу запись", "Reply to your post"), "posts"],
    lost: [t("Пропажа в вашем районе", "Missing pet nearby"), "lost"],
    sighting: [t("Новое наблюдение", "New sighting"), "lost"],
    walk_cancelled: [t("Прогулка отменена", "Walk cancelled"), "walks"],
    walk: [t("Изменения встречи", "Walk update"), "walks"],
    request: [t("Обновление заявки", "Request update"), "requests"],
  };
  return (
    <>
      <Title back="/app/feed">{t("Уведомления", "Notifications")}</Title>
      <Remote query={query}>
        {(items) =>
          items.length ? (
            <div className="panel stack">
              <button
                type="button"
                onClick={() =>
                  void action.run(async () => {
                    await take(api.POST("/api/v1/notifications/read"));
                    refresh("alerts");
                  })
                }
              >
                <Check />
                {t("Прочитать все", "Mark all read")}
              </button>
              {action.feedback}
              {items.map((n) => {
                const info = names[n.kind];
                return (
                  info && (
                    <Link
                      className="item"
                      key={n.id}
                      to={n.kind === "walk_cancelled" ? "/app/walks" : `/app/${info[1]}/${n.target}`}
                    >
                      <div>
                        {info[0]}
                        <small>{formatDate(n.created_at)}</small>
                      </div>
                      {!n.seen_at && <span className="badge">{t("Новое", "New")}</span>}
                      <ChevronRight />
                    </Link>
                  )
                );
              })}
            </div>
          ) : (
            <Empty
              icon={Bell}
              title={t("Новых уведомлений нет", "No notifications")}
              text={t("Выберите, о чём сообщать.", "Choose the updates you want.")}
            >
              <Link to="/app/settings">{t("Настроить", "Preferences")}</Link>
            </Empty>
          )
        }
      </Remote>
    </>
  );
}
