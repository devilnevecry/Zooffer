"""Only the authenticated Telegram boundary or a provider-led reconciliation writes this journal."""

import time
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import telegram_billing as bot
from .base import Ok
from .config import settings
from .db import Conn, Database, Row, first
from .security import digest, vault

router = APIRouter()
type EventKind = Literal["payment", "refund", "precheck", "paysupport", "ignored", "reconcile"]
type Result = Literal[
    "accepted",
    "declined",
    "uncertain",
    "duplicate",
    "ignored",
    "paid",
    "refunded",
    "refund_first",
    "conflict",
    "unmatched",
    "unapproved",
    "reconciled",
]


class Telegram(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="ignore", hide_input_in_errors=True, populate_by_name=True
    )


class Sender(Telegram):
    id: int = Field(gt=0, le=2**53 - 1)


class Terms(Telegram):
    invoice_payload: str = Field(min_length=1, max_length=128)
    total_amount: int = Field(ge=0, le=2**53 - 1)
    currency: str = Field(max_length=8)


class PreCheck(Terms):
    id: str = Field(min_length=1, max_length=192)
    sender: Sender = Field(alias="from")


class Settlement(Terms):
    telegram_payment_charge_id: str = Field(min_length=1, max_length=512)
    is_recurring: StrictBool = False
    is_first_recurring: StrictBool = False
    subscription_expiration_date: int | None = None


class Chat(Telegram):
    id: int
    type: str


class PaymentMessage(Telegram):
    sender: Sender | None = Field(alias="from", default=None)
    chat: Chat
    date: int = Field(gt=0, lt=2**34)
    successful_payment: Settlement | None = None
    refunded_payment: Settlement | None = None
    text: str | None = None


class StarUpdate(Telegram):
    update_id: int = Field(ge=0, le=2**63 - 1)
    pre_checkout_query: PreCheck | None = None
    message: PaymentMessage | None = None


def guard(db: Conn, scope: str) -> None:
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,319924))", (scope,))


def issue(db: Conn, key: str, reason: str) -> None:
    db.execute(
        "INSERT INTO payment_issue(event_key,reason) VALUES (%s,%s) ON CONFLICT DO NOTHING",
        (key, reason),
    )


def replay(db: Conn, key: str, fingerprint: str) -> bool:
    guard(db, "event:" + key)
    old = first(db, "SELECT fingerprint FROM star_event WHERE event_key=%s", (key,))
    if old:
        if old["fingerprint"] != fingerprint:
            issue(db, key, "changed_replay")
        return True
    return False


def journal(
    db: Conn,
    key: str,
    fingerprint: str,
    kind: EventKind,
    outcome: Result,
    invoice: UUID | None = None,
    charge: str | None = None,
    terms: Terms | None = None,
) -> Result:
    db.execute(
        """INSERT INTO star_event(event_key,fingerprint,kind,outcome,invoice_id,charge_hash,amount,currency)
          VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            key,
            fingerprint,
            kind,
            outcome,
            invoice,
            charge,
            terms.total_amount if terms else None,
            terms.currency if terms else None,
        ),
    )
    if outcome in ("conflict", "unmatched", "unapproved", "uncertain"):
        issue(db, key, outcome)
    return outcome


def matches(row: Row, terms: Terms, payer: int) -> bool:
    return bool(
        row["payer"] == digest("telegram", str(payer))
        and row["amount"] == terms.total_amount
        and row["currency"] == terms.currency == "XTR"
        and row["mode"] == settings().billing
        and row["network"] == settings().bot_network
        and row["sku"] == "plus_30d"
        and row["days"] == 30
    )


def permitted(payer: int) -> bool:
    cfg = settings()
    return (
        cfg.billing != "off"
        and not cfg.pause_checkout
        and (
            not cfg.checkout_users or str(payer) in cfg.checkout_users.get_secret_value().split(",")
        )
    )


def precheck(db: Conn, q: PreCheck, key: str, fp: str, started: float) -> Result:
    record = first(
        db,
        """SELECT i.*,coalesce(a.suspended,true) AS suspended
      FROM invoice_intent i LEFT JOIN account a ON i.account_id=a.id WHERE payload=%s FOR UPDATE OF i""",
        (q.invoice_payload,),
    )
    check_id = digest("checkout", q.id)
    guard(db, "checkout:" + check_id)
    allow = bool(
        record
        and not record["suspended"]
        and record["status"] == "open"
        and permitted(q.sender.id)
        and record["expires"] > datetime.now(UTC)
        and matches(record, q, q.sender.id)
        and record["terms"] == settings().payment_terms
        and not first(db, "SELECT 1 FROM invoice_intent WHERE precheck=%s", (check_id,))
    )
    remaining = 7.5 - (time.monotonic() - started)
    if remaining < 0.5:
        allow = False
    outcome: Result
    try:
        bot.answer(q.id, allow, remaining)
        outcome = "accepted" if allow else "declined"
    except bot.BotUnavailable:
        outcome = "uncertain"
    if record and allow:
        db.execute(
            "UPDATE invoice_intent SET status=%s,precheck=%s,prechecked_at=clock_timestamp(),link=NULL WHERE id=%s",
            ("prechecked" if outcome == "accepted" else "uncertain", check_id, record["id"]),
        )
    return journal(db, key, fp, "precheck", outcome, record["id"] if record else None, terms=q)


def terminate(db: Conn, key: str, charge: str, invoice: UUID | None) -> None:
    db.execute(
        "INSERT INTO star_refund(charge_hash,invoice_id,event_key) VALUES (%s,%s,%s)",
        (charge, invoice, key),
    )
    if invoice:
        db.execute("UPDATE invoice_intent SET status='refunded',link=NULL WHERE id=%s", (invoice,))
        db.execute(
            "UPDATE pay_support SET status='refunded',updated_at=now() WHERE invoice_id=%s AND status IN ('prepared','uncertain')",
            (invoice,),
        )


def settle(
    db: Conn,
    payment: Settlement,
    payer: int,
    paid_at: datetime,
    refund: bool,
    key: str,
    fp: str,
    *,
    reconcile: bool = False,
) -> Result:
    raw = payment.telegram_payment_charge_id
    charge = digest("star-charge", raw)
    guard(db, "charge:" + charge)
    record = first(
        db, "SELECT * FROM invoice_intent WHERE payload=%s FOR UPDATE", (payment.invoice_payload,)
    )
    credited = first(db, "SELECT invoice_id FROM star_payment WHERE charge_hash=%s", (charge,))
    refunded = first(db, "SELECT invoice_id FROM star_refund WHERE charge_hash=%s", (charge,))
    invoice = record["id"] if record else None
    kind: EventKind = "reconcile" if reconcile else "refund" if refund else "payment"

    def emit(status: Result) -> Result:
        return journal(db, key, fp, kind, status, invoice, charge, payment)

    if not record:
        # Hold an otherwise unknown XTR refund. Never attach it to an unrelated paid invoice.
        if refund and not credited and not refunded and payment.currency == "XTR":
            emit("unmatched")
            terminate(db, key, charge, None)
            return "unmatched"
        return emit("unmatched")
    if (
        not matches(record, payment, payer)
        or payment.is_recurring
        or payment.is_first_recurring
        or payment.subscription_expiration_date is not None
        or (credited and credited["invoice_id"] != invoice)
        or (refunded and refunded["invoice_id"] != invoice)
        or first(
            db,
            "SELECT 1 FROM star_payment WHERE invoice_id=%s AND charge_hash<>%s",
            (invoice, charge),
        )
        or first(
            db,
            "SELECT 1 FROM star_refund WHERE invoice_id=%s AND charge_hash<>%s",
            (invoice, charge),
        )
    ):
        return emit("conflict")
    if refund:
        if refunded:
            return emit("duplicate")
        result = emit("refunded" if credited else "refund_first")
        terminate(db, key, charge, invoice)
        return result
    if credited:
        return emit("reconciled" if reconcile else "duplicate")
    if (
        not record["prechecked_at"]
        or record["status"] not in ("prechecked", "uncertain", "refunded")
        or not record["prechecked_at"] - timedelta(seconds=60)
        <= paid_at
        <= min(datetime.now(UTC) + timedelta(seconds=60), record["expires"] + timedelta(minutes=5))
    ):
        return emit("unapproved")
    # A transaction list does not replace a successful_payment receipt.
    if reconcile:
        return emit("unmatched")
    result = emit("refunded" if refunded else "paid")
    db.execute(
        """INSERT INTO star_payment(invoice_id,charge_hash,sealed_charge,paid_at,valid_until,event_key)
         VALUES(%s,%s,%s,%s,%s,%s)""",
        (
            invoice,
            charge,
            vault().encrypt(raw.encode()),
            paid_at,
            paid_at + timedelta(days=record["days"]),
            key,
        ),
    )
    if not refunded:
        db.execute("UPDATE invoice_intent SET status='paid',link=NULL WHERE id=%s", (invoice,))
    return result


@router.post("/webhook/telegram")
def webhook(body: StarUpdate, request: Request, db: Database) -> Ok:
    cfg = settings()
    if not getattr(request.state, "telegram_verified", False) or cfg.billing == "off":
        raise HTTPException(403, "webhook")
    key = f"tg:{cfg.bot_network}:{body.update_id}"
    fp = digest("tg-update", body.model_dump_json())
    query = body.pre_checkout_query
    msg = body.message
    if query:
        db.execute("SET LOCAL lock_timeout='600ms'")
        db.execute("SET LOCAL statement_timeout='1200ms'")
    if replay(db, key, fp):
        return Ok()
    if query and msg or msg and msg.refunded_payment and msg.successful_payment:
        raise HTTPException(422, "invalid_input")
    if query:
        precheck(db, query, key, fp, request.state.started_at)
    elif msg and (payment := msg.successful_payment or msg.refunded_payment):
        if (
            msg.chat.type != "private"
            or msg.chat.id <= 0
            or (msg.successful_payment and (not msg.sender or msg.sender.id != msg.chat.id))
        ):
            journal(db, key, fp, "ignored", "conflict")
        else:
            settle(
                db,
                payment,
                msg.chat.id,
                datetime.fromtimestamp(msg.date, UTC),
                bool(msg.refunded_payment),
                key,
                fp,
            )
    elif (
        msg
        and msg.chat.type == "private"
        and msg.sender
        and msg.chat.id == msg.sender.id
        and (msg.text or "").split("@", 1)[0] == "/paysupport"
    ):
        try:
            bot.paysupport(msg.chat.id)
        except bot.BotUnavailable:
            raise HTTPException(503, "support_unavailable") from None
        journal(db, key, fp, "paysupport", "accepted")
    else:
        return Ok()
    return Ok()
