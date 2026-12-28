"""Central, MFA-protected manual review of user-generated publication."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from zooffer.config import settings
from zooffer.core.errors import NotFoundError, ValidationAppError
from zooffer.core.utils import find_contact_matches, utcnow
from zooffer.db.models import (
    Answer,
    Channel,
    ChannelPost,
    ContentReview,
    Event,
    LostReport,
    ModerationAction,
    Question,
    Story,
    StoryComment,
    User,
    VideoPost,
)

# Model, external id field, owner field, title field, text field.
TARGETS: dict[str, tuple[Any, str, str, str, str]] = {
    "story": (Story, "public_id", "author_id", "title", "body"),
    "story_comment": (StoryComment, "id", "author_id", "body", "body"),
    "video": (VideoPost, "public_id", "author_id", "caption", "caption"),
    "event": (Event, "public_id", "organizer_id", "title", "description"),
    "question": (Question, "public_id", "author_id", "title", "body"),
    "answer": (Answer, "public_id", "author_id", "body", "body"),
    "channel": (Channel, "public_id", "owner_id", "title", "description"),
    "channel_post": (ChannelPost, "id", "author_id", "body", "body"),
    "lost": (LostReport, "public_id", "reporter_id", "title", "description"),
}


def required() -> bool:
    return settings.is_production or settings.manual_content_review


def filter_approved(kind: str, identifier: Any) -> Any:
    """Use in every public selection, also check active owner."""
    model, _id, owner, _title, _body = TARGETS[kind]
    active = (
        select(User.id).where(User.id == getattr(model, owner), User.status == "active").exists()
    )
    if not required():
        return active
    reviewed = (
        select(ContentReview.target_public_id)
        .where(
            ContentReview.target_type == kind,
            ContentReview.target_public_id == identifier,
            ContentReview.status == "approved",
        )
        .exists()
    )
    return active & reviewed


async def queue(db: AsyncSession, kind: str, obj: Any) -> None:
    """Write in the same transaction as creation/edit; old approval is revoked."""
    _model, ident, owner, _title, _body = TARGETS[kind]
    now = utcnow()
    await db.execute(
        insert(ContentReview)
        .values(
            target_type=kind,
            target_public_id=getattr(obj, ident),
            owner_id=getattr(obj, owner),
            status="pending",
            reason="",
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=[ContentReview.target_type, ContentReview.target_public_id],
            set_={"status": "pending", "reason": "", "updated_at": now},
        )
    )


async def require_visible(db: AsyncSession, kind: str, obj: Any) -> Any:
    model, ident, _owner, _title, _body = TARGETS[kind]
    visible = await db.scalar(
        select(getattr(model, ident)).where(
            getattr(model, ident) == getattr(obj, ident),
            filter_approved(kind, getattr(model, ident)),
        )
    )
    if visible is None:
        raise NotFoundError("Материал не найден", code="content_not_found")
    return obj


async def _view(db: AsyncSession, review: ContentReview) -> dict[str, Any] | None:
    model, ident, _owner, title, body = TARGETS[review.target_type]
    obj = await db.scalar(select(model).where(getattr(model, ident) == review.target_public_id))
    if obj is None:
        return None
    return {
        "target_type": review.target_type,
        "target_public_id": str(review.target_public_id),
        "status": review.status,
        "title": str(getattr(obj, title) or "")[:180],
        "preview": str(getattr(obj, body) or "")[:2000],
        "reason": review.reason,
        "updated_at": review.updated_at.isoformat(),
    }


async def list_reviews(
    db: AsyncSession,
    status: str = "pending",
    limit: int = 100,
) -> list[dict[str, Any]]:
    reviews = (
        await db.scalars(
            select(ContentReview)
            .where(
                ContentReview.status == status,
            )
            .order_by(ContentReview.updated_at)
            .limit(limit)
        )
    ).all()
    items = []
    for review in reviews:
        item = await _view(db, review)
        if item is not None:
            items.append(item)
    return items


async def decide(
    db: AsyncSession,
    actor: User,
    kind: str,
    target: UUID,
    action: str,
    reason: str,
) -> dict[str, Any]:
    if kind not in TARGETS:
        raise NotFoundError("Материал не найден", code="content_not_found")
    review = await db.scalar(
        select(ContentReview)
        .where(
            ContentReview.target_type == kind,
            ContentReview.target_public_id == target,
        )
        .with_for_update()
    )
    if review is None:
        raise NotFoundError("Материал не найден", code="content_not_found")
    view = await _view(db, review)
    if view is None:
        raise NotFoundError("Материал не найден", code="content_not_found")
    owner = await db.get(User, review.owner_id)
    if action == "approve":
        if owner is None or owner.status != "active":
            raise ValidationAppError("Аккаунт владельца недоступен", code="owner_inactive")
        # Contact details are not permitted in public community records.
        model, ident, _, title, body = TARGETS[kind]
        source = await db.scalar(select(model).where(getattr(model, ident) == target))
        if source is None or find_contact_matches(
            str(getattr(source, title) or "") + " " + str(getattr(source, body) or "")
        ):
            raise ValidationAppError("Удалите контактные данные", code="moderation_contacts")
    review.status = "approved" if action == "approve" else "rejected"
    review.reason = reason
    review.updated_at = utcnow()
    db.add(
        ModerationAction(
            id=uuid4(),
            moderator_id=actor.id,
            target_type=kind,
            target_public_id=str(target),
            action=action,
            reason=reason,
        )
    )
    await db.commit()
    result = await _view(db, review)
    assert result is not None
    return result
