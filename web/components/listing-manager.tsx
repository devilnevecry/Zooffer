"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ArrowIcon, CloseIcon, EyeIcon, PlusIcon } from "./icons";
import { Modal } from "./modal";
import { publicPurposeEnabled } from "@/lib/release-policy";
import { StatusChip } from "./status-chip";
import { useToast } from "./toast-provider";
import { api, ClientApiError } from "@/lib/client";
import { formatDateTime, formatListingPrice } from "@/lib/format";
import type { OwnerListing } from "@/lib/types";

type Action = "publish" | "pause" | "renew" | "archive" | "sold";

const labels: Record<Action, string> = {
  publish: "Опубликовать",
  pause: "Снять с публикации",
  renew: "Продлить",
  archive: "В архив",
  sold: "Объявление завершено",
};

export function ListingManager({
  initial,
  basePath = "/account",
  listingPath = "/listing",
}: {
  initial: OwnerListing[];
  basePath?: string;
  listingPath?: string;
}) {
  const router = useRouter();
  const showToast = useToast();
  const [listings, setListings] = useState(initial);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [confirmation, setConfirmation] = useState<{
    listing: OwnerListing;
    action: "publish" | "renew";
  } | null>(null);
  const [consents, setConsents] = useState({
    confirm_adult: false,
    confirm_animal_welfare: false,
    confirm_photo_rights: false,
    confirm_no_prohibited: false,
    confirm_accuracy: false,
  });
  const [error, setError] = useState("");
  const checkLabels = {
    confirm_adult: "Мне исполнилось 18 лет.",
    confirm_animal_welfare:
      "Животное не передаётся для жестокого обращения, боёв или незаконной торговли.",
    confirm_photo_rights: "У меня есть право публиковать фотографии.",
    confirm_no_prohibited: "Животное не относится к запрещённым к обороту видам.",
    confirm_accuracy: "Данные актуальны, условия передачи не нарушают благополучие животного.",
  };
  const requestReview = (listing: OwnerListing, action: "publish" | "renew") => {
    if (busyId || !publicPurposeEnabled(listing.purpose)) return;
    setConsents({
      confirm_adult: false,
      confirm_animal_welfare: false,
      confirm_photo_rights: false,
      confirm_no_prohibited: false,
      confirm_accuracy: false,
    });
    setError("");
    setConfirmation({ listing, action });
  };

  const act = async (listing: OwnerListing, action: Action, confirmed = false) => {
    if (busyId) return;
    if (action === "publish" || action === "renew") {
      if (!confirmed) {
        requestReview(listing, action);
        return;
      }
      if (!publicPurposeEnabled(listing.purpose) || !Object.values(consents).every(Boolean)) return;
    }
    if (action === "archive" && !window.confirm("Убрать объявление в архив?")) return;
    if (
      action === "sold" &&
      !window.confirm("Отметить объявление как завершённое? Оно больше не будет публичным.")
    )
      return;
    setBusyId(listing.public_id);
    try {
      const updated = await api<OwnerListing>(`/api/v1/listings/${listing.public_id}/${action}`, {
        method: "POST",
        body: action === "publish" || action === "renew" ? consents : undefined,
      });
      setListings((items) =>
        items.map((item) => (item.public_id === updated.public_id ? updated : item)),
      );
      setConfirmation(null);
      showToast(
        action === "publish" || action === "renew"
          ? updated.status === "published"
            ? "Объявление опубликовано"
            : "Объявление отправлено на проверку"
          : labels[action],
      );
      router.refresh();
    } catch (err) {
      const message =
        err instanceof ClientApiError ? err.message : "Не удалось обновить объявление";
      if (action === "publish" || action === "renew") setError(message);
      else showToast(message, "error");
    } finally {
      setBusyId(null);
    }
  };

  if (!listings.length) {
    return (
      <div className="empty-state">
        <h2>Здесь появятся ваши объявления</h2>
        <p>
          Создайте анкету животного и расскажите, кого вы ищете. Черновик можно сохранить и
          вернуться к нему позже.
        </p>
        <Link href={`${basePath}/listings/new`} className="btn btn-primary">
          <PlusIcon /> Создать объявление
        </Link>
      </div>
    );
  }

  return (
    <div className="listing-manager">
      {listings.map((listing) => {
        const busy = busyId !== null;
        const publishable = publicPurposeEnabled(listing.purpose);
        return (
          <article className="manage-card" key={listing.public_id}>
            <div className="manage-main">
              <div className="manage-top">
                <StatusChip status={listing.status} />
                <span className="muted small">Обновлено {formatDateTime(listing.updated_at)}</span>
              </div>
              <h2>{listing.title}</h2>
              {!publishable && (
                <p className="notice warn">
                  Категория пока недоступна для публикации. Черновик можно сохранить или убрать в
                  архив.
                </p>
              )}
              <p className="manage-description">
                {listing.description
                  ? `${listing.description.slice(0, 160)}${listing.description.length > 160 ? "…" : ""}`
                  : "Описание пока не заполнено."}
              </p>
              <div className="manage-meta">
                <strong>
                  {formatListingPrice(listing.purpose, listing.price_kopecks, listing.negotiable)}
                </strong>
                {listing.published_at && (
                  <span>Опубликовано {formatDateTime(listing.published_at)}</span>
                )}
                {listing.expires_at && <span>До {formatDateTime(listing.expires_at)}</span>}
              </div>
              {listing.moderation_reason && (
                <div className="notice warn">
                  <strong>Проверка:</strong> {listing.moderation_reason}
                </div>
              )}
            </div>
            <div className="manage-actions">
              {listing.status === "published" && (
                <>
                  {publishable && (
                    <Link
                      href={`${listingPath}/${listing.slug}`}
                      className="btn btn-secondary btn-sm"
                    >
                      <EyeIcon width={16} height={16} /> Смотреть
                    </Link>
                  )}
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => void act(listing, "pause")}
                    disabled={busy}
                  >
                    Снять
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => void act(listing, "sold")}
                    disabled={busy}
                  >
                    Завершить
                  </button>
                </>
              )}
              {publishable &&
                (listing.status === "draft" ||
                  listing.status === "rejected" ||
                  listing.status === "pending_moderation") && (
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => void act(listing, "publish")}
                    disabled={busy}
                  >
                    {listing.status === "pending_moderation" ? "Отправить снова" : "Опубликовать"}
                  </button>
                )}
              {publishable && (listing.status === "paused" || listing.status === "expired") && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => void act(listing, "renew")}
                  disabled={busy}
                >
                  Продлить
                </button>
              )}
              <Link
                href={`${basePath}/listings/${listing.public_id}/edit`}
                className="btn btn-ghost btn-sm"
              >
                Редактировать <ArrowIcon width={15} height={15} />
              </Link>
              {listing.status !== "archived" && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm manage-archive"
                  onClick={() => void act(listing, "archive")}
                  disabled={busy}
                  aria-label="Убрать в архив"
                >
                  <CloseIcon width={15} height={15} />
                </button>
              )}
            </div>
          </article>
        );
      })}
      <Modal
        open={Boolean(confirmation)}
        onClose={() => {
          if (!busyId) setConfirmation(null);
        }}
        title={confirmation?.action === "renew" ? "Продлить объявление" : "Отправить на проверку"}
      >
        {confirmation && (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void act(confirmation.listing, confirmation.action, true);
            }}
          >
            <p className="modal-lead">
              Подтвердите актуальность объявления «{confirmation.listing.title}». Все пункты
              обязательны. Объявление пройдёт проверку перед публикацией.
            </p>
            <div className="publish-checks">
              {(Object.keys(checkLabels) as (keyof typeof checkLabels)[]).map((name) => (
                <label className="check" key={name}>
                  <input
                    type="checkbox"
                    required
                    checked={consents[name]}
                    onChange={(event) =>
                      setConsents((current) => ({ ...current, [name]: event.target.checked }))
                    }
                    disabled={Boolean(busyId)}
                  />
                  {checkLabels[name]}
                </label>
              ))}
            </div>
            {error && (
              <p className="form-error" role="alert">
                {error}
              </p>
            )}
            <div className="btn-row">
              <button
                type="submit"
                className="btn btn-primary"
                disabled={Boolean(busyId) || !Object.values(consents).every(Boolean)}
              >
                {busyId ? "Отправляем…" : "Отправить на проверку"}
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                disabled={Boolean(busyId)}
                onClick={() => setConfirmation(null)}
              >
                Отмена
              </button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
