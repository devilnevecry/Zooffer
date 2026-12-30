import { useQuery } from "@tanstack/react-query";
import { ChevronRight, LockKeyhole, Plus, UsersRound } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, formatDate, label, type Model, params, refresh, t, take } from "./client";
import { SafetyTools, Timeline } from "./feed";
import { Badge, Busy, Confirm, Empty, Remote, Title, useAction, useApp } from "./ui";

export function Groups() {
  const { refData } = useApp();
  const [breed, filter] = useState("");
  const [cursor, page] = useState<string>();
  const query = useQuery({
    queryKey: ["groups", breed, cursor],
    queryFn: () =>
      take(api.GET("/api/v1/groups", { params: { query: { breed: breed || undefined, cursor } } })),
  });
  const add = (
    <Link className="button" to="/app/groups/new">
      <Plus />
      {t("Создать", "Create")}
    </Link>
  );
  return (
    <>
      <Title back="/app/feed" action={add}>
        {t("Группы", "Groups")}
      </Title>
      <label>
        {t("Порода", "Breed")}
        <select
          value={breed}
          onChange={(e) => {
            filter(e.target.value);
            page(undefined);
          }}
        >
          <option value="">{t("Все группы", "All groups")}</option>
          {refData.breeds.map((b) => (
            <option key={b.id} value={b.id}>
              {label(b)}
            </option>
          ))}
        </select>
      </label>
      <Remote query={query}>
        {(list) =>
          list.length ? (
            <section className="panel">
              {list.map((g) => (
                <Link className="item" key={g.id} to={`/app/groups/${g.id}`}>
                  {g.private ? <LockKeyhole /> : <UsersRound />}
                  <div>
                    <h2>{g.title}</h2>
                    <p>
                      {g.breed
                        ? label(refData.breeds.find((b) => b.id === g.breed))
                        : t("Городское сообщество", "City group")}{" "}
                      · {g.members}
                    </p>
                    {g.state !== "published" && <Badge state={g.state} />}
                  </div>
                  <ChevronRight />
                </Link>
              ))}
              {list.length === 50 && (
                <button type="button" onClick={() => page(list.at(-1)?.id)}>
                  {t("Далее", "Next")}
                </button>
              )}
            </section>
          ) : (
            <Empty
              icon={UsersRound}
              title={t("Пока нет групп", "No groups yet")}
              text={t(
                "Объедините владельцев одной породы или соседей.",
                "Bring neighbors or owners of one breed together.",
              )}
            />
          )
        }
      </Remote>
    </>
  );
}
export function NewGroup() {
  const action = useAction();
  const { refData } = useApp();
  const navigate = useNavigate();
  const [key] = useState(() => crypto.randomUUID());
  return (
    <>
      <Title back="/app/groups">{t("Новая группа", "New group")}</Title>
      <form
        className="panel stack"
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          void action.run(async () => {
            const result = await take(
              api.POST("/api/v1/groups", {
                body: {
                  key,
                  title: String(form.get("title")),
                  rules: String(form.get("rules")),
                  breed: String(form.get("breed")) || null,
                  private: form.has("private"),
                },
              }),
            );
            refresh("groups");
            navigate(`/app/groups/${result.id}`, { replace: true });
          });
        }}
      >
        <label>
          {t("Название", "Name")}
          <input name="title" minLength={2} maxLength={80} required />
        </label>
        <label>
          {t("Порода", "Breed")}
          <select name="breed">
            <option value="">{t("Группа города", "City group")}</option>
            {refData.breeds.map((b) => (
              <option key={b.id} value={b.id}>
                {label(b)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("Правила и описание", "Rules and description")}
          <textarea name="rules" minLength={3} maxLength={700} required rows={5} />
          <small>
            {t("Эти сведения видны до вступления.", "This information is visible before joining.")}
          </small>
        </label>
        <label className="tick">
          <input type="checkbox" name="private" />
          {t("Закрытая группа с одобрением заявок", "Private group with membership requests")}
        </label>
        {action.feedback}
        <Busy busy={action.busy}>{t("Отправить на проверку", "Submit for review")}</Busy>
      </form>
    </>
  );
}
function Applications({ id }: { id: string }) {
  const action = useAction();
  const query = useQuery({
    queryKey: ["members", id],
    queryFn: () => take(api.GET("/api/v1/groups/{item}/requests", params(id))),
    refetchInterval: 15000,
  });
  return (
    <Remote query={query}>
      {(list) =>
        list.length > 0 && (
          <section className="panel stack">
            <h2>{t("Заявки", "Membership requests")}</h2>
            {list.map((r) => (
              <div key={r.id} className="row between">
                <b>
                  {t("Владелец", "Owner")} · {r.alias}
                </b>
                <small>{formatDate(r.created_at)}</small>
                {[true, false].map((enabled) => (
                  <button
                    type="button"
                    key={String(enabled)}
                    disabled={action.busy}
                    onClick={() =>
                      void action.run(async () => {
                        await take(
                          api.PUT("/api/v1/groups/{item}/requests/{entry}", {
                            params: { path: { item: id, entry: r.id } },
                            body: { enabled },
                          }),
                        );
                        refresh("members", "group", "groups");
                      })
                    }
                  >
                    {enabled ? t("Принять", "Accept") : t("Отклонить", "Decline")}
                  </button>
                ))}
              </div>
            ))}
            {action.feedback}
          </section>
        )
      }
    </Remote>
  );
}
export function Group() {
  const { id = "" } = useParams();
  const query = useQuery({
    queryKey: ["group", id],
    queryFn: () => take(api.GET("/api/v1/groups/{item}", params(id))),
    refetchInterval: 15000,
  });
  return <Remote query={query}>{(g) => <GroupDetail group={g} />}</Remote>;
}
function GroupDetail({ group: g }: { group: Model<"Group"> }) {
  const action = useAction();
  const navigate = useNavigate();
  return (
    <>
      <Title back="/app/groups">{g.title}</Title>
      <section className="panel stack">
        <div className="row">
          {g.private ? <LockKeyhole /> : <UsersRound />}
          {g.private ? t("Закрытая группа", "Private group") : t("Открытая группа", "Open group")} ·{" "}
          {t("Участников", "Members")} {g.members}
          <Badge state={g.state} />
        </div>
        <p className="body-text">{g.rules}</p>
        {g.mine ? (
          <Confirm
            title={t("Удалить группу", "Delete group")}
            busy={action.busy}
            body={t(
              "При удалении группы будут удалены все её записи и обсуждения.",
              "All group posts and discussions will be deleted.",
            )}
            action={() =>
              void action.run(async () => {
                await take(api.DELETE("/api/v1/groups/{item}", params(g.id)));
                refresh("groups", "feed");
                navigate("/app/groups", { replace: true });
              })
            }
          />
        ) : (
          <>
            <button
              type="button"
              disabled={action.busy}
              onClick={() =>
                void action.run(async () => {
                  await take(
                    api.PUT("/api/v1/groups/{item}/membership", {
                      ...params(g.id),
                      body: { enabled: !g.joined && !g.waiting },
                    }),
                  );
                  refresh("group", "groups", "feed");
                })
              }
            >
              {g.joined
                ? t("Выйти из группы", "Leave group")
                : g.waiting
                  ? t("Отменить заявку", "Withdraw request")
                  : g.private
                    ? t("Подать заявку", "Request access")
                    : t("Вступить", "Join")}
            </button>
            {!g.private || g.joined ? (
              <SafetyTools
                submit={(body) =>
                  take(api.POST("/api/v1/community/{item}/flag", { ...params(g.id), body }))
                }
              />
            ) : null}
          </>
        )}
        {action.feedback}
      </section>
      {g.mine && g.private && <Applications id={g.id} />}
      {g.joined && g.state === "published" && (
        <Link className="primary" to={`/app/posts/new?group=${g.id}`}>
          <Plus />
          {t("Запись в группе", "Post to group")}
        </Link>
      )}
      {g.state === "published" && (!g.private || g.joined) && <Timeline group={g.id} />}
    </>
  );
}
