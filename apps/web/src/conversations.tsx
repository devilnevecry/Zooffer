import { useQuery } from "@tanstack/react-query";
import { ChevronRight, FileLock2, MessagesSquare, Send, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, formatDate, type Model, params, refresh, t, take, upload } from "./client";
import { goalName, Report } from "./introductions";
import { Busy, Confirm, Empty, Picture, Remote, Title, useAction } from "./ui";

export function Inbox() {
  const threads = useQuery({
    queryKey: ["matches"],
    queryFn: () => take(api.GET("/api/v1/matches")),
    refetchInterval: 10000,
  });
  return (
    <>
      <Title>{t("Сообщения", "Messages")}</Title>
      <div className="row between">
        <Link to="/app/requests">
          {t("Заявки", "Requests")}
          <ChevronRight />
        </Link>
        <Link to="/app/groups">
          {t("Группы", "Groups")}
          <ChevronRight />
        </Link>
      </div>
      <Remote query={threads}>
        {(items) =>
          items.length ? (
            <section className="panel">
              {items.map((m) => (
                <Link className="item" to={`/app/matches/${m.id}`} key={m.id}>
                  <div>
                    <h2>{m.pet.name}</h2>
                    <p>
                      {goalName(m.goal)} · {formatDate(m.created_at, false)}
                    </p>
                  </div>
                  {m.unread > 0 && <span className="badge">{m.unread}</span>}
                  <ChevronRight />
                </Link>
              ))}
            </section>
          ) : (
            <Empty
              icon={MessagesSquare}
              title={t("Пока нет диалогов", "No conversations yet")}
              text={t(
                "Личный чат появится, когда оба владельца выберут друг друга.",
                "Private chat opens when both owners choose each other.",
              )}
            >
              <Link className="primary" to="/app/discover">
                {t("Открыть подбор", "Discover")}
              </Link>
            </Empty>
          )
        }
      </Remote>
    </>
  );
}
export function Conversation() {
  const { id = "" } = useParams();
  const [before, older] = useState<string>();
  const query = useQuery({
    queryKey: ["chat", id, before],
    queryFn: () =>
      take(
        api.GET("/api/v1/matches/{item}/messages", {
          params: { path: { item: id }, query: { before } },
        }),
      ),
    refetchInterval: 3000,
    staleTime: 0,
    gcTime: 0,
  });
  const last = query.data?.messages.at(-1);
  const message = last?.id;
  const unread = query.data?.match.unread;
  useEffect(() => {
    if (!before && message && unread && !document.hidden)
      void take(
        api.POST("/api/v1/matches/{item}/read/{message}", { params: { path: { item: id, message } } }),
      )
        .then(() => refresh("matches"))
        .catch(() => {});
  }, [message, before, unread, id]);
  return (
    <>
      <Title back="/app/inbox">{query.data?.match.pet.name ?? t("Разговор", "Chat")}</Title>
      <Remote query={query}>
        {(data) => (
          <>
            <details className="panel">
              <summary>
                <ShieldCheck />
                {t("Перед встречей", "Before meeting")}
              </summary>
              <ul>
                <li>
                  {t("Проверьте документы и происхождение питомцев.", "Check evidence and lineage.")}
                </li>
                <li>{t("Обсудите здоровье с ветеринаром.", "Discuss health with a veterinarian.")}</li>
                <li>
                  {t(
                    "Выбирайте общественное место и не переводите деньги.",
                    "Choose a public place and never transfer money.",
                  )}
                </li>
              </ul>
            </details>
            {data.more && (
              <button type="button" onClick={() => older(data.messages[0]?.id)}>
                {t("Ранее", "Earlier messages")}
              </button>
            )}
            <section className="panel stack" aria-label={t("Переписка", "Conversation")}>
              <div role="log" className="chat-log" aria-label={t("Сообщения", "Messages")}>
                {data.messages.length === 0 && (
                  <p>
                    {t(
                      "Вы выбрали друг друга. Поздоровайтесь и расскажите о питомце.",
                      "You both opted in. Say hello and introduce your pet.",
                    )}
                  </p>
                )}
                {data.messages.map((m) => (
                  <div key={m.id} className={m.mine ? "bubble mine" : "bubble"}>
                    <p className="body-text">{m.body}</p>
                    <small>
                      {m.mine ? t("Вы", "You") : data.match.pet.name} · {formatDate(m.created_at)}
                    </small>
                    {!m.mine && (
                      <Report
                        submit={(reason) =>
                          take(
                            api.POST("/api/v1/matches/{item}/report/{message}", {
                              params: { path: { item: id, message: m.id } },
                              body: { reason },
                            }),
                          )
                        }
                      />
                    )}
                  </div>
                ))}
              </div>
              {before ? (
                <button type="button" onClick={() => older(undefined)}>
                  {t("К новым сообщениям", "Latest messages")}
                </button>
              ) : (
                <Composer id={id} />
              )}
            </section>
            <Shares id={id} shares={data.shares} />
            <Close item={id} />
          </>
        )}
      </Remote>
    </>
  );
}
function Composer({ id }: { id: string }) {
  const [body, set] = useState("");
  const token = useRef(crypto.randomUUID());
  const action = useAction();
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        void action.run(async () => {
          await take(
            api.POST("/api/v1/matches/{item}/messages", {
              ...params(id),
              body: { body, client_id: token.current },
            }),
          );
          token.current = crypto.randomUUID();
          set("");
          refresh("chat");
        });
      }}
    >
      <label>
        {t("Сообщение", "Message")}
        <textarea
          required
          rows={2}
          maxLength={1500}
          value={body}
          onChange={(e) => {
            set(e.target.value);
            token.current = crypto.randomUUID();
          }}
          disabled={action.busy}
        />
      </label>
      {action.feedback}
      <Busy busy={action.busy}>
        <Send />
        {t("Отправить", "Send")}
      </Busy>
    </form>
  );
}

function Close({ item }: { item: string }) {
  const action = useAction();
  const navigate = useNavigate();
  function end(block: boolean) {
    void action.run(async () => {
      if (block) await take(api.POST("/api/v1/matches/{item}/block", params(item)));
      else await take(api.POST("/api/v1/matches/{item}/close", params(item)));
      refresh("matches", "discovery", "blocks");
      navigate("/app/inbox", { replace: true });
    });
  }
  return (
    <>
      <div className="row between">
        {[false, true].map((block) => (
          <Confirm
            busy={action.busy}
            key={String(block)}
            action={() => end(block)}
            title={block ? t("Заблокировать", "Block") : t("Завершить разговор", "End chat")}
            body={
              block
                ? t(
                    "Заблокировать все знакомства с этим владельцем и закрыть переписки?",
                    "Block all introductions and chats with this owner?",
                  )
                : t(
                    "Оба участника потеряют доступ к этому чату.",
                    "This ends chat access for both participants.",
                  )
            }
          />
        ))}
      </div>
      {action.feedback}
    </>
  );
}

function Shares({ id, shares }: { id: string; shares: Model<"Shared">[] }) {
  const files = useQuery({
    queryKey: ["vault"],
    queryFn: () => take(api.GET("/api/v1/media", { params: { query: { purpose: "vault" } } })),
  });
  const action = useAction();
  return (
    <details className="panel">
      <summary>
        <FileLock2 />
        {t("Документы в чате", "Shared documents")} · {shares.length}
      </summary>
      <div className="stack">
        {shares.map((s) => (
          <div className="row between" key={s.id}>
            <a target="_blank" rel="noreferrer" href={`/api/v1/matches/${id}/shares/${s.id}`}>
              {s.mine ? t("Мой файл", "My file") : t("Документ", "Document")} · {formatDate(s.expires)}
            </a>
            {s.mine && (
              <button
                type="button"
                onClick={() =>
                  void action.run(async () => {
                    await take(
                      api.DELETE("/api/v1/matches/{item}/shares/{grant}", {
                        params: { path: { item: id, grant: s.id } },
                      }),
                    );
                    refresh("chat");
                  })
                }
              >
                {t("Отозвать доступ", "Revoke access")}
              </button>
            )}
          </div>
        ))}
        <Link to="/app/vault">{t("Открыть личные файлы", "Open document vault")}</Link>
        <Remote query={files}>
          {(list) =>
            list.length > 0 && (
              <form
                className="stack"
                onSubmit={(e) => {
                  e.preventDefault();
                  const form = e.currentTarget;
                  const media_id = String(new FormData(form).get("doc"));
                  void action.run(async () => {
                    await take(
                      api.POST("/api/v1/matches/{item}/shares", {
                        ...params(id),
                        body: { media_id, consent: true },
                      }),
                    );
                    form.reset();
                    refresh("chat");
                  });
                }}
              >
                <label>
                  {t("Файл", "File")}
                  <select name="doc" required defaultValue="">
                    <option value="">{t("Выберите", "Choose")}</option>
                    {list.map((f) => (
                      <option key={f.id} value={f.id}>
                        {formatDate(f.created_at)} · {f.id.slice(0, 6)}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="tick">
                  <input type="checkbox" required />
                  {t(
                    "Открыть этот файл собеседнику на 24 часа. Сохранённые копии отозвать нельзя.",
                    "Share for 24 hours. Downloaded copies cannot be recalled.",
                  )}
                </label>
                <Busy busy={action.busy}>{t("Поделиться", "Share")}</Busy>
              </form>
            )
          }
        </Remote>
        {action.feedback}
      </div>
    </details>
  );
}

export function Vault() {
  const [purpose, pick] = useState<Model<"Purpose">>("vault");
  const files = useQuery({
    queryKey: ["vault", purpose],
    queryFn: () => take(api.GET("/api/v1/media", { params: { query: { purpose } } })),
  });
  const [file, select] = useState<File | null>(null);
  const action = useAction();
  const [version, bump] = useState(0);
  return (
    <>
      <Title back="/app/settings">{t("Личные файлы", "Private files")}</Title>
      <div className="segment">
        {(["vault", "proof", "photo"] as const).map((k) => (
          <button type="button" key={k} onClick={() => pick(k)} aria-pressed={k === purpose}>
            {k === "vault"
              ? t("Сейф", "Vault")
              : k === "proof"
                ? t("Проверки", "Evidence")
                : t("Фото", "Photos")}
          </button>
        ))}
      </div>
      {purpose === "vault" && (
        <form
          className="panel stack"
          onSubmit={(e) => {
            e.preventDefault();
            void action.run(
              async () => {
                if (file) {
                  await upload(file, "vault");
                  bump(version + 1);
                  select(null);
                  refresh("vault");
                }
              },
              t("Сохранено", "Saved"),
            );
          }}
        >
          <p>
            {t(
              "Файл видите только вы. В чате можно отдельно открыть его на сутки.",
              "Only you can see this file. You can grant a chat participant access for one day.",
            )}
          </p>
          <Picture
            key={version}
            onPick={select}
            required
            title={t("Снимок документа", "Document image")}
          />
          <Busy busy={action.busy}>{t("Сохранить в сейфе", "Store in vault")}</Busy>
        </form>
      )}
      {action.feedback}
      <Remote query={files}>
        {(list) =>
          list.length ? (
            <section className="panel stack">
              {list.map((f) => (
                <div className="row between" key={f.id}>
                  <a href={`/api/v1/media/${f.id}`} target="_blank" rel="noreferrer">
                    {formatDate(f.created_at)} · {f.id.slice(0, 6)}
                  </a>
                  <Confirm
                    title={t("Удалить файл", "Delete file")}
                    busy={action.busy}
                    body={t(
                      "Удаление закроет доступ по ссылкам. Чтобы удалить фото из публикации, сначала отключите его в самой записи.",
                      "Deleting revokes sharing. Detach a published photo before deleting it.",
                    )}
                    action={() =>
                      void action.run(async () => {
                        await take(api.DELETE("/api/v1/media/{item}", params(f.id)));
                        refresh("vault", "pets", "matches");
                      })
                    }
                  />
                </div>
              ))}
            </section>
          ) : (
            <p>{t("Нет файлов", "No files")}</p>
          )
        }
      </Remote>
    </>
  );
}
