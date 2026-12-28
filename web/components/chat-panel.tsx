"use client";

import Link from "next/link";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import { ArrowIcon, ChatIcon, PawIcon, ShieldIcon } from "./icons";
import { ReportButton } from "./report-button";
import { useToast } from "./toast-provider";
import { api, ClientApiError } from "@/lib/client";
import { formatDateTime, initials } from "@/lib/format";
import type { ConversationDetail, MessagePageView } from "@/lib/types";

const POLL_MS = 4_000;

export function ChatPanel({
  initial,
  basePath = "/account",
  listingPath = "/listing",
  compact = false,
}: {
  initial: ConversationDetail | null;
  basePath?: string;
  listingPath?: string;
  compact?: boolean;
}) {
  const showToast = useToast();
  const [detail, setDetail] = useState(initial);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [blocked, setBlocked] = useState(initial?.conversation.blocked ?? false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const [connectionIssue, setConnectionIssue] = useState(false);
  const [blockBusy, setBlockBusy] = useState(false);
  const historyLoaded = useRef(false);
  const requestSequence = useRef(0);
  const scrollToEnd = useRef(true);
  const scrollAnchor = useRef<{ height: number; top: number } | null>(null);
  const conversationId = initial?.conversation.public_id;

  const load = useCallback(async () => {
    if (!conversationId) return;
    const request = ++requestSequence.current;
    try {
      const fresh = await api<ConversationDetail>(`/api/v1/conversations/${conversationId}`);
      if (request !== requestSequence.current) return;
      const scroll = scrollRef.current;
      if (!scrollAnchor.current && scroll) {
        scrollToEnd.current = scroll.scrollHeight - scroll.clientHeight - scroll.scrollTop < 80;
      }
      setDetail((current) => {
        if (!current || !historyLoaded.current) return fresh;
        const firstTimestamp = fresh.messages[0]?.created_at;
        const freshIds = new Set(fresh.messages.map((message) => message.id));
        const older = firstTimestamp
          ? current.messages.filter(
              (message) => message.created_at <= firstTimestamp && !freshIds.has(message.id),
            )
          : [];
        return {
          ...fresh,
          messages: [...older, ...fresh.messages],
          next_cursor: current.next_cursor,
          has_more: current.has_more,
        };
      });
      setBlocked(fresh.conversation.blocked);
      setConnectionIssue(false);
      if (fresh.conversation.unread_count > 0 && document.visibilityState === "visible") {
        void api(`/api/v1/conversations/${conversationId}/read`, { method: "POST" }).catch(
          () => undefined,
        );
      }
    } catch (err) {
      if (request !== requestSequence.current) return;
      if (err instanceof ClientApiError && [401, 403, 404].includes(err.status)) setDetail(null);
      else setConnectionIssue(true);
    }
  }, [conversationId]);

  useEffect(() => {
    if (!conversationId) return;
    void api(`/api/v1/conversations/${conversationId}/read`, { method: "POST" }).catch(
      () => undefined,
    );
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, POLL_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      requestSequence.current += 1;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [conversationId, load]);

  useLayoutEffect(() => {
    const scroll = scrollRef.current;
    if (!scroll) return;
    if (scrollAnchor.current) {
      scroll.scrollTop =
        scrollAnchor.current.top + scroll.scrollHeight - scrollAnchor.current.height;
      scrollAnchor.current = null;
    } else if (scrollToEnd.current) {
      scroll.scrollTop = scroll.scrollHeight;
    }
  }, [detail?.messages]);

  const sendText = async () => {
    if (!conversationId || !text.trim() || sending || blocked) return;
    setSending(true);
    try {
      await api(`/api/v1/conversations/${conversationId}/messages`, {
        method: "POST",
        body: { body: text.trim() },
      });
      setText("");
      await load();
      if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
      scrollToEnd.current = true;
    } catch (err) {
      showToast(
        err instanceof ClientApiError ? err.message : "Не удалось отправить сообщение",
        "error",
      );
    } finally {
      setSending(false);
    }
  };

  const send = (event: React.FormEvent) => {
    event.preventDefault();
    void sendText();
  };

  const loadOlder = async () => {
    if (!conversationId || !detail?.next_cursor || loadingOlder) return;
    setLoadingOlder(true);
    try {
      const page = await api<MessagePageView>(
        `/api/v1/conversations/${conversationId}/messages?cursor=${encodeURIComponent(detail.next_cursor)}`,
      );
      if (scrollRef.current)
        scrollAnchor.current = {
          height: scrollRef.current.scrollHeight,
          top: scrollRef.current.scrollTop,
        };
      historyLoaded.current = true;
      setDetail((current) =>
        current
          ? {
              ...current,
              messages: [
                ...page.items.filter(
                  (message) => !current.messages.some((existing) => existing.id === message.id),
                ),
                ...current.messages,
              ],
              next_cursor: page.next_cursor,
              has_more: page.has_more,
            }
          : current,
      );
    } catch {
      showToast("Не удалось загрузить историю", "error");
    } finally {
      setLoadingOlder(false);
    }
  };

  const toggleBlock = async () => {
    if (!conversationId || blockBusy) return;
    const nextBlocked = !blocked;
    if (
      nextBlocked &&
      !window.confirm(
        "Заблокировать пользователя? Он не сможет писать вам, а вы — ему, пока блокировка не будет снята.",
      )
    ) {
      return;
    }
    setBlockBusy(true);
    try {
      await api(`/api/v1/conversations/${conversationId}/block`, {
        method: nextBlocked ? "POST" : "DELETE",
      });
      setBlocked(nextBlocked);
      showToast(nextBlocked ? "Пользователь заблокирован" : "Блокировка снята");
      await load();
    } catch (err) {
      showToast(
        err instanceof ClientApiError ? err.message : "Не удалось изменить блокировку",
        "error",
      );
    } finally {
      setBlockBusy(false);
    }
  };

  if (!detail) {
    return (
      <div className="empty-state">
        <ChatIcon width={44} height={44} />
        <h2>Диалог не найден</h2>
        <p>Возможно, он был удалён или у вас нет доступа к этой переписке.</p>
        <Link href={`${basePath}/chats`} className="btn btn-secondary">
          Все сообщения
        </Link>
      </div>
    );
  }

  const conversation = detail.conversation;

  return (
    <div className={`chat-page${compact ? " chat-page-compact" : ""}`}>
      {!compact && (
        <nav className="breadcrumbs" aria-label="Навигация">
          <Link href={`${basePath}/chats`}>Сообщения</Link>
          <span aria-hidden="true">/</span>
          <span>{conversation.counterpart.display_name ?? "Владелец"}</span>
        </nav>
      )}

      {compact && (
        <header className="chat-compact-head">
          <span className="chat-index-avatar">
            {conversation.listing?.primary_photo_url ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={conversation.listing.primary_photo_url} alt="" />
            ) : (
              initials(conversation.counterpart.display_name)
            )}
          </span>
          <span className="grow">
            <strong>{conversation.counterpart.display_name ?? "Владелец"}</strong>
            <small>
              {conversation.listing
                ? `${conversation.listing.animal_name} · ${conversation.listing.title}`
                : "Взаимное совпадение"}
            </small>
          </span>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => void toggleBlock()}
            disabled={blockBusy}
          >
            {blocked ? "Разблокировать" : "Блок"}
          </button>
        </header>
      )}

      <div className={`chat-layout${compact ? " chat-layout-compact" : ""}`}>
        {!compact && (
          <aside className="chat-context">
            <div className="chat-context-head">
              <span className="chat-index-avatar">
                {conversation.listing?.primary_photo_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={conversation.listing.primary_photo_url} alt="" />
                ) : (
                  initials(conversation.counterpart.display_name)
                )}
              </span>
              <div>
                <strong>{conversation.counterpart.display_name ?? "Владелец"}</strong>
                <p>
                  {conversation.conversation_type === "match"
                    ? "Взаимное совпадение"
                    : "Запрос по объявлению"}
                </p>
              </div>
            </div>
            {conversation.listing && (
              <Link
                href={`${listingPath}/${conversation.listing.slug}`}
                className="chat-context-listing"
              >
                {conversation.listing.primary_photo_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={conversation.listing.primary_photo_url} alt="" />
                ) : (
                  <span className="chat-index-avatar">
                    <PawIcon width={22} height={22} />
                  </span>
                )}
                <span>
                  <strong>{conversation.listing.animal_name}</strong>
                  <small>{conversation.listing.title}</small>
                </span>
                <ArrowIcon width={16} height={16} />
              </Link>
            )}
            <div className="privacy-note">
              <ShieldIcon width={18} height={18} />
              <span>
                Не отправляйте предоплату и коды из SMS. Контакты передавайте только когда сами
                решите это сделать.
              </span>
            </div>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => void toggleBlock()}
              disabled={blockBusy}
            >
              {blocked ? "Снять блокировку" : "Заблокировать пользователя"}
            </button>
          </aside>
        )}

        <section
          className="chat-pane"
          aria-label={`Переписка с ${conversation.counterpart.display_name ?? "владельцем"}`}
        >
          {!compact && (
            <header className="chat-pane-head">
              <div className="grow">
                <strong>{conversation.counterpart.display_name ?? "Владелец"}</strong>
                <div className="muted small">
                  {blocked ? "Переписка ограничена блокировкой" : "Переписка внутри Zooffer"}
                </div>
              </div>
              {conversation.listing && (
                <Link
                  href={`${listingPath}/${conversation.listing.slug}`}
                  className="btn btn-secondary btn-sm"
                >
                  Объявление
                </Link>
              )}
            </header>
          )}

          {connectionIssue && (
            <p role="status" className="notice warn">
              Не удалось обновить переписку. Повторим запрос при восстановлении соединения.
            </p>
          )}
          <div
            className="chat-scroll"
            ref={scrollRef}
            role="log"
            aria-live="polite"
            aria-relevant="additions text"
          >
            {detail.has_more && (
              <button
                type="button"
                className="btn btn-ghost btn-sm chat-older"
                onClick={() => void loadOlder()}
                disabled={loadingOlder}
              >
                {loadingOlder ? "Загружаем…" : "Показать более ранние"}
              </button>
            )}
            {detail.messages.map((message) => (
              <div className={`bubble${message.mine ? " mine" : ""}`} key={message.id}>
                <span className="bubble-body">{message.body}</span>
                <span className="bubble-time">{formatDateTime(message.created_at)}</span>
                {!message.mine && (
                  <ReportButton
                    targetType="message"
                    targetId={message.id}
                    label="Пожаловаться"
                    className="bubble-report"
                  />
                )}
              </div>
            ))}
          </div>

          <form className="composer" onSubmit={send}>
            <label htmlFor="message-body" className="sr-only">
              Сообщение
            </label>
            <textarea
              id="message-body"
              value={text}
              onChange={(event) => setText(event.target.value)}
              maxLength={4000}
              rows={1}
              placeholder={blocked ? "Снимите блокировку, чтобы писать" : "Напишите сообщение…"}
              disabled={blocked || sending}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  void sendText();
                }
              }}
            />
            <button
              type="submit"
              className="btn btn-primary"
              disabled={blocked || sending || !text.trim()}
            >
              {sending ? "Отправляем…" : "Отправить"}
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
