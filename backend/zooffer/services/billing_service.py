from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from zooffer.config import settings
from zooffer.core.enums import Entitlement
from zooffer.core.errors import NotFoundError, ValidationAppError
from zooffer.core.utils import utcnow
from zooffer.db.models import (
    AuditLog,
    AuthIdentity,
    EntitlementGrant,
    PaymentEvent,
    PaymentOrder,
    Plan,
    Refund,
    Subscription,
    User,
)
from zooffer.schemas.account import SubscriptionView
from zooffer.schemas.billing import (
    AdminPaymentDetailView,
    AdminPaymentEventView,
    BillingOrderView,
    StarsInvoiceView,
)
from zooffer.services import notification_service, quota_service
from zooffer.services.entitlements import get_entitlements
from zooffer.services.payments import (
    FakePaymentProvider,
    PaymentProviderNotConfigured,
    TelegramStarsProvider,
    VerifiedEvent,
    get_payment_provider,
)

logger = logging.getLogger("zooffer.billing")

ORDER_TTL_MINUTES = 30
REUSE_ORDER_MINUTES = 15
MAX_EVENT_ID_CHARS = 255


def _event_id(value: str) -> str:
    """Keep provider event ids within the column limit without losing uniqueness."""
    if len(value) <= MAX_EVENT_ID_CHARS:
        return value
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
    return f"{value[: MAX_EVENT_ID_CHARS - 17]}:{digest}"


def payment_mode() -> str:
    if settings.payment_provider == "yookassa":
        return (
            "live" if settings.yookassa_shop_id and settings.yookassa_secret_key else "unavailable"
        )
    if settings.payment_provider == "robokassa":
        return (
            "live"
            if settings.robokassa_merchant_login
            and settings.robokassa_password1
            and settings.robokassa_password2
            else "unavailable"
        )
    if settings.payment_provider == "telegram_stars":
        return "stars" if settings.stars_enabled else "unavailable"
    if settings.payment_provider == "crypto":
        return (
            "crypto"
            if settings.crypto_payment_enabled and settings.crypto_payment_wallet_address
            else "unavailable"
        )
    if settings.payment_provider == "fake" and settings.environment in {"dev", "test"}:
        return "demo"
    return "unavailable"


def payments_available() -> bool:
    return payment_mode() != "unavailable"


def payments_demo() -> bool:
    return payment_mode() == "demo"


def stars_payments_available() -> bool:
    return settings.stars_enabled and payment_mode() in {"stars", "live", "demo"}


@dataclass(frozen=True)
class PurchaseTerms:
    """Effective charge for an order, including a pro-rated upgrade credit."""

    amount_kopecks: int
    stars_amount: int | None
    credit_kopecks: int
    credit_stars: int
    remaining_seconds: int
    from_plan_code: str | None
    upgraded: bool
    months: int = 1
    plan_days: int = 30

    def metadata(self) -> dict[str, Any]:
        return {
            "months": self.months,
            "period_days": self.plan_days,
            "upgrade_from_plan": self.from_plan_code or "",
            "upgrade_remaining_seconds": self.remaining_seconds if self.upgraded else 0,
            "upgrade_credit_kopecks": self.credit_kopecks,
            "upgrade_credit_stars": self.credit_stars,
        }


async def _purchase_terms(
    db: AsyncSession, user: User, plan: Plan, *, months: int = 1
) -> PurchaseTerms:
    """Calculate the price of ``plan`` for ``user``.

    When an active subscriber upgrades to a strictly more expensive plan, the
    unused time on the old plan is converted at the old plan's daily rate and
    subtracted from the new price. Abuse guards: only active subscriptions, only
    real upgrades, leftover time capped at one full old period, and at least one
    billing unit must always be charged.
    """
    now = utcnow()
    base_kopecks = plan.price_kopecks * months
    base_stars = (plan.stars_amount or 0) * months or None
    plan_days = plan.period_days * months
    row = (
        await db.execute(
            select(Subscription, Plan)
            .join(Plan, Plan.id == Subscription.plan_id)
            .where(
                Subscription.user_id == user.id,
                Subscription.status.in_(["active", "past_due"]),
                Subscription.current_period_end.is_not(None),
                Subscription.current_period_end > now,
            )
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
    ).first()
    if row is None:
        return PurchaseTerms(base_kopecks, base_stars, 0, 0, 0, None, False, months, plan_days)
    subscription, old_plan = row
    if old_plan.id == plan.id or old_plan.period_days <= 0:
        return PurchaseTerms(base_kopecks, base_stars, 0, 0, 0, None, False, months, plan_days)
    old_rate_kopecks = old_plan.price_kopecks / old_plan.period_days
    new_rate_kopecks = base_kopecks / plan_days
    old_rate_stars = (old_plan.stars_amount or 0) / old_plan.period_days
    new_rate_stars = (base_stars or 0) / plan_days
    if new_rate_kopecks <= old_rate_kopecks and new_rate_stars <= old_rate_stars:
        return PurchaseTerms(
            base_kopecks, base_stars, 0, 0, 0, old_plan.code, False, months, plan_days
        )
    old_total_days = (
        (subscription.current_period_end - subscription.current_period_start).days
        if subscription.current_period_start is not None
        else old_plan.period_days
    )
    remaining_seconds = min(
        max(0, int((subscription.current_period_end - now).total_seconds())),
        max(old_plan.period_days, old_total_days) * 86400,
    )
    days = remaining_seconds / 86400
    credit_kopecks = min(round(days * old_rate_kopecks), max(0, base_kopecks - 1))
    credit_stars = min(round(days * old_rate_stars), max(0, (base_stars or 0) - 1))
    return PurchaseTerms(
        amount_kopecks=base_kopecks - credit_kopecks,
        stars_amount=(base_stars - credit_stars) if base_stars else None,
        credit_kopecks=credit_kopecks,
        credit_stars=credit_stars,
        remaining_seconds=remaining_seconds,
        from_plan_code=old_plan.code,
        upgraded=True,
        months=months,
        plan_days=plan_days,
    )


async def purchase_preview(
    db: AsyncSession, user: User, plan_code: str, *, months: int = 1, allow_renew: bool = False
) -> dict[str, Any]:
    """What the user actually gets: price, credit, term and eligibility."""
    plan = await _plan(db, plan_code)
    terms = await _purchase_terms(db, user, plan, months=months)
    now = utcnow()
    row = (
        await db.execute(
            select(Subscription, Plan)
            .join(Plan, Plan.id == Subscription.plan_id)
            .where(
                Subscription.user_id == user.id,
                Subscription.status.in_(["active", "past_due"]),
                Subscription.current_period_end.is_not(None),
                Subscription.current_period_end > now,
            )
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
    ).first()
    can_buy = True
    reason = ""
    renewal = False
    current_name: str | None = None
    if row is not None:
        _subscription, old_plan = row
        current_name = old_plan.name
        new_rate = (plan.price_kopecks or 0) / plan.period_days
        old_rate = (old_plan.price_kopecks or 0) / old_plan.period_days
        if (
            settings.stars_enabled
            and settings.payment_provider == "telegram_stars"
            and _subscription.provider != "telegram_stars"
        ):
            can_buy = False
            reason = "Дождитесь окончания ранее оплаченной подписки перед переходом на Stars."
        elif old_plan.id == plan.id:
            renewal = allow_renew
            can_buy = allow_renew
            reason = (
                "Продление текущего тарифа"
                if allow_renew
                else "У вас уже этот тариф — продлить можно в разделе «Подписка»."
            )
        elif settings.stars_enabled and settings.payment_provider == "telegram_stars":
            can_buy = False
            reason = "Новый тариф можно выбрать после окончания оплаченного периода."
        elif new_rate <= old_rate:
            can_buy = False
            reason = f"У вас уже «{old_plan.name}» — этот тариф слабее."
    unused_days = -(-terms.remaining_seconds // 86400) if terms.upgraded else 0
    return {
        "can_buy": can_buy,
        "reason": reason,
        "current_plan": current_name,
        "plan_name": plan.name,
        "description": plan.description,
        "entitlements": list(plan.entitlements or []),
        "months": months,
        "plan_days": terms.plan_days,
        "unused_days": int(unused_days),
        "total_days": terms.plan_days + int(unused_days),
        "base_stars": (plan.stars_amount or 0) * months,
        "charge_stars": terms.stars_amount or 0,
        "credit_stars": terms.credit_stars,
        "upgrade": terms.upgraded,
        "renewal": renewal,
    }


async def _lock_billing_user(db: AsyncSession, user_id: UUID) -> None:
    """Serialize creation and Stars settlement for the same account."""
    await db.scalar(select(User.id).where(User.id == user_id).with_for_update())


async def _stars_payer(db: AsyncSession, user_id: UUID) -> str:
    identities = (
        await db.scalars(
            select(AuthIdentity.provider_user_id).where(
                AuthIdentity.user_id == user_id, AuthIdentity.provider == "telegram"
            )
        )
    ).all()
    if len(identities) != 1 or not identities[0].isascii() or not identities[0].isdigit():
        raise ValidationAppError(
            "Привяжите один аккаунт Telegram перед оплатой.", code="stars_identity_required"
        )
    return identities[0]


async def _expire_pending_orders(db: AsyncSession, user_id: UUID, now: datetime) -> None:
    """Only one open order per user: prevents double-crediting an upgrade."""
    rows = (
        await db.scalars(
            select(PaymentOrder).where(
                PaymentOrder.user_id == user_id,
                PaymentOrder.status.in_(["created", "pending"]),
            )
        )
    ).all()
    for row in rows:
        if (
            row.provider == "telegram_stars"
            and (row.raw_metadata or {}).get("precheckout_id")
            and (row.expires_at is None or row.expires_at > now)
        ):
            raise ValidationAppError(
                "Дождитесь завершения текущей оплаты в Telegram.",
                code="stars_checkout_in_progress",
            )
        row.status = "canceled"
        row.expires_at = now


def _plan_query():  # type: ignore[no-untyped-def]
    return select(Plan).where(Plan.is_active.is_(True))


async def _plan(db: AsyncSession, plan_code: str) -> Plan:
    plan = await db.scalar(_plan_query().where(Plan.code == plan_code))
    if plan is None:
        raise NotFoundError("Тариф не найден", code="plan_not_found")
    return plan


def _return_url(order_id: UUID) -> str:
    base = settings.app_base_url.rstrip("/")
    if settings.payment_provider == "yookassa" and settings.yookassa_return_url:
        return settings.yookassa_return_url
    return f"{base}/account/subscription/checkout?order={order_id}"


async def create_order(
    db: AsyncSession, user: User, plan_code: str, *, months: int = 1
) -> BillingOrderView:
    if not payments_available():
        raise ValidationAppError(
            "Онлайн-оплата пока недоступна. Попробуйте позже или напишите в поддержку.",
            code="payments_unavailable",
        )
    if settings.payment_provider == "telegram_stars":
        raise ValidationAppError(
            "Подписка оформляется в Telegram: откройте бота или Mini App.",
            code="use_telegram",
        )
    plan = await _plan(db, plan_code)
    if plan.price_kopecks <= 0:
        raise ValidationAppError("Этот тариф не требует оплаты", code="free_plan_not_purchasable")
    if settings.is_production and plan.is_placeholder_price:
        raise ValidationAppError(
            "Цена тарифа ещё не утверждена. Оплата временно недоступна.",
            code="placeholder_price",
        )
    await _lock_billing_user(db, user.id)
    now = utcnow()
    recent = await db.scalar(
        select(PaymentOrder)
        .where(
            PaymentOrder.user_id == user.id,
            PaymentOrder.plan_id == plan.id,
            PaymentOrder.provider == settings.payment_provider,
            PaymentOrder.status.in_(["created", "pending"]),
            PaymentOrder.created_at >= now - timedelta(minutes=REUSE_ORDER_MINUTES),
            PaymentOrder.confirmation_url.is_not(None),
            func.coalesce(PaymentOrder.raw_metadata["months"].astext, "1") == str(months),
        )
        .order_by(PaymentOrder.created_at.desc())
        .limit(1)
    )
    if recent is not None:
        return await order_view(db, recent)
    terms = await _purchase_terms(db, user, plan, months=months)
    await _expire_pending_orders(db, user.id, now)
    provider = get_payment_provider()
    order_id = uuid4()
    provider_payment_id = ""
    confirmation_url: str | None = None
    status = "created"
    raw: dict[str, Any] | None = None
    try:
        intent = await provider.create_payment(
            order_id=order_id,
            amount_kopecks=terms.amount_kopecks,
            currency=plan.currency,
            description=f"Zooffer: {plan.name}",
            return_url=_return_url(order_id),
            idempotency_key=str(order_id),
            metadata={"plan_code": plan.code, "user_public_id": str(user.public_id)},
        )
        provider_payment_id = intent.provider_payment_id
        confirmation_url = intent.confirmation_url
        status = "pending" if intent.status in {"pending", "created"} else intent.status
        raw = intent.raw
    except PaymentProviderNotConfigured as exc:
        logger.warning("payment_provider_not_configured", exc_info=exc)
        raise ValidationAppError(
            "Онлайн-оплата пока недоступна. Попробуйте позже.",
            code="payments_unavailable",
        ) from exc
    except Exception as exc:  # provider errors are logged without payload details
        logger.exception("payment_create_failed")
        raise ValidationAppError(
            "Не удалось создать платёж. Попробуйте ещё раз позже.",
            code="payment_create_failed",
        ) from exc

    order = PaymentOrder(
        id=order_id,
        user_id=user.id,
        plan_id=plan.id,
        provider=provider.name,
        provider_payment_id=provider_payment_id,
        idempotency_key=str(order_id),
        amount_kopecks=terms.amount_kopecks,
        currency=plan.currency,
        stars_amount=terms.stars_amount,
        status=status,
        confirmation_url=confirmation_url,
        expires_at=now + timedelta(minutes=ORDER_TTL_MINUTES),
        raw_metadata={**(raw or {}), "plan_code": plan.code, **terms.metadata()},
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return await order_view(db, order)


def stars_invoice_payload(order: PaymentOrder) -> str:
    return f"stars:{order.id}"


async def _stars_plan(db: AsyncSession, plan_code: str) -> Plan:
    plan = await _plan(db, plan_code)
    if plan.price_kopecks <= 0:
        raise ValidationAppError("Этот тариф не требует оплаты", code="free_plan_not_purchasable")
    if not plan.stars_amount or plan.stars_amount <= 0:
        raise ValidationAppError(
            "Для тарифа не задана цена в Telegram Stars. Напишите в поддержку.",
            code="stars_price_missing",
        )
    if settings.is_production and plan.is_placeholder_price:
        raise ValidationAppError(
            "Цена тарифа ещё не утверждена. Оплата временно недоступна.",
            code="placeholder_price",
        )
    if not settings.stars_enabled:
        raise ValidationAppError(
            "Оплата в Telegram Stars пока недоступна.", code="stars_unavailable"
        )
    return plan


async def prepare_stars_order(
    db: AsyncSession, user: User, plan_code: str, *, months: int = 1
) -> tuple[PaymentOrder, Plan]:
    """Create (or reuse) a pending Stars order. The invoice is sent separately.

    The bot sends the invoice with ``sendInvoice`` and the Mini App asks the backend
    for a ``createInvoiceLink`` URL. Both share this order so activation is
    idempotent and tied to one ``telegram_payment_charge_id``.
    """
    if not 1 <= months <= 12:
        raise ValidationAppError("Некорректный срок подписки", code="invalid_months")
    plan = await _stars_plan(db, plan_code)
    await _lock_billing_user(db, user.id)
    payer = await _stars_payer(db, user.id)
    now = utcnow()
    recent = await db.scalar(
        select(PaymentOrder)
        .where(
            PaymentOrder.user_id == user.id,
            PaymentOrder.plan_id == plan.id,
            PaymentOrder.provider == "telegram_stars",
            PaymentOrder.status.in_(["created", "pending"]),
            PaymentOrder.created_at >= now - timedelta(minutes=REUSE_ORDER_MINUTES),
            PaymentOrder.expires_at.is_(None) | (PaymentOrder.expires_at > now),
            func.coalesce(PaymentOrder.raw_metadata["months"].astext, "1") == str(months),
        )
        .order_by(PaymentOrder.created_at.desc())
        .limit(1)
    )
    if recent is not None and (recent.raw_metadata or {}).get("telegram_payer_id") == payer:
        await db.commit()
        return recent, plan
    active = await db.scalar(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.status.in_(["active", "past_due"]),
            Subscription.current_period_end > now,
        )
    )
    if active is not None and active.provider != "telegram_stars":
        raise ValidationAppError(
            "Дождитесь окончания ранее оплаченной подписки перед переходом на Stars.",
            code="stars_legacy_period_active",
        )
    if active is not None and active.plan_id != plan.id:
        raise ValidationAppError(
            "Новый тариф можно выбрать после окончания оплаченного периода.",
            code="stars_plan_change_after_expiry",
        )
    terms = await _purchase_terms(db, user, plan, months=months)
    await _expire_pending_orders(db, user.id, now)
    order = PaymentOrder(
        id=uuid4(),
        user_id=user.id,
        plan_id=plan.id,
        provider="telegram_stars",
        provider_payment_id=None,
        idempotency_key=f"stars:{uuid4()}",
        amount_kopecks=terms.stars_amount,
        currency="XTR",
        stars_amount=terms.stars_amount,
        status="pending",
        expires_at=now + timedelta(minutes=ORDER_TTL_MINUTES),
        raw_metadata={"plan_code": plan.code, "telegram_payer_id": payer, **terms.metadata()},
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return order, plan


async def prepare_crypto_order(
    db: AsyncSession, user: User, plan_code: str, *, months: int = 1
) -> tuple[PaymentOrder, Plan]:
    """Create (or reuse) a pending crypto wallet payment order.

    Additional purchase path next to Telegram Stars. The payer transfers crypto
    to the configured wallet address; an operator confirms the payment off-chain.
    """
    if settings.is_production:
        raise NotFoundError("Платёжный метод недоступен", code="payment_provider_unavailable")
    plan = await _plan(db, plan_code)
    if plan.price_kopecks <= 0:
        raise ValidationAppError("Этот тариф не требует оплаты", code="free_plan_not_purchasable")
    if settings.is_production and plan.is_placeholder_price:
        raise ValidationAppError(
            "Цена тарифа ещё не утверждена. Оплата временно недоступна.",
            code="placeholder_price",
        )
    await _lock_billing_user(db, user.id)
    now = utcnow()
    recent = await db.scalar(
        select(PaymentOrder)
        .where(
            PaymentOrder.user_id == user.id,
            PaymentOrder.plan_id == plan.id,
            PaymentOrder.provider == "crypto",
            PaymentOrder.status.in_(["created", "pending"]),
            PaymentOrder.created_at >= now - timedelta(minutes=REUSE_ORDER_MINUTES),
            PaymentOrder.expires_at.is_(None) | (PaymentOrder.expires_at > now),
            func.coalesce(PaymentOrder.raw_metadata["months"].astext, "1") == str(months),
        )
        .order_by(PaymentOrder.created_at.desc())
        .limit(1)
    )
    if recent is not None:
        return recent, plan
    terms = await _purchase_terms(db, user, plan, months=months)
    await _expire_pending_orders(db, user.id, now)
    provider = get_payment_provider("crypto")
    order_id = uuid4()
    intent = await provider.create_payment(
        order_id=order_id,
        amount_kopecks=terms.amount_kopecks,
        currency=plan.currency,
        description=f"Zooffer: {plan.name}",
        return_url=_return_url(order_id),
        idempotency_key=f"crypto:{uuid4()}",
        metadata={"plan_code": plan.code, "user_public_id": str(user.public_id)},
    )
    order = PaymentOrder(
        id=order_id,
        user_id=user.id,
        plan_id=plan.id,
        provider="crypto",
        provider_payment_id=intent.provider_payment_id,
        idempotency_key=f"crypto:{uuid4()}",
        amount_kopecks=terms.amount_kopecks,
        currency=plan.currency,
        stars_amount=terms.stars_amount,
        status=intent.status,
        confirmation_url=intent.confirmation_url,
        expires_at=now + timedelta(minutes=ORDER_TTL_MINUTES),
        raw_metadata={**(intent.raw or {}), "plan_code": plan.code, **terms.metadata()},
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return order, plan


async def create_stars_invoice(
    db: AsyncSession, user: User, plan_code: str, *, months: int = 1
) -> StarsInvoiceView:
    order, plan = await prepare_stars_order(db, user, plan_code, months=months)
    if order.confirmation_url:
        return StarsInvoiceView(
            public_id=order.id,
            plan_code=plan.code,
            stars_amount=order.stars_amount or 0,
            invoice_url=order.confirmation_url,
            expires_at=order.expires_at,
        )
    provider = get_payment_provider("telegram_stars")
    if not isinstance(provider, TelegramStarsProvider):
        raise ValidationAppError(
            "Оплата в Telegram Stars пока недоступна.", code="stars_unavailable"
        )
    try:
        invoice_url = await provider.create_invoice_link(
            title=f"Zooffer {plan.name}",
            description=plan.description,
            payload=stars_invoice_payload(order),
            stars_amount=order.stars_amount or 0,
        )
    except PaymentProviderNotConfigured as exc:
        raise ValidationAppError(
            "Оплата в Telegram Stars пока недоступна.", code="stars_unavailable"
        ) from exc
    order.confirmation_url = invoice_url[:500]
    await db.commit()
    await db.refresh(order)
    return StarsInvoiceView(
        public_id=order.id,
        plan_code=plan.code,
        stars_amount=order.stars_amount or 0,
        invoice_url=invoice_url,
        expires_at=order.expires_at,
    )


def parse_stars_payload(payload: str) -> UUID | None:
    value = (payload or "").strip()
    if not value.startswith("stars:"):
        return None
    try:
        return UUID(value.split(":", 1)[1])
    except (ValueError, IndexError):
        return None


async def _lock_stars_order(db: AsyncSession, payload: str) -> PaymentOrder:
    order_id = parse_stars_payload(payload)
    if order_id is None:
        raise ValidationAppError("Некорректный счёт", code="stars_invalid_payload")
    owner_id = await db.scalar(select(PaymentOrder.user_id).where(PaymentOrder.id == order_id))
    if owner_id is None:
        raise ValidationAppError("Счёт не найден", code="stars_order_not_found")
    await _lock_billing_user(db, owner_id)
    order = await db.scalar(
        select(PaymentOrder)
        .where(PaymentOrder.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None or order.provider != "telegram_stars":
        raise ValidationAppError("Счёт не найден", code="stars_order_not_found")
    return order


async def _validate_stars_identity(
    db: AsyncSession, order: PaymentOrder, telegram_user_id: int | str
) -> str:
    payer = await _stars_payer(db, order.user_id)
    snapshot = (order.raw_metadata or {}).get("telegram_payer_id", payer)
    if payer != str(telegram_user_id) or snapshot != payer:
        raise ValidationAppError("Счёт принадлежит другому аккаунту", code="stars_wrong_payer")
    return payer


async def validate_stars_precheckout(
    db: AsyncSession,
    *,
    payload: str,
    total_amount: int,
    telegram_user_id: int | str,
    query_id: str,
    currency: str = "XTR",
) -> PaymentOrder:
    """Reserve a single checkout for the authenticated invoice owner before charging."""
    if not settings.stars_enabled:
        raise ValidationAppError("Оплата временно недоступна", code="stars_unavailable")
    order = await _lock_stars_order(db, payload)
    payer = await _validate_stars_identity(db, order, telegram_user_id)
    if currency != "XTR" or order.currency != "XTR":
        raise ValidationAppError("Неверная валюта платежа", code="stars_currency_mismatch")
    if order.status not in {"created", "pending"}:
        raise ValidationAppError("Счёт уже оплачен или отменён", code="stars_order_closed")
    if order.expires_at is not None and order.expires_at < utcnow():
        raise ValidationAppError("Счёт истёк. Создайте новый.", code="stars_order_expired")
    if order.stars_amount is None or total_amount != order.stars_amount or total_amount <= 0:
        raise ValidationAppError("Сумма счёта не совпадает", code="stars_amount_mismatch")
    if not query_id or len(query_id) > 255:
        raise ValidationAppError("Некорректный запрос", code="stars_invalid_checkout")
    metadata = dict(order.raw_metadata or {})
    if metadata.get("precheckout_id") not in {None, query_id}:
        raise ValidationAppError("Оплата уже начата", code="stars_checkout_in_progress")
    order.raw_metadata = {**metadata, "telegram_payer_id": payer, "precheckout_id": query_id}
    await db.commit()
    return order


async def confirm_stars_payment(
    db: AsyncSession,
    *,
    payload: str,
    charge_id: str,
    telegram_user_id: int | str,
    total_amount: int,
    currency: str = "XTR",
) -> PaymentOrder:
    """Idempotently activate a subscription after ``successful_payment``."""
    order = await _lock_stars_order(db, payload)
    await _validate_stars_identity(db, order, telegram_user_id)
    if currency != "XTR" or order.currency != "XTR":
        raise ValidationAppError("Неверная валюта платежа", code="stars_currency_mismatch")
    if order.stars_amount is None or total_amount != order.stars_amount or total_amount <= 0:
        raise ValidationAppError("Сумма платежа не совпадает", code="stars_amount_mismatch")
    if not charge_id or len(charge_id) > 255:
        raise ValidationAppError("Некорректный идентификатор платежа", code="stars_invalid_charge")
    await _lock_stars_charge(db, charge_id)
    refund_review = await db.scalar(
        select(PaymentEvent)
        .where(
            PaymentEvent.provider == "telegram_stars",
            PaymentEvent.provider_event_id == _review_refund_id(charge_id),
        )
        .execution_options(populate_existing=True)
    )
    if refund_review is not None and (refund_review.payload or {}).get("refund_state") in {
        "pending",
        "succeeded",
    }:
        raise ValidationAppError("Платёж уже передан на возврат", code="stars_refund_in_progress")
    if order.status == "paid":
        if order.provider_payment_id == charge_id:
            await db.commit()
            return order
        raise ValidationAppError("Счёт уже оплачен другим платежом", code="stars_already_paid")
    if order.status not in {"created", "pending"}:
        raise ValidationAppError("Счёт уже нельзя оплатить", code="stars_order_closed")
    # A valid successful_payment is authoritative even if delivered after expiry.
    # Older orders created before this release may not have precheckout metadata.
    if (order.raw_metadata or {}).get("telegram_payer_id") and not (
        (order.raw_metadata or {}).get("precheckout_id")
    ):
        raise ValidationAppError("Оплата не была подтверждена", code="stars_checkout_missing")
    other = await db.scalar(
        select(PaymentOrder.id).where(PaymentOrder.provider_payment_id == charge_id)
    )
    if other is not None and other != order.id:
        raise ValidationAppError("Платёж уже использован", code="stars_charge_reused")
    plan = await db.get(Plan, order.plan_id)
    if plan is None:
        raise ValidationAppError("Тариф не найден", code="plan_not_found")
    now = utcnow()
    event = VerifiedEvent(
        provider_event_id=f"telegram_stars:{charge_id}",
        event_type="payment.succeeded",
        provider_payment_id=charge_id,
        status="succeeded",
        order_id=order.id,
        amount_kopecks=order.amount_kopecks,
        currency="XTR",
        payload={
            "telegram_payment_charge_id": charge_id,
            "telegram_user_id": int(telegram_user_id),
            "total_amount": total_amount,
            "currency": currency,
        },
        signature_valid=True,
    )
    event_id = await _record_event(
        db, provider="telegram_stars", event=event, order_id=order.id, signature_valid=True
    )
    if event_id is None:
        raise ValidationAppError("Платёж уже использован", code="stars_charge_reused")
    order.provider_payment_id = charge_id
    order.status = "paid"
    order.paid_at = now
    order.raw_metadata = {
        **(order.raw_metadata or {}),
        "telegram_payment_charge_id": charge_id,
        "telegram_user_id": int(telegram_user_id),
    }
    subscription = await _activate_subscription(db, order=order, plan=plan, event=event)
    order.raw_metadata = {
        **(order.raw_metadata or {}),
        "grant_period_end": subscription.current_period_end.isoformat()
        if subscription.current_period_end
        else None,
    }
    await db.flush()
    await db.execute(
        update(PaymentEvent).where(PaymentEvent.id == event_id).values(processed_at=now)
    )
    db.add(
        AuditLog(
            id=uuid4(),
            actor_id=None,
            actor_role="system",
            action="payment.paid",
            object_type="payment_order",
            object_id=str(order.id),
            metadata_json={
                "provider": "telegram_stars",
                "stars_amount": order.stars_amount,
                "charge_id": charge_id,
            },
        )
    )
    await db.commit()
    await db.refresh(order)
    return order


async def record_stars_receipt_for_review(
    db: AsyncSession,
    *,
    payload: str,
    charge_id: str,
    telegram_user_id: int,
    total_amount: int,
    currency: str,
    reason: str,
) -> None:
    """Record an authentic but rejected receipt so a paid customer is not forgotten."""
    order_id = parse_stars_payload(payload)
    if order_id is not None and await db.get(PaymentOrder, order_id) is None:
        order_id = None
    event = VerifiedEvent(
        provider_event_id=(
            f"telegram_stars:refund-review:{charge_id}"
            if reason.startswith("refund:")
            else f"telegram_stars:review:{charge_id}"
        ),
        event_type="payment.review_required",
        provider_payment_id=charge_id,
        status="review_required",
        order_id=order_id,
        amount_kopecks=total_amount,
        currency=currency,
        payload={
            "telegram_payment_charge_id": charge_id,
            "telegram_user_id": telegram_user_id,
            "total_amount": total_amount,
            "currency": currency,
            "reason": reason[:100],
        },
        signature_valid=True,
    )
    event_id = await _record_event(
        db, provider="telegram_stars", event=event, order_id=order_id, signature_valid=True
    )
    if event_id is not None:
        await _mark_event_error(db, event_id, reason)
    await db.commit()


def _review_refund_id(charge: str) -> str:
    return _event_id(f"telegram_stars:review:{charge}")


async def _lock_stars_charge(db: AsyncSession, charge: str) -> None:
    # Serialize settlement with operator unmatched-refund requests. Hash collision
    # can only serialize unrelated work; the actual charge is always validated separately.
    key = int.from_bytes(hashlib.sha256(charge.encode("utf-8")).digest()[:8], "big", signed=True)
    await db.scalar(select(func.pg_advisory_xact_lock(key)))


async def _review_order(db: AsyncSession, charge: str) -> PaymentOrder | None:
    if not charge:
        return None
    return await db.scalar(
        select(PaymentOrder).where(
            PaymentOrder.provider == "telegram_stars",
            PaymentOrder.provider_payment_id == charge,
            PaymentOrder.status.in_(["paid", "refunded"]),
        )
    )


async def _review_row(db: AsyncSession, event_id: UUID) -> PaymentEvent:
    event = await db.scalar(
        select(PaymentEvent)
        .where(
            PaymentEvent.id == event_id,
            PaymentEvent.provider == "telegram_stars",
            PaymentEvent.event_type == "payment.review_required",
            PaymentEvent.signature_valid.is_(True),
        )
        .with_for_update()
    )
    if event is None:
        raise NotFoundError("Событие не найдено", code="stars_review_not_found")
    return event


async def _stars_review_view(db: AsyncSession, event: PaymentEvent) -> dict[str, Any]:
    data = event.payload or {}
    charge = str(data.get("telegram_payment_charge_id") or "")
    reason = str(data.get("reason") or event.error or "")
    currency = str(data.get("currency") or "")
    amount = int(data.get("total_amount") or 0)
    payer = int(data.get("telegram_user_id") or 0)
    state = str(data.get("refund_state") or "not_requested")
    known = await _review_order(db, charge)
    # Never refund a normal settled charge through the unmatched-receipt path.
    refundable = bool(
        event.error is not None
        and state == "not_requested"
        and known is None
        and not reason.startswith("refund:")
        and currency == "XTR"
        and amount > 0
        and payer > 0
        and charge
        and len(charge) <= 255
    )
    return {
        "event_id": str(event.id),
        "order_id": str(event.order_id) if event.order_id else None,
        "charge_id": charge,
        "currency": currency,
        "total_amount": amount,
        "reason": reason,
        "refund_state": state,
        "can_refund": refundable,
        "can_resolve": bool(
            event.error is not None and state == "not_requested" and known is not None
        ),
        "created_at": event.created_at.isoformat(),
    }


async def stars_reviews(
    db: AsyncSession,
    *,
    status: str,
    limit: int,
) -> list[dict[str, Any]]:
    filters = [
        PaymentEvent.provider == "telegram_stars",
        PaymentEvent.event_type == "payment.review_required",
        PaymentEvent.signature_valid.is_(True),
        PaymentEvent.error.is_not(None) if status == "open" else PaymentEvent.error.is_(None),
    ]
    events = (
        await db.scalars(
            select(PaymentEvent)
            .where(*filters)
            .order_by(PaymentEvent.created_at.desc())
            .limit(limit)
        )
    ).all()
    return [await _stars_review_view(db, event) for event in events]


async def _lock_review_by_charge(db: AsyncSession, event_id: UUID) -> PaymentEvent:
    initial = await db.get(PaymentEvent, event_id)
    if initial is None or initial.provider != "telegram_stars":
        raise NotFoundError("Событие не найдено", code="stars_review_not_found")
    charge = str((initial.payload or {}).get("telegram_payment_charge_id") or "")
    if not charge:
        raise ValidationAppError("Нет идентификатора платежа", code="stars_invalid_charge")
    await _lock_stars_charge(db, charge)
    # Refresh after acquiring the lock; another worker may have settled/refunded it.
    event = await _review_row(db, event_id)
    await db.refresh(event)
    return event


async def resolve_stars_review(
    db: AsyncSession,
    actor: User,
    event_id: UUID,
    *,
    reason: str,
) -> dict[str, Any]:
    event = await _lock_review_by_charge(db, event_id)
    view = await _stars_review_view(db, event)
    if not view["can_resolve"]:
        raise ValidationAppError("Сначала сверьте платёж", code="stars_review_unresolved")
    event.payload = {
        **event.payload,
        "refund_state": "matched",
        "resolution": reason[:400],
    }
    event.error = None
    event.processed_at = utcnow()
    db.add(
        AuditLog(
            id=uuid4(),
            actor_id=actor.id,
            actor_role=actor.role,
            action="payment.review.resolve",
            object_type="payment_event",
            object_id=str(event.id),
            metadata_json={"reason": reason[:400]},
        )
    )
    await db.commit()
    return await _stars_review_view(db, event)


async def complete_unmatched_stars_refund(
    db: AsyncSession,
    *,
    charge_id: str,
    total_amount: int,
    currency: str,
    actor: User | None = None,
    reason: str = "Telegram refund receipt",
) -> dict[str, Any] | None:
    await _lock_stars_charge(db, charge_id)
    event = await db.scalar(
        select(PaymentEvent)
        .where(
            PaymentEvent.provider == "telegram_stars",
            PaymentEvent.provider_event_id == _review_refund_id(charge_id),
            PaymentEvent.event_type == "payment.review_required",
            PaymentEvent.signature_valid.is_(True),
        )
        .with_for_update()
    )
    if event is None:
        return None
    data = event.payload or {}
    if (
        str(data.get("telegram_payment_charge_id") or "") != charge_id
        or int(data.get("total_amount") or 0) != total_amount
        or data.get("currency") != currency
        or currency != "XTR"
        or await _review_order(db, charge_id) is not None
    ):
        raise ValidationAppError("Возврат не совпадает с платежом", code="stars_refund_mismatch")
    if data.get("refund_state") == "succeeded":
        await db.commit()
        return await _stars_review_view(db, event)
    event.payload = {
        **data,
        "refund_state": "succeeded",
        "resolution": reason[:400],
    }
    event.error = None
    event.processed_at = utcnow()
    db.add(
        AuditLog(
            id=uuid4(),
            actor_id=actor.id if actor else None,
            actor_role=actor.role if actor else "system",
            action="payment.review.refund_succeeded",
            object_type="payment_event",
            object_id=str(event.id),
            metadata_json={"reason": reason[:400]},
        )
    )
    await db.commit()
    return await _stars_review_view(db, event)


async def refund_unmatched_stars_receipt(
    db: AsyncSession,
    actor: User,
    event_id: UUID,
    *,
    reason: str,
) -> dict[str, Any]:
    event = await _lock_review_by_charge(db, event_id)
    view = await _stars_review_view(db, event)
    if not view["can_refund"]:
        raise ValidationAppError(
            "Возврат недоступен или уже запрошен", code="stars_review_refund_unavailable"
        )
    # The authentic receipt supplies all financial facts. No caller-supplied charge/payer/amount.
    data = event.payload
    charge = view["charge_id"]
    amount = view["total_amount"]
    payer = int(data["telegram_user_id"])
    event.payload = {
        **data,
        "refund_state": "pending",
        "refund_requested_at": utcnow().isoformat(),
        "refund_reason": reason[:400],
    }
    db.add(
        AuditLog(
            id=uuid4(),
            actor_id=actor.id,
            actor_role=actor.role,
            action="payment.review.refund_requested",
            object_type="payment_event",
            object_id=str(event.id),
            metadata_json={"reason": reason[:400]},
        )
    )
    # Commit before spending money. If provider times out, status remains pending and a repeat
    # is prohibited until an authoritative refund receipt or operator evidence settles it.
    await db.commit()
    provider = get_payment_provider("telegram_stars")
    await provider.refund(
        charge,
        amount,
        f"review-refund:{event_id}",
        metadata={"telegram_user_id": payer},
    )
    result = await complete_unmatched_stars_refund(
        db,
        charge_id=charge,
        total_amount=amount,
        currency="XTR",
        actor=actor,
        reason=reason,
    )
    if result is None:
        raise ValidationAppError(
            "Требуется сверка возврата", code="stars_review_refund_unavailable"
        )
    return result


async def reconcile_unmatched_stars_refund(
    db: AsyncSession,
    actor: User,
    event_id: UUID,
) -> dict[str, Any]:
    event = await _lock_review_by_charge(db, event_id)
    view = await _stars_review_view(db, event)
    if view["refund_state"] != "pending":
        raise ValidationAppError("Возврат не ожидает сверки", code="stars_review_not_pending")
    charge = view["charge_id"]
    amount = view["total_amount"]
    payer = int(event.payload.get("telegram_user_id") or 0)
    await db.commit()
    provider = get_payment_provider("telegram_stars")
    if not isinstance(provider, TelegramStarsProvider):
        raise ValidationAppError("История Stars недоступна", code="stars_history_failed")
    if not await provider.find_refund(charge_id=charge, payer_id=payer, stars_amount=amount):
        raise ValidationAppError(
            "Возврат не найден в проверенной истории Telegram; статус остаётся ожидающим.",
            code="stars_refund_inconclusive",
        )
    result = await complete_unmatched_stars_refund(
        db,
        charge_id=charge,
        total_amount=amount,
        currency="XTR",
        actor=actor,
        reason="Verified outgoing Stars transaction",
    )
    if result is None:
        raise ValidationAppError("Требуется сверка возврата", code="stars_review_unresolved")
    return result


async def reconcile_normal_stars_refund(
    db: AsyncSession,
    actor: User,
    order_id: UUID,
) -> PaymentOrder:
    order = await _lock_stars_order(db, f"stars:{order_id}")
    if order.status != "paid" or not order.provider_payment_id or not order.stars_amount:
        raise ValidationAppError("Возврат не ожидает сверки", code="stars_review_not_pending")
    pending = await db.scalar(
        select(Refund.id).where(
            Refund.order_id == order.id,
            Refund.status == "pending",
        )
    )
    if pending is None:
        raise ValidationAppError("Возврат не ожидает сверки", code="stars_review_not_pending")
    amount, charge = order.stars_amount, order.provider_payment_id
    payer = int((order.raw_metadata or {}).get("telegram_user_id") or 0)
    if payer <= 0:
        raise ValidationAppError("Требуется ручная сверка", code="stars_review_unresolved")
    await db.commit()
    provider = get_payment_provider("telegram_stars")
    if not isinstance(provider, TelegramStarsProvider):
        raise ValidationAppError("История Stars недоступна", code="stars_history_failed")
    if not await provider.find_refund(charge_id=charge, payer_id=payer, stars_amount=amount):
        raise ValidationAppError(
            "Возврат не найден в проверенной истории Telegram; статус остаётся ожидающим.",
            code="stars_refund_inconclusive",
        )
    return await confirm_stars_refund(
        db,
        payload=f"stars:{order_id}",
        charge_id=charge,
        total_amount=amount,
        currency="XTR",
        actor=actor,
        reason="Verified outgoing Stars transaction",
    )


async def confirm_crypto_payment(db: AsyncSession, *, order_id: UUID) -> PaymentOrder:
    """Confirm a crypto wallet payment and activate the subscription.

    Crypto payments are confirmed off-chain (by the owner/admin after the
    transfer to the service wallet). Confirmation is idempotent per order.
    """
    if settings.is_production:
        raise NotFoundError("Платёжный метод недоступен", code="payment_provider_unavailable")
    order = await db.scalar(
        select(PaymentOrder).where(PaymentOrder.id == order_id).with_for_update()
    )
    if order is None or order.provider != "crypto":
        raise NotFoundError("Crypto order not found", code="crypto_order_not_found")
    if order.status == "paid":
        return order
    if order.status not in {"created", "pending"}:
        raise ValidationAppError("Crypto order is closed", code="crypto_order_closed")
    plan = await db.get(Plan, order.plan_id)
    if plan is None:
        raise ValidationAppError("Тариф не найден", code="plan_not_found")
    event = VerifiedEvent(
        provider_event_id=f"crypto:{order.id}",
        event_type="payment.succeeded",
        provider_payment_id=order.provider_payment_id,
        status="succeeded",
        order_id=order.id,
        amount_kopecks=order.amount_kopecks,
        currency=order.currency,
        payload={"wallet_address": order.provider_payment_id},
        signature_valid=True,
    )
    order.provider_payment_id = order.provider_payment_id or f"crypto-tx-{order.id}"
    order.status = "paid"
    order.paid_at = utcnow()
    order.raw_metadata = {**(order.raw_metadata or {}), "confirmed": True}
    await _record_event(db, provider="crypto", event=event, order_id=order.id, signature_valid=True)
    await _activate_subscription(db, order=order, plan=plan, event=event)
    db.add(
        AuditLog(
            id=uuid4(),
            actor_id=None,
            actor_role="system",
            action="payment.paid",
            object_type="payment_order",
            object_id=str(order.id),
            metadata_json={"provider": "crypto", "amount_kopecks": order.amount_kopecks},
        )
    )
    await db.commit()
    await db.refresh(order)
    return order


async def list_orders(db: AsyncSession, user: User) -> list[BillingOrderView]:
    rows = (
        await db.scalars(
            select(PaymentOrder)
            .where(PaymentOrder.user_id == user.id)
            .order_by(PaymentOrder.created_at.desc())
            .limit(50)
        )
    ).all()
    return [await order_view(db, row) for row in rows]


async def get_order(db: AsyncSession, user: User, order_id: UUID) -> BillingOrderView:
    order = await db.scalar(
        select(PaymentOrder).where(PaymentOrder.id == order_id, PaymentOrder.user_id == user.id)
    )
    if order is None:
        raise NotFoundError("Платёж не найден", code="order_not_found")
    return await order_view(db, order)


async def order_view(db: AsyncSession, order: PaymentOrder) -> BillingOrderView:
    plan = await db.get(Plan, order.plan_id)
    return BillingOrderView(
        public_id=order.id,
        plan_code=plan.code if plan else "unknown",
        provider=order.provider,
        status=order.status,
        amount_kopecks=order.amount_kopecks,
        currency=order.currency,
        confirmation_url=order.confirmation_url,
        demo=payments_demo(),
        created_at=order.created_at,
        expires_at=order.expires_at,
        paid_at=order.paid_at,
    )


async def subscription_view(db: AsyncSession, user: User) -> SubscriptionView:
    now = utcnow()
    row = (
        await db.execute(
            select(Subscription, Plan)
            .join(Plan, Plan.id == Subscription.plan_id)
            .where(Subscription.user_id == user.id)
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
    ).first()
    entitlements = sorted(await get_entitlements(db, user.id))
    quota = await quota_service.get_quota(db, user.id)
    available = payments_available()
    if row is None:
        return SubscriptionView(
            status="none",
            entitlements=entitlements,
            quota_limit=quota.limit,
            quota_unlimited=quota.unlimited,
            payments_available=available,
            payments_demo=payments_demo(),
            payment_provider=settings.payment_provider,
        )
    subscription, plan = row
    active = (
        subscription.status in {"active", "past_due"}
        and subscription.current_period_end is not None
        and subscription.current_period_end > now
    )
    return SubscriptionView(
        status=subscription.status if active else "expired",
        plan_code=plan.code,
        plan_name=plan.name,
        current_period_end=subscription.current_period_end,
        cancel_at_period_end=subscription.cancel_at_period_end,
        entitlements=entitlements,
        quota_limit=quota.limit,
        quota_unlimited=quota.unlimited,
        payments_available=available,
        payments_demo=payments_demo(),
        payment_provider=settings.payment_provider,
    )


async def cancel_subscription(db: AsyncSession, user: User) -> SubscriptionView:
    subscription = await db.scalar(
        select(Subscription)
        .where(
            Subscription.user_id == user.id,
            Subscription.status.in_(["active", "past_due"]),
        )
        .order_by(Subscription.created_at.desc())
        .limit(1)
    )
    if subscription is None:
        raise ValidationAppError("Активной подписки нет", code="subscription_not_found")
    subscription.cancel_at_period_end = True
    subscription.canceled_at = utcnow()
    await db.commit()
    return await subscription_view(db, user)


async def _record_event(
    db: AsyncSession,
    *,
    provider: str,
    event: VerifiedEvent,
    order_id: UUID | None,
    signature_valid: bool,
) -> UUID | None:
    statement = (
        pg_insert(PaymentEvent)
        .values(
            id=uuid4(),
            provider=provider,
            provider_event_id=_event_id(event.provider_event_id),
            order_id=order_id,
            event_type=event.event_type,
            signature_valid=signature_valid,
            payload=event.payload,
        )
        .on_conflict_do_nothing(
            index_elements=[PaymentEvent.provider, PaymentEvent.provider_event_id]
        )
        .returning(PaymentEvent.id)
    )
    return await db.scalar(statement)


async def _mark_event_error(db: AsyncSession, event_id: UUID, message: str) -> None:
    event_row = await db.get(PaymentEvent, event_id)
    if event_row is not None:
        event_row.error = message[:500]
        event_row.processed_at = utcnow()


async def _activate_subscription(
    db: AsyncSession,
    *,
    order: PaymentOrder,
    plan: Plan,
    event: VerifiedEvent,
) -> Subscription:
    now = utcnow()
    subscription = await db.scalar(
        select(Subscription)
        .where(Subscription.user_id == order.user_id)
        .order_by(Subscription.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    base = now
    if (
        subscription is not None
        and subscription.status in {"active", "past_due"}
        and subscription.current_period_end is not None
        and subscription.current_period_end > now
    ):
        base = subscription.current_period_end
    # Upgrades carry the unused old-plan time (pro-rated at order creation).
    upgrade_seconds = int((order.raw_metadata or {}).get("upgrade_remaining_seconds") or 0)
    upgraded = upgrade_seconds > 0
    if upgraded:
        base = now + timedelta(seconds=upgrade_seconds)
    purchase_months = int((order.raw_metadata or {}).get("months") or 1)
    period_days = int(
        (order.raw_metadata or {}).get("period_days") or plan.period_days * purchase_months
    )
    if subscription is None:
        subscription = Subscription(
            id=uuid4(),
            user_id=order.user_id,
            plan_id=plan.id,
            status="active",
            provider=order.provider,
            provider_subscription_id=event.provider_subscription_id,
            current_period_start=now,
            current_period_end=base + timedelta(days=period_days),
        )
        db.add(subscription)
    else:
        subscription.plan_id = plan.id
        subscription.status = "active"
        subscription.provider = order.provider
        subscription.provider_subscription_id = (
            event.provider_subscription_id or subscription.provider_subscription_id
        )
        subscription.current_period_start = (
            now
            if upgraded
            else subscription.current_period_start
            if subscription.current_period_end is not None and subscription.current_period_end > now
            else now
        )
        subscription.current_period_end = base + timedelta(days=period_days)
        subscription.cancel_at_period_end = False
        subscription.canceled_at = None
        subscription.grace_until = None
    notification_service.create_notification(
        db,
        order.user_id,
        category="subscriptions",
        title="Подписка активирована",
        body=(f"Тариф «{plan.name}» действует до {subscription.current_period_end:%d.%m.%Y}."),
        data={"order_id": str(order.id)},
    )
    return subscription


async def _revoke_subscription(db: AsyncSession, user_id: UUID, *, reason: str) -> None:
    subscription = await db.scalar(
        select(Subscription)
        .where(
            Subscription.user_id == user_id,
            Subscription.status.in_(["active", "past_due"]),
        )
        .order_by(Subscription.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if subscription is None:
        return
    now = utcnow()
    subscription.status = "canceled"
    subscription.cancel_at_period_end = True
    subscription.canceled_at = now
    subscription.current_period_end = now
    notification_service.create_notification(
        db,
        user_id,
        category="subscriptions",
        title="Подписка завершена",
        body=reason[:600],
    )


async def process_webhook(
    db: AsyncSession,
    provider_name: str,
    headers: dict[str, str],
    body: bytes,
) -> str:
    if settings.is_production:
        raise NotFoundError("Платёжный метод недоступен", code="payment_provider_unavailable")
    provider = get_payment_provider(provider_name)
    normalized = {key.lower(): value for key, value in headers.items()}
    event = await provider.verify_webhook(normalized, body)

    # YooKassa notifications are unsigned. Re-fetching with merchant credentials
    # makes the provider API the source of truth for amount/status.
    if provider.name == "yookassa" and event.provider_payment_id:
        state = await provider.fetch_payment(event.provider_payment_id)
        event = replace(
            event,
            status="refunded" if event.event_type.startswith("refund.") else state.status,
            amount_kopecks=state.amount_kopecks,
            currency=state.currency,
            provider_subscription_id=state.provider_subscription_id,
            payload={**event.payload, "verified_state": state.raw},
            signature_valid=True,
        )

    order = None
    if event.provider_payment_id:
        order = await db.scalar(
            select(PaymentOrder)
            .where(PaymentOrder.provider_payment_id == event.provider_payment_id)
            .with_for_update()
        )
    if order is None and event.order_id is not None:
        order = await db.scalar(
            select(PaymentOrder).where(PaymentOrder.id == event.order_id).with_for_update()
        )
    if order is None:
        raise NotFoundError("Заказ для платежа не найден", code="payment_order_not_found")
    if order.provider != provider.name:
        raise ValidationAppError("Провайдер платежа не совпадает", code="provider_mismatch")
    if order.provider_payment_id is None:
        order.provider_payment_id = event.provider_payment_id
    elif (
        event.provider_payment_id is not None
        and order.provider_payment_id != event.provider_payment_id
    ):
        raise ValidationAppError("Платёж не совпадает с заказом", code="payment_mismatch")

    event_id = await _record_event(
        db,
        provider=provider.name,
        event=event,
        order_id=order.id,
        signature_valid=event.signature_valid,
    )
    if event_id is None:
        await db.rollback()
        return "duplicate"

    if event.amount_kopecks is None or event.amount_kopecks != order.amount_kopecks:
        await _mark_event_error(db, event_id, "amount_mismatch")
        await db.commit()
        raise ValidationAppError("Сумма платежа не совпадает", code="amount_mismatch")
    if event.currency is not None and event.currency.upper() != order.currency.upper():
        await _mark_event_error(db, event_id, "currency_mismatch")
        await db.commit()
        raise ValidationAppError("Валюта платежа не совпадает", code="currency_mismatch")

    now = utcnow()
    event_type = event.event_type.lower()
    status = event.status.lower()
    refund_event = event_type.startswith("refund.") or status == "refunded"
    paid_event = status in {"succeeded", "paid", "captured"} or event_type == "payment.succeeded"
    pending_event = status in {"pending", "waiting_for_capture", "created"}
    failed_event = status in {"canceled", "cancelled", "failed"}

    if refund_event:
        if order.status != "refunded":
            order.status = "refunded"
            await _revoke_subscription(
                db,
                order.user_id,
                reason="Платёж возвращён, поэтому платные возможности отключены.",
            )
        result = "refunded"
    elif paid_event:
        if order.status != "paid":
            plan = await db.get(Plan, order.plan_id)
            if plan is None:
                await _mark_event_error(db, event_id, "plan_missing")
                await db.commit()
                raise ValidationAppError("Тариф не найден", code="plan_not_found")
            order.status = "paid"
            order.paid_at = now
            await _activate_subscription(db, order=order, plan=plan, event=event)
            db.add(
                AuditLog(
                    id=uuid4(),
                    actor_id=None,
                    actor_role="system",
                    action="payment.paid",
                    object_type="payment_order",
                    object_id=str(order.id),
                    metadata_json={
                        "provider": order.provider,
                        "amount_kopecks": order.amount_kopecks,
                    },
                )
            )
        result = "paid"
    elif pending_event:
        if order.status in {"created", "pending"}:
            order.status = "pending"
        result = "pending"
    elif failed_event:
        if order.status not in {"paid", "refunded"}:
            order.status = "canceled" if status in {"canceled", "cancelled"} else "failed"
        result = "failed"
    else:
        await _mark_event_error(db, event_id, f"unsupported_status:{status}")
        await db.commit()
        raise ValidationAppError("Неподдерживаемый статус платежа", code="unsupported_status")

    event_row = await db.get(PaymentEvent, event_id)
    if event_row is not None:
        event_row.processed_at = now
    await db.commit()
    return result


async def demo_confirm(db: AsyncSession, user: User, order_id: UUID) -> BillingOrderView:
    if not payments_demo():
        raise NotFoundError("Демо-оплата недоступна", code="demo_payment_unavailable")
    order = await db.scalar(
        select(PaymentOrder).where(PaymentOrder.id == order_id, PaymentOrder.user_id == user.id)
    )
    if order is None:
        raise NotFoundError("Платёж не найден", code="order_not_found")
    if order.provider != "fake":
        raise ValidationAppError("Заказ не относится к демо-провайдеру", code="not_demo_order")
    if order.status == "paid":
        return await order_view(db, order)
    if order.status not in {"created", "pending"}:
        raise ValidationAppError("Этот платёж уже нельзя подтвердить", code="order_not_payable")
    if order.provider_payment_id is None:
        raise ValidationAppError("Платёж не инициализирован", code="order_invalid")
    provider = get_payment_provider("fake")
    if not isinstance(provider, FakePaymentProvider):
        raise NotFoundError("Демо-оплата недоступна", code="demo_payment_unavailable")
    headers, body = provider.signed_success_webhook(
        order_id=order.id,
        provider_payment_id=order.provider_payment_id,
        amount_kopecks=order.amount_kopecks,
        currency=order.currency,
    )
    await db.commit()
    await process_webhook(db, "fake", headers, body)
    refreshed = await db.get(PaymentOrder, order.id)
    if refreshed is None:
        raise NotFoundError("Платёж не найден", code="order_not_found")
    return await order_view(db, refreshed)


async def admin_payment_detail(db: AsyncSession, order_id: UUID) -> AdminPaymentDetailView:
    order = await db.get(PaymentOrder, order_id)
    if order is None:
        raise NotFoundError("Платёж не найден", code="order_not_found")
    events = (
        await db.scalars(
            select(PaymentEvent)
            .where(PaymentEvent.order_id == order.id)
            .order_by(PaymentEvent.created_at.desc())
            .limit(100)
        )
    ).all()
    refund_status = await db.scalar(
        select(Refund.status)
        .where(Refund.order_id == order.id)
        .order_by(Refund.created_at.desc())
        .limit(1)
    )
    return AdminPaymentDetailView(
        order=await order_view(db, order),
        payment_id=order.provider_payment_id,
        refund_status=refund_status,
        can_refund=bool(
            order.status == "paid"
            and order.provider_payment_id
            and refund_status is None
            and (not settings.is_production or order.provider == "telegram_stars")
        ),
        events=[
            AdminPaymentEventView(
                provider_event_id=event.provider_event_id,
                event_type=event.event_type,
                status=str((event.payload or {}).get("status") or "unknown"),
                signature_valid=event.signature_valid,
                processed_at=event.processed_at,
                error=event.error,
                created_at=event.created_at,
            )
            for event in events
        ],
    )


async def admin_grant_entitlement(
    db: AsyncSession,
    actor: User,
    user_public_id: UUID,
    *,
    code: str,
    days: int | None,
) -> dict[str, Any]:
    try:
        Entitlement(code)
    except ValueError as exc:
        raise ValidationAppError("Неизвестная возможность", code="unknown_entitlement") from exc
    target = await db.scalar(select(User).where(User.public_id == user_public_id))
    if target is None:
        raise NotFoundError("Пользователь не найден", code="user_not_found")
    expires_at = utcnow() + timedelta(days=days) if days else None
    grant = await db.scalar(
        select(EntitlementGrant).where(
            EntitlementGrant.user_id == target.id,
            EntitlementGrant.code == code,
            EntitlementGrant.source == "manual",
        )
    )
    if grant is None:
        grant = EntitlementGrant(
            id=uuid4(),
            user_id=target.id,
            code=code,
            source="manual",
            granted_by=actor.id,
            expires_at=expires_at,
        )
        db.add(grant)
    else:
        grant.granted_by = actor.id
        grant.expires_at = expires_at
    db.add(
        AuditLog(
            id=uuid4(),
            actor_id=actor.id,
            actor_role=actor.role,
            action="entitlement.grant",
            object_type="user",
            object_id=str(target.public_id),
            metadata_json={"code": code, "days": days},
        )
    )
    await db.commit()
    await db.refresh(grant)
    return {
        "code": grant.code,
        "source": grant.source,
        "expires_at": grant.expires_at,
        "created_at": grant.created_at,
    }


async def admin_revoke_entitlement(
    db: AsyncSession, actor: User, user_public_id: UUID, code: str
) -> None:
    target = await db.scalar(select(User).where(User.public_id == user_public_id))
    if target is None:
        raise NotFoundError("Пользователь не найден", code="user_not_found")
    result = await db.execute(
        delete(EntitlementGrant).where(
            EntitlementGrant.user_id == target.id,
            EntitlementGrant.code == code,
            EntitlementGrant.source == "manual",
        )
    )
    if result.rowcount == 0:  # type: ignore[attr-defined]
        raise NotFoundError("Выдача не найдена", code="entitlement_not_found")
    db.add(
        AuditLog(
            id=uuid4(),
            actor_id=actor.id,
            actor_role=actor.role,
            action="entitlement.revoke",
            object_type="user",
            object_id=str(target.public_id),
            metadata_json={"code": code},
        )
    )
    await db.commit()


async def _rebuild_stars_entitlement(db: AsyncSession, order: PaymentOrder) -> None:
    """Rebuild the remaining same-plan Stars time from actual non-refunded receipts.

    A refunded historical purchase cannot revoke a newer unrelated plan. Legacy
    orders without an immutable duration need operator reconciliation.
    """
    sub = await db.scalar(
        select(Subscription).where(Subscription.user_id == order.user_id).with_for_update()
    )
    if sub is None or sub.provider != "telegram_stars" or sub.plan_id != order.plan_id:
        return
    paid = list(
        (
            await db.scalars(
                select(PaymentOrder)
                .where(
                    PaymentOrder.user_id == order.user_id,
                    PaymentOrder.plan_id == order.plan_id,
                    PaymentOrder.provider == "telegram_stars",
                    PaymentOrder.status == "paid",
                    PaymentOrder.paid_at.is_not(None),
                )
                .order_by(PaymentOrder.paid_at, PaymentOrder.id)
            )
        ).all()
    )
    if any(not (entry.raw_metadata or {}).get("period_days") for entry in paid):
        # Never wipe a customer's valid legacy renewal; surface an explicit review.
        order.raw_metadata = {**(order.raw_metadata or {}), "refund_entitlement_review": True}
        return
    start: datetime | None = None
    end: datetime | None = None
    for entry in paid:
        if entry.paid_at is None:
            continue
        if end is None or end < entry.paid_at:
            start = entry.paid_at
            end = entry.paid_at
        days = int((entry.raw_metadata or {})["period_days"])
        end += timedelta(days=days)
    now = utcnow()
    if end is not None and end > now:
        sub.current_period_start = start
        sub.current_period_end = end
        sub.status = "active"
    else:
        sub.status = "canceled"
        sub.current_period_end = now
        sub.canceled_at = now
        sub.cancel_at_period_end = True


async def confirm_stars_refund(
    db: AsyncSession,
    *,
    payload: str,
    charge_id: str,
    total_amount: int,
    currency: str,
    actor: User | None = None,
    reason: str = "Telegram Stars refund",
    payer_id: int | None = None,
) -> PaymentOrder:
    """Settle a verified Telegram refund receipt or successful provider response."""
    order = await _lock_stars_order(db, payload)
    metadata = order.raw_metadata or {}
    if (
        currency != "XTR"
        or total_amount != order.stars_amount
        or charge_id != order.provider_payment_id
        or order.status not in {"paid", "refunded"}
        or (payer_id is not None and str(metadata.get("telegram_user_id")) != str(payer_id))
    ):
        raise ValidationAppError("Возврат не совпадает с платежом", code="stars_refund_mismatch")
    if order.status == "refunded":
        await db.commit()
        return order
    event = VerifiedEvent(
        provider_event_id=f"telegram_stars:refund:{charge_id}",
        event_type="refund.succeeded",
        provider_payment_id=charge_id,
        status="refunded",
        order_id=order.id,
        amount_kopecks=total_amount,
        currency="XTR",
        payload={"telegram_payment_charge_id": charge_id, "status": "refunded"},
        signature_valid=True,
    )
    if (
        await _record_event(
            db, provider="telegram_stars", event=event, order_id=order.id, signature_valid=True
        )
        is None
    ):
        raise ValidationAppError("Возврат уже обработан", code="stars_refund_duplicate")
    refund = await db.scalar(select(Refund).where(Refund.order_id == order.id).with_for_update())
    if refund is None:
        refund = Refund(
            id=uuid4(),
            order_id=order.id,
            amount_kopecks=total_amount,
            provider_refund_id=_event_id(f"stars-refund-{charge_id}"),
            reason=reason[:400],
            status="succeeded",
        )
        db.add(refund)
    else:
        refund.status = "succeeded"
        refund.provider_refund_id = _event_id(f"stars-refund-{charge_id}")
    order.status = "refunded"
    await db.flush()
    await _rebuild_stars_entitlement(db, order)
    db.add(
        AuditLog(
            id=uuid4(),
            actor_id=actor.id if actor else None,
            actor_role=actor.role if actor else "system",
            action="payment.refund",
            object_type="payment_order",
            object_id=str(order.id),
            metadata_json={"reason": reason[:400], "provider": "telegram_stars"},
        )
    )
    notification_service.create_notification(
        db,
        order.user_id,
        category="subscriptions",
        title="Возврат оформлен",
        body="Платёж возвращён. Остальные оплаченные периоды сохранены.",
        data={"order_id": str(order.id)},
    )
    await db.commit()
    await db.refresh(order)
    return order


async def _request_stars_refund(
    db: AsyncSession,
    actor: User,
    order_id: UUID,
    reason: str,
) -> PaymentOrder:
    order = await _lock_stars_order(db, f"stars:{order_id}")
    if order.status == "refunded":
        await db.commit()
        return order
    if order.status != "paid" or not order.provider_payment_id or not order.stars_amount:
        raise ValidationAppError("Возврат невозможен", code="order_not_refundable")
    pending = await db.scalar(select(Refund.id).where(Refund.order_id == order.id))
    if pending is not None:
        raise ValidationAppError(
            "Возврат уже запрошен; сначала сверьте его в Telegram.",
            code="stars_refund_review",
        )
    metadata = dict(order.raw_metadata or {})
    charge, amount = order.provider_payment_id, order.stars_amount
    db.add(
        Refund(
            id=uuid4(),
            order_id=order.id,
            amount_kopecks=amount,
            reason=reason[:400],
            status="pending",
        )
    )
    # Persist the request before the non-transactional API call. A network failure
    # may be an accepted refund; never retry automatically against the customer's money.
    await db.commit()
    provider = get_payment_provider("telegram_stars")
    await provider.refund(charge, amount, f"refund:{order_id}", metadata=metadata)
    return await confirm_stars_refund(
        db,
        payload=f"stars:{order_id}",
        charge_id=charge,
        total_amount=amount,
        currency="XTR",
        actor=actor,
        reason=reason,
    )


async def admin_refund(
    db: AsyncSession,
    actor: User,
    order_id: UUID,
    *,
    reason: str,
) -> PaymentOrder:
    provider_name = await db.scalar(
        select(PaymentOrder.provider).where(PaymentOrder.id == order_id)
    )
    if provider_name == "telegram_stars":
        return await _request_stars_refund(db, actor, order_id, reason)
    if settings.is_production:
        raise NotFoundError("Платёжный метод недоступен", code="payment_provider_unavailable")
    order = await db.scalar(
        select(PaymentOrder).where(PaymentOrder.id == order_id).with_for_update()
    )
    if order is None:
        raise NotFoundError("Платёж не найден", code="order_not_found")
    if order.status != "paid":
        raise ValidationAppError(
            "Возврат возможен только для оплаченного платежа", code="order_not_refundable"
        )
    if order.provider_payment_id is None:
        raise ValidationAppError("У платежа нет идентификатора провайдера", code="order_invalid")
    provider = get_payment_provider(order.provider)
    metadata = dict(order.raw_metadata or {})
    provider_refund_id = await provider.refund(
        order.provider_payment_id,
        order.amount_kopecks,
        f"refund:{order.id}",
        metadata=metadata,
    )
    db.add(
        Refund(
            id=uuid4(),
            order_id=order.id,
            amount_kopecks=order.amount_kopecks,
            reason=reason.strip()[:400],
            provider_refund_id=provider_refund_id,
            status="succeeded",
        )
    )
    order.status = "refunded"
    await _revoke_subscription(
        db,
        order.user_id,
        reason="Платёж возвращён. Платные возможности отключены.",
    )
    db.add(
        AuditLog(
            id=uuid4(),
            actor_id=actor.id,
            actor_role=actor.role,
            action="payment.refund",
            object_type="payment_order",
            object_id=str(order.id),
            metadata_json={"reason": reason[:400]},
        )
    )
    await db.commit()
    await db.refresh(order)
    return order


async def reconcile(db: AsyncSession) -> dict[str, int]:
    now = utcnow()
    paid_users = select(PaymentOrder.user_id).where(PaymentOrder.status == "paid").distinct()
    active_users = select(Subscription.user_id).where(
        Subscription.status.in_(["active", "past_due"]),
        Subscription.current_period_end.is_not(None),
        Subscription.current_period_end > now,
    )
    paid_count = int(
        await db.scalar(
            select(func.count()).select_from(PaymentOrder).where(PaymentOrder.status == "paid")
        )
        or 0
    )
    active_count = int(
        await db.scalar(
            select(func.count())
            .select_from(Subscription)
            .where(
                Subscription.status.in_(["active", "past_due"]),
                Subscription.current_period_end.is_not(None),
                Subscription.current_period_end > now,
            )
        )
        or 0
    )
    paid_without_subscription = int(
        await db.scalar(
            select(func.count()).select_from(paid_users.except_(active_users).subquery())
        )
        or 0
    )
    subscription_without_payment = int(
        await db.scalar(
            select(func.count()).select_from(active_users.except_(paid_users).subquery())
        )
        or 0
    )
    refunded_total = int(
        await db.scalar(
            select(func.coalesce(func.sum(Refund.amount_kopecks), 0))
            .join(PaymentOrder, PaymentOrder.id == Refund.order_id)
            .where(Refund.status == "succeeded", PaymentOrder.currency == "RUB")
        )
        or 0
    )
    refunded_stars = int(
        await db.scalar(
            select(func.coalesce(func.sum(Refund.amount_kopecks), 0))
            .join(PaymentOrder, PaymentOrder.id == Refund.order_id)
            .where(Refund.status == "succeeded", PaymentOrder.currency == "XTR")
        )
        or 0
    )
    pending_refunds = int(
        await db.scalar(select(func.count()).select_from(Refund).where(Refund.status == "pending"))
        or 0
    )
    review_receipts = int(
        await db.scalar(
            select(func.count())
            .select_from(PaymentEvent)
            .where(
                PaymentEvent.event_type == "payment.review_required",
                PaymentEvent.error.is_not(None),
            )
        )
        or 0
    )
    unmatched = (
        await db.scalars(
            select(PaymentEvent.payload).where(
                PaymentEvent.provider == "telegram_stars",
                PaymentEvent.event_type == "payment.review_required",
                PaymentEvent.error.is_(None),
                PaymentEvent.payload["refund_state"].astext == "succeeded",
            )
        )
    ).all()
    unmatched_refunded_stars = sum(int(event.get("total_amount") or 0) for event in unmatched)
    return {
        "paid_orders": paid_count,
        "active_subscriptions": active_count,
        "paid_without_subscription": paid_without_subscription,
        "subscription_without_payment": subscription_without_payment,
        "refunded_kopecks": refunded_total,
        "refunded_stars": refunded_stars,
        "pending_refunds": pending_refunds,
        "review_receipts": review_receipts,
        "unmatched_refunded_stars": unmatched_refunded_stars,
    }
