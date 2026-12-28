from __future__ import annotations

from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zooffer.core.errors import (
    ConflictError,
    NotFoundError,
    ValidationAppError,
)
from zooffer.core.utils import utcnow
from zooffer.db.models import (
    Animal,
    Answer,
    Channel,
    ChannelPost,
    ConversationParticipant,
    Event,
    Listing,
    LostReport,
    Message,
    MessageReport,
    Organization,
    Place,
    Product,
    Question,
    Report,
    ServiceProfile,
    Shop,
    Story,
    StoryComment,
    User,
    VideoPost,
)
from zooffer.schemas.report import ReportCreateRequest, ReportView
from zooffer.services import content_review


async def _report_target(db: AsyncSession, reporter: User, payload: ReportCreateRequest) -> None:
    target = payload.target_public_id

    if payload.target_type == "listing":
        listing = await db.scalar(
            select(Listing).where(Listing.public_id == target, Listing.deleted_at.is_(None))
        )
        if listing is None:
            raise NotFoundError("Объявление не найдено", code="listing_not_found")
        if listing.owner_id == reporter.id:
            raise ValidationAppError(
                "Нельзя пожаловаться на собственное объявление", code="self_report"
            )
        return

    if payload.target_type == "animal":
        animal = await db.scalar(
            select(Animal).where(Animal.public_id == target, Animal.archived_at.is_(None))
        )
        if animal is None:
            raise NotFoundError("Животное не найдено", code="animal_not_found")
        if animal.owner_id == reporter.id:
            raise ValidationAppError(
                "Нельзя пожаловаться на собственное животное", code="self_report"
            )
        return

    if payload.target_type == "user":
        user = await db.scalar(select(User).where(User.public_id == target))
        if user is None:
            raise NotFoundError("Пользователь не найден", code="user_not_found")
        if user.id == reporter.id:
            raise ValidationAppError(
                "Нельзя пожаловаться на собственный профиль", code="self_report"
            )
        return

    if payload.target_type != "message":
        kind = payload.target_type
        public_models: dict[str, tuple[Any, str | None, set[str] | None]] = {
            "place": (Place, "reporter_id", {"approved"}),
            "organization": (Organization, "owner_id", {"approved"}),
            "service": (ServiceProfile, "user_id", {"approved"}),
            "shop": (Shop, "owner_id", {"approved"}),
            "product": (Product, None, {"published"}),
            "story": (Story, "author_id", {"published"}),
            "story_comment": (StoryComment, "author_id", None),
            "video": (VideoPost, "author_id", {"published"}),
            "event": (Event, "organizer_id", {"published"}),
            "question": (Question, "author_id", {"open", "closed"}),
            "answer": (Answer, "author_id", None),
            "channel": (Channel, "owner_id", {"active"}),
            "channel_post": (ChannelPost, "author_id", None),
            "lost": (LostReport, "reporter_id", {"searching", "found"}),
        }
        spec = public_models.get(kind)
        if spec is None:
            raise NotFoundError("Материал не найден", code="content_not_found")
        model, owner_attr, statuses = spec
        ident = model.id if kind in {"story_comment", "channel_post"} else model.public_id
        item = await db.scalar(select(model).where(ident == target))
        if item is None or (statuses is not None and item.status not in statuses):
            raise NotFoundError("Материал не найден", code="content_not_found")
        if kind == "product":
            shop = await db.get(Shop, item.shop_id)
            if shop is None or shop.status != "approved":
                raise NotFoundError("Материал не найден", code="content_not_found")
            owner_id = shop.owner_id
        else:
            assert owner_attr is not None
            owner_id = getattr(item, owner_attr)
        owner = await db.get(User, owner_id)
        if owner is None or owner.status != "active":
            raise NotFoundError("Материал не найден", code="content_not_found")
        if kind in content_review.TARGETS:
            await content_review.require_visible(db, kind, item)
        # Child content cannot be used to probe a hidden or draft parent.
        if kind in {"story_comment", "answer", "channel_post"}:
            parent_specs: dict[str, tuple[Any, Any, str, set[str]]] = {
                "story_comment": (
                    Story,
                    item.story_id if kind == "story_comment" else None,
                    "story",
                    {"published"},
                ),
                "answer": (
                    Question,
                    item.question_id if kind == "answer" else None,
                    "question",
                    {"open", "closed"},
                ),
                "channel_post": (
                    Channel,
                    item.channel_id if kind == "channel_post" else None,
                    "channel",
                    {"active"},
                ),
            }
            parent_model, parent_id, parent_kind, allowed = parent_specs[kind]
            parent = await db.get(parent_model, parent_id)
            if parent is None or parent.status not in allowed:
                raise NotFoundError("Материал не найден", code="content_not_found")
            await content_review.require_visible(db, parent_kind, parent)
        if owner_id == reporter.id:
            raise ValidationAppError(
                "Нельзя пожаловаться на собственный материал", code="self_report"
            )
        return

    message = await db.get(Message, target)
    if message is None or message.deleted_at is not None:
        raise NotFoundError("Сообщение не найдено", code="message_not_found")
    participant = await db.scalar(
        select(ConversationParticipant.user_id).where(
            ConversationParticipant.conversation_id == message.conversation_id,
            ConversationParticipant.user_id == reporter.id,
        )
    )
    if participant is None:
        # Do not reveal whether a conversation exists to non-participants.
        raise NotFoundError("Сообщение не найдено", code="message_not_found")
    if message.sender_id == reporter.id:
        raise ValidationAppError("Нельзя пожаловаться на собственное сообщение", code="self_report")
    duplicate = await db.scalar(
        select(MessageReport.id).where(
            MessageReport.message_id == message.id,
            MessageReport.reporter_id == reporter.id,
        )
    )
    if duplicate is not None:
        raise ConflictError("Жалоба на это сообщение уже отправлена", code="report_exists")


async def create_report(
    db: AsyncSession, reporter: User, payload: ReportCreateRequest
) -> ReportView:
    await db.scalar(select(User.id).where(User.id == reporter.id).with_for_update())
    await _report_target(db, reporter, payload)
    duplicate = await db.scalar(
        select(Report.id).where(
            Report.reporter_id == reporter.id,
            Report.target_type == payload.target_type,
            Report.target_public_id == str(payload.target_public_id),
            Report.status.in_(["open", "in_review"]),
        )
    )
    if duplicate is not None:
        raise ConflictError("Жалоба уже отправлена", code="report_exists")
    now = utcnow()
    if payload.target_type == "message":
        db.add(
            MessageReport(
                id=uuid4(),
                message_id=payload.target_public_id,
                reporter_id=reporter.id,
                reason=payload.reason,
                details=payload.details,
                status="open",
                created_at=now,
            )
        )
    report = Report(
        id=uuid4(),
        reporter_id=reporter.id,
        target_type=payload.target_type,
        target_public_id=str(payload.target_public_id),
        reason=payload.reason,
        details=payload.details,
        status="open",
        created_at=now,
    )
    db.add(report)
    await db.commit()
    return ReportView(
        id=report.id,
        target_type=report.target_type,
        reason=report.reason,
        status=report.status,
        created_at=report.created_at,
    )
