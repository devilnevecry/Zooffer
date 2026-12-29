"""Telegram Stars, one-time 30-day digital benefits; no auto-renew or live calls by default."""

from __future__ import annotations

import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    select,
    func,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.auth import User, current_user, require_admin
from app.db import Base, get_db

router = APIRouter(prefix="/api/billing", tags=["billing"])
bot_router = APIRouter(prefix="/api/telegram", tags=["telegram"])
DURATION = 30


def now() -> datetime:
    return datetime.now(timezone.utc)


def utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def env(name: str) -> str:
    return os.getenv(name, "").strip()


def flag(name: str) -> bool:
    return env(name).lower() == "true"


def https_url(url: str) -> bool:
    try:
        p = urlsplit(url)
        return bool(
            p.scheme == "https" and p.hostname and not p.username and not p.password
        )
    except ValueError:
        return False


def price() -> int | None:
    value = env("STARS_PLUS_XTR")
    return int(value) if re.fullmatch(r"[1-9][0-9]{0,4}", value) else None


def configured() -> bool:
    return bool(env("TELEGRAM_BOT_TOKEN") and len(env("TELEGRAM_WEBHOOK_SECRET")) >= 16)


def refunds_enabled() -> bool:
    return configured() and (
        flag("TELEGRAM_STARS_ENABLED") or flag("TELEGRAM_REFUNDS_ENABLED")
    )


def enabled() -> bool:
    return bool(
        flag("TELEGRAM_STARS_ENABLED")
        and configured()
        and price()
        and https_url(env("APP_URL"))
        and https_url(env("SUPPORT_URL"))
    )


class Order(Base):
    __tablename__ = "billing_orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    payer_id: Mapped[int] = mapped_column(BigInteger)
    payload: Mapped[str] = mapped_column(String(100), unique=True)
    plan_code: Mapped[str] = mapped_column(String(32), default="plus")
    price_xtr: Mapped[int] = mapped_column(Integer)
    duration_days: Mapped[int] = mapped_column(Integer, default=DURATION)
    status: Mapped[str] = mapped_column(String(24), default="created")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    charge_id: Mapped[str | None] = mapped_column(
        String(255), unique=True, nullable=True
    )
    precheck_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    refund_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    refund_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    refund_actor: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Receipt(Base):
    __tablename__ = "billing_receipts"
    charge_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    payer_id: Mapped[int] = mapped_column(BigInteger)
    payload: Mapped[str] = mapped_column(String(100))
    amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(8))
    state: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class BotDelivery(Base):
    __tablename__ = "telegram_deliveries"
    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


def telegram(method: str, data: dict[str, Any]) -> Any:
    if not configured():
        raise HTTPException(503, "Telegram unavailable")
    # Only fixed methods, never a caller supplied URL. Keep token out of HTTP errors/logs.
    if method not in {
        "createInvoiceLink",
        "answerPreCheckoutQuery",
        "refundStarPayment",
        "getStarTransactions",
        "sendMessage",
    }:
        raise RuntimeError("Unsupported Telegram method")
    try:
        with httpx.Client(timeout=5.0, follow_redirects=False, trust_env=False) as http:
            response = http.post(
                "https://api.telegram.org/bot"
                + env("TELEGRAM_BOT_TOKEN")
                + "/"
                + method,
                json=data,
            )
            body = response.json()
        if response.status_code != 200 or body.get("ok") is not True:
            raise ValueError("Provider rejected call")
        return body["result"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "Telegram result could not be confirmed") from None


def order_view(o: Order) -> dict[str, Any]:
    return {
        "id": o.id,
        "plan_code": o.plan_code,
        "price_xtr": o.price_xtr,
        "status": o.status,
        "created_at": o.created_at,
        "paid_at": o.paid_at,
    }


def entitlement(db: Session, uid: int) -> datetime | None:
    # Rebuild continuous period from non-refunded purchases; pending refund preserves access.
    expiration: datetime | None = None
    for o in db.scalars(
        select(Order)
        .where(
            Order.user_id == uid,
            Order.status.in_(["paid", "refund_pending"]),
            Order.paid_at.is_not(None),
        )
        .order_by(Order.paid_at, Order.id)
    ):
        if o.paid_at is not None:
            paid = utc(o.paid_at)
            expiration = max(paid, expiration or paid) + timedelta(days=o.duration_days)
    return expiration


@router.get("/plans")
def plans():
    return {
        "enabled": enabled(),
        "plans": [
            {
                "code": "plus",
                "title": "Zooffer Plus",
                "description": "Значок поддержки и до 10 сохранённых поисков на 30 дней. Без автопродления.",
                "price_xtr": price() if enabled() else None,
                "duration_days": DURATION,
            }
        ],
    }


@router.get("/status")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    expires = entitlement(db, user.id)
    active = expires is not None and expires > now()
    return {
        "active": active,
        "plan_code": "plus" if active else None,
        "expires_at": expires,
        "auto_renew": False,
        "premium_badge": active,
        "telegram_linked": user.telegram_id is not None,
    }


@router.get("/badge/{user_id}")
def badge(user_id: int, db: Session = Depends(get_db)):
    expires = entitlement(db, user_id)
    return {"premium_badge": expires is not None and expires > now()}


class InvoiceInput(BaseModel):
    plan_code: str = Field(max_length=32)


@router.post("/invoice")
def invoice(
    body: InvoiceInput,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    amount = price()
    if not enabled() or amount is None:
        raise HTTPException(503, "Оплата пока недоступна")
    if body.plan_code != "plus":
        raise HTTPException(404, "Unknown plan")
    lock = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if lock is None or not lock.telegram_id:
        raise HTTPException(409, "Войдите через Telegram для оплаты")
    # One unexpired pending order per account; one invoice link is never regenerated silently.
    pending = db.scalar(
        select(Order).where(
            Order.user_id == lock.id,
            Order.status.in_(["created", "invoiced", "prechecked"]),
            Order.created_at > now() - timedelta(minutes=30),
        )
    )
    if pending:
        raise HTTPException(
            409, "Уже есть ожидающий счёт. Проверьте Telegram или подождите 30 минут."
        )
    o = Order(
        user_id=lock.id,
        payer_id=lock.telegram_id,
        payload="zooffer:" + secrets.token_urlsafe(32),
        plan_code="plus",
        price_xtr=amount,
        duration_days=DURATION,
        status="created",
    )
    db.add(o)
    db.commit()
    db.refresh(o)
    oid = o.id
    url = telegram(
        "createInvoiceLink",
        {
            "title": "Zooffer Plus",
            "description": "Значок поддержки и 10 сохранённых поисков на 30 дней, без автопродления",
            "payload": o.payload,
            "provider_token": "",
            "currency": "XTR",
            "prices": [{"label": "Zooffer Plus", "amount": amount}],
        },
    )
    if (
        not isinstance(url, str)
        or not https_url(url)
        or urlsplit(url).hostname != "t.me"
    ):
        raise HTTPException(502, "Некорректная ссылка оплаты")
    o = db.scalar(select(Order).where(Order.id == oid).with_for_update())
    if o is None or o.status != "created":
        raise HTTPException(409, "Состояние счёта изменилось")
    o.status = "invoiced"
    db.commit()
    return {"invoice_url": url, "order_id": oid}


@router.get("/orders")
def orders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {
        "items": [
            order_view(o)
            for o in db.scalars(
                select(Order)
                .where(Order.user_id == user.id)
                .order_by(Order.id.desc())
                .limit(100)
            )
        ]
    }


def exact_id(value: Any) -> bool:
    return type(value) is int and 0 < value < 2**63


def payment_fields(obj: dict[str, Any], payer: Any) -> bool:
    return bool(
        exact_id(payer)
        and type(obj.get("total_amount")) is int
        and 0 < obj["total_amount"] <= 1000000
        and isinstance(obj.get("currency"), str)
        and len(obj["currency"]) <= 8
        and isinstance(obj.get("invoice_payload"), str)
        and 0 < len(obj["invoice_payload"]) <= 100
    )


def matches(o: Order, obj: dict[str, Any], payer: Any) -> bool:
    return bool(
        payment_fields(obj, payer)
        and o.payer_id == payer
        and obj["currency"] == "XTR"
        and o.price_xtr == obj["total_amount"]
        and o.payload == obj["invoice_payload"]
    )


def precheckout(db: Session, query: dict[str, Any]):
    qid = query.get("id")
    if not isinstance(qid, str) or not 0 < len(qid) <= 255:
        return
    source = query.get("from") or {}
    payer = source.get("id") if isinstance(source, dict) else None
    valid = enabled() and payment_fields(query, payer)
    o = (
        db.scalar(
            select(Order)
            .where(Order.payload == query["invoice_payload"])
            .with_for_update()
        )
        if valid
        else None
    )
    ok = bool(
        o
        and matches(o, query, payer)
        and o.user_id is not None
        and (
            (
                o.status == "invoiced"
                and utc(o.created_at) > now() - timedelta(minutes=30)
            )
            or (o.status == "prechecked" and o.precheck_id == qid)
        )
    )
    if ok and o is not None:
        o.status = "prechecked"
        o.precheck_id = qid
    db.commit()
    data = {"pre_checkout_query_id": qid, "ok": ok}
    if not ok:
        data["error_message"] = "Счёт недействителен. Создайте новый в Zooffer."
    telegram("answerPreCheckoutQuery", data)


def receive_payment(db: Session, payment: dict[str, Any], payer: Any):
    charge = payment.get("telegram_payment_charge_id")
    if (
        not payment_fields(payment, payer)
        or not isinstance(charge, str)
        or not 0 < len(charge) <= 255
    ):
        return
    # Serialize against one order, unique receipt charge is a second guard against cross-order replay.
    o = db.scalar(
        select(Order)
        .where(Order.payload == payment["invoice_payload"])
        .with_for_update()
    )
    if db.get(Receipt, charge) is not None:
        db.commit()
        return
    valid = bool(
        o
        and matches(o, payment, payer)
        and o.status == "prechecked"
        and o.charge_id is None
        and o.user_id is not None
    )
    receipt = Receipt(
        charge_id=charge,
        payer_id=payer,
        payload=payment["invoice_payload"],
        amount=payment["total_amount"],
        currency=payment["currency"],
        state="matched" if valid else "unmatched",
    )
    db.add(receipt)
    if valid and o is not None:
        o.charge_id = charge
        o.paid_at = now()
        o.status = "paid"
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.get(Receipt, charge) is None:
            raise


def confirm_refunded(db: Session, refunded: dict[str, Any], payer: Any):
    charge = refunded.get("telegram_payment_charge_id")
    if (
        not payment_fields(refunded, payer)
        or not isinstance(charge, str)
        or not 0 < len(charge) <= 255
    ):
        return
    # Lock order by payload first, same order/receipt lock order as receive_payment.
    o = db.scalar(
        select(Order)
        .where(Order.payload == refunded["invoice_payload"])
        .with_for_update()
    )
    receipt = db.get(Receipt, charge)
    if receipt is not None and (
        receipt.payer_id != payer
        or receipt.payload != refunded["invoice_payload"]
        or receipt.amount != refunded["total_amount"]
        or receipt.currency != refunded["currency"]
    ):
        db.commit()
        return
    if (
        o
        and matches(o, refunded, payer)
        and o.charge_id == charge
        and o.status in {"paid", "refund_pending", "refunded"}
    ):
        o.status = "refunded"
    # Preserve an authentic refund tombstone, even when refund precedes payment delivery.
    if receipt:
        receipt.state = "refunded"
    else:
        db.add(
            Receipt(
                charge_id=charge,
                payer_id=payer,
                payload=refunded["invoice_payload"],
                amount=refunded["total_amount"],
                currency=refunded["currency"],
                state="refunded",
            )
        )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # If another worker recorded the same charge before us, retry via Telegram delivery.
        raise HTTPException(503, "Повторите доставку подтверждения возврата") from None


class RefundInput(BaseModel):
    confirm: StrictBool
    reason: str = Field(min_length=4, max_length=500)


@router.get("/admin/orders")
def admin_orders(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {
        "items": [
            {**order_view(o), "refund_reason": o.refund_reason}
            for o in db.scalars(select(Order).order_by(Order.id.desc()).limit(100))
        ],
        "unmatched": [
            {
                "charge_id": r.charge_id,
                "price_xtr": r.amount,
                "created_at": r.created_at,
                "state": r.state,
            }
            for r in db.scalars(
                select(Receipt)
                .where(Receipt.state == "unmatched")
                .order_by(Receipt.created_at.desc())
                .limit(100)
            )
        ],
    }


@router.post("/admin/orders/{order_id}/refund")
def refund(
    order_id: int,
    body: RefundInput,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if body.confirm is not True or len(body.reason.strip()) < 4:
        raise HTTPException(422, "Подтвердите возврат и укажите причину")
    if not refunds_enabled():
        raise HTTPException(503, "Возврат отключён; требуется операторская проверка")
    o = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if o is None or not o.charge_id:
        raise HTTPException(404, "Order not found")
    if o.status != "paid":
        raise HTTPException(409, "Возврат уже выполнен или ожидает проверки")
    charge, payer = o.charge_id, o.payer_id
    o.status = "refund_pending"
    o.refund_requested_at = now()
    o.refund_reason = body.reason.strip()
    o.refund_actor = admin.id
    db.commit()  # persist intent before irreversible provider action
    result = telegram(
        "refundStarPayment", {"user_id": payer, "telegram_payment_charge_id": charge}
    )
    if result is not True:
        raise HTTPException(502, "Возврат требует сверки")
    o = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if o is None:
        raise HTTPException(409, "Order unavailable")
    o.status = "refunded"
    r = db.get(Receipt, charge)
    if r:
        r.state = "refunded"
    db.commit()
    return {"status": "refunded"}


@router.post("/admin/orders/{order_id}/reconcile")
def reconcile(
    order_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    """Only an exact provider outgoing transaction can confirm uncertain refund."""
    o = db.scalar(select(Order).where(Order.id == order_id))
    if o is None or o.status != "refund_pending" or not o.charge_id:
        raise HTTPException(409, "Нет ожидающего возврата")
    if not refunds_enabled():
        raise HTTPException(503, "Сверка отключена")
    for offset in range(0, 500, 100):
        result = telegram("getStarTransactions", {"limit": 100, "offset": offset})
        items = result.get("transactions", []) if isinstance(result, dict) else []
        for t in items:
            receiver = t.get("receiver") or {}
            if (
                t.get("id") == o.charge_id
                and t.get("amount") == o.price_xtr
                and not t.get("nanostar_amount")
                and not t.get("source")
                and receiver.get("type") == "user"
                and (receiver.get("user") or {}).get("id") == o.payer_id
                and receiver.get("transaction_type") == "invoice_payment"
                and receiver.get("invoice_payload") == o.payload
            ):
                refreshed = db.scalar(
                    select(Order)
                    .where(Order.id == order_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                if refreshed and refreshed.status == "refund_pending":
                    refreshed.status = "refunded"
                    r = db.get(Receipt, o.charge_id)
                    if r:
                        r.state = "refunded"
                    db.commit()
                return {"status": "refunded"}
        if len(items) < 100:
            break
    return {"status": "refund_pending"}


@bot_router.post("/webhook")
async def webhook(
    request: Request,
    secret: str | None = Header(None, alias="X-Telegram-Bot-Api-Secret-Token"),
    db: Session = Depends(get_db),
):
    expected = env("TELEGRAM_WEBHOOK_SECRET")
    if not configured() or not secret or not hmac.compare_digest(secret, expected):
        raise HTTPException(403, "Invalid webhook")
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 131072:
            raise HTTPException(413, "Update too large")
    try:
        import json

        update = json.loads(raw)
    except (ValueError, UnicodeError):
        raise HTTPException(400, "Invalid update") from None
    if not isinstance(update, dict):
        raise HTTPException(400, "Invalid update")
    return await run_in_threadpool(process_update, db, update)


def process_update(db: Session, update: dict[str, Any]):
    msg = update.get("message") or {}
    if not isinstance(msg, dict):
        return {"ok": True}
    source = msg.get("from") or {}
    payer = source.get("id") if isinstance(source, dict) else None
    # Successful payment is persisted even with new checkout switched off.
    if isinstance(msg.get("successful_payment"), dict):
        receive_payment(db, msg["successful_payment"], payer)
    elif isinstance(msg.get("refunded_payment"), dict):
        confirm_refunded(db, msg["refunded_payment"], payer)
    elif isinstance(update.get("pre_checkout_query"), dict):
        precheckout(db, update["pre_checkout_query"])
    elif (
        flag("TELEGRAM_BOT_ENABLED")
        and exact_id(payer)
        and (msg.get("chat") or {}).get("type") == "private"
    ):
        cmd = str(msg.get("text", "")).split(" ", 1)[0].split("@", 1)[0]
        if (
            cmd in {"/start", "/help", "/app", "/paysupport"}
            and https_url(env("APP_URL"))
            and https_url(env("SUPPORT_URL"))
        ):
            uid = update.get("update_id")
            if type(uid) is int and db.get(BotDelivery, uid) is None:
                db.add(BotDelivery(update_id=uid))
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()
                    return {"ok": True}
                text = "Zooffer — знакомство и забота о питомцах. /paysupport — помощь с оплатой."
                if cmd == "/paysupport":
                    text = "Поддержка по оплате: " + env("SUPPORT_URL")
                telegram(
                    "sendMessage",
                    {
                        "chat_id": payer,
                        "text": text,
                        "reply_markup": {
                            "inline_keyboard": [
                                [
                                    {
                                        "text": "Открыть Zooffer",
                                        "web_app": {"url": env("APP_URL")},
                                    }
                                ],
                                [{"text": "Поддержка", "url": env("SUPPORT_URL")}],
                            ]
                        },
                    },
                )
    return {"ok": True}


def export_user(db: Session, uid: int) -> dict[str, Any]:
    expires = entitlement(db, uid)
    return {
        "presets": [
            preset_view(p)
            for p in db.scalars(select(SearchPreset).where(SearchPreset.user_id == uid))
        ],
        "orders": [
            order_view(o)
            for o in db.scalars(
                select(Order).where(Order.user_id == uid).order_by(Order.id.desc())
            )
        ],
        "expires_at": expires,
        "premium_badge": expires is not None and expires > now(),
        "auto_renew": False,
    }


class SearchPreset(Base):
    __tablename__ = "billing_search_presets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    city: Mapped[str] = mapped_column(String(100), default="")
    breed: Mapped[str] = mapped_column(String(100), default="")


class PresetInput(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    city: str = Field(default="", max_length=100)
    breed: str = Field(default="", max_length=100)


def preset_view(p: SearchPreset) -> dict[str, Any]:
    return {"id": p.id, "name": p.name, "city": p.city, "breed": p.breed}


def preset_limit(db: Session, uid: int) -> int:
    expires = entitlement(db, uid)
    return 10 if expires and expires > now() else 2


@router.get("/presets")
def presets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {
        "items": [
            preset_view(p)
            for p in db.scalars(
                select(SearchPreset)
                .where(SearchPreset.user_id == user.id)
                .order_by(SearchPreset.id)
            )
        ],
        "limit": preset_limit(db, user.id),
    }


@router.post("/presets", status_code=201)
def create_preset(
    body: PresetInput, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    if not body.name.strip():
        raise HTTPException(422, "Укажите название")
    lock = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if lock is None:
        raise HTTPException(401, "Account unavailable")
    count = db.scalar(
        select(func.count())
        .select_from(SearchPreset)
        .where(SearchPreset.user_id == user.id)
    )
    if (count or 0) >= preset_limit(db, user.id):
        raise HTTPException(409, "Лимит сохранённых поисков. Удалите один из них.")
    p = SearchPreset(
        user_id=user.id,
        name=body.name.strip(),
        city=body.city.strip(),
        breed=body.breed.strip(),
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return preset_view(p)


@router.delete("/presets/{preset_id}", status_code=204)
def delete_preset(
    preset_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    p = db.scalar(
        select(SearchPreset)
        .where(SearchPreset.id == preset_id, SearchPreset.user_id == user.id)
        .with_for_update()
    )
    if p is None:
        raise HTTPException(404, "Preset not found")
    db.delete(p)
    db.commit()
    return Response(status_code=204)
