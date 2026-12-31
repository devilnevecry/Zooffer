"""Manual 30-day Plus terms. Pausing or resuming access never creates a debit."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StrictBool

from . import telegram_billing as bot
from .auth import Current, Member, consent
from .base import Input, Ok
from .community import Created, Toggle
from .config import settings
from .content import missing, new_key, safe_text
from .db import Conn, Database, Row, first, one, rows, sql
from .pets import Goal, Size
from .security import vault
from .stars import permitted

router = APIRouter()
type InvoiceState = Literal[
    "open", "prechecked", "uncertain", "paid", "refunded", "cancelled", "expired"
]


class Invoice(Created):
    amount: int
    currency: Literal["XTR"]
    sku: Literal["plus_30d"]
    days: int
    terms: str
    status: InvoiceState
    created_at: datetime
    expires: datetime
    paid_at: datetime | None
    valid_until: datetime | None
    paused: bool
    link: str | None


class Plan(BaseModel):
    mode: Literal["off", "simulated", "telegram"]
    sandbox: bool
    paused: bool
    price: int
    terms: str
    linked: bool
    available: bool
    active: bool
    current: Invoice | None
    recent: list[Invoice]


INVOICES = """SELECT i.*,p.paid_at,p.valid_until,r.charge_hash AS refunded FROM invoice_intent i
  LEFT JOIN star_payment p ON p.invoice_id=i.id LEFT JOIN star_refund r ON r.charge_hash=p.charge_hash
  WHERE i.account_id=%s """


def view_invoice(r: Row) -> Invoice:
    now = datetime.now(UTC)
    status = r["status"]
    if r["refunded"]:
        status = "refunded"
    elif (
        status == "open"
        and r["expires"] <= now
        or status == "paid"
        and r["valid_until"]
        and r["valid_until"] <= now
    ):
        status = "expired"
    elif status == "prechecked" and r["expires"] <= now:
        status = "uncertain"
    return Invoice(
        **(
            r
            | {
                "status": status,
                "link": vault().decrypt(r["link"]).decode()
                if r["link"]
                and status == "open"
                and settings().billing == r["mode"]
                and not settings().pause_checkout
                and settings().bot_network == r["network"]
                else None,
            }
        )
    )


def term(db: Conn, user: Member) -> Row | None:
    return first(
        db,
        sql(
            INVOICES,
            "AND i.status='paid' AND p.valid_until>now() AND r.charge_hash IS NULL AND i.mode=%s AND i.network=%s ORDER BY p.valid_until DESC LIMIT 1",
        ),
        (user.id, "simulated" if settings().mode == "test" else "telegram", settings().bot_network),
    )


def require_plus(db: Conn, user: Member) -> None:
    record = term(db, user)
    if not record or record["paused"]:
        raise HTTPException(403, "plus_inactive")


def identity(db: Conn, account: UUID) -> Row | None:
    return first(
        db,
        "SELECT subject_hash,sealed FROM identity WHERE account_id=%s AND provider='telegram'",
        (account,),
    )


def actor_id(r: Row) -> int:
    return int(vault().decrypt(r["sealed"]).decode())


@router.get("/billing")
def plan(user: Current, db: Database) -> Plan:
    cfg = settings()
    link = identity(db, user.id)
    current = term(db, user)
    recent = [
        view_invoice(row)
        for row in rows(db, sql(INVOICES, "ORDER BY i.created_at DESC LIMIT 12"), (user.id,))
    ]
    return Plan(
        mode=cfg.billing,
        sandbox=cfg.bot_network == "sandbox",
        paused=cfg.pause_checkout,
        price=cfg.price,
        terms=cfg.payment_terms,
        linked=bool(link),
        available=bool(link and permitted(actor_id(link))),
        active=bool(current and not current["paused"]),
        current=view_invoice(current) if current else None,
        recent=recent,
    )


class Buy(Input):
    key: UUID
    amount: int = Field(strict=True, ge=1, le=10000)
    accepted: StrictBool
    terms: str = Field(min_length=1, max_length=128)


@router.post("/billing/invoices", status_code=201)
def invoice(body: Buy, user: Current, db: Database) -> Invoice:
    cfg = settings()
    db.execute("SELECT 1 FROM account WHERE id=%s FOR NO KEY UPDATE", (user.id,))
    telegram = identity(db, user.id)
    if not telegram or not permitted(actor_id(telegram)):
        raise HTTPException(403, "billing_closed")
    if not body.accepted or body.amount != cfg.price or body.terms != cfg.payment_terms:
        raise HTTPException(409, "terms_changed")
    item, new = new_key(db, user, "plus_30d", body.key, body)
    if new:
        db.execute(
            "UPDATE invoice_intent SET status='expired',link=NULL WHERE account_id=%s AND status='open' AND expires<=now()",
            (user.id,),
        )
        if term(db, user) or first(
            db,
            "SELECT 1 FROM invoice_intent WHERE account_id=%s AND status IN ('open','prechecked','uncertain')",
            (user.id,),
        ):
            raise HTTPException(409, "invoice_exists")
        payload = "zp1_" + item.hex
        try:
            link = bot.invoice_link(payload, cfg.price)
        except bot.BotUnavailable:
            raise HTTPException(503, "billing_unavailable") from None
        db.execute(
            """INSERT INTO invoice_intent(id,account_id,payer,mode,network,payload,sku,currency,amount,days,status,expires,terms,link)
          VALUES(%s,%s,%s,%s,%s,%s,'plus_30d','XTR',%s,30,'open',now()+interval '15 minutes',%s,%s)""",
            (
                item,
                user.id,
                telegram["subject_hash"],
                cfg.billing,
                cfg.bot_network,
                payload,
                cfg.price,
                cfg.payment_terms,
                vault().encrypt(link.encode()) if link else None,
            ),
        )
        consent(db, user.id, "plus:" + cfg.payment_terms, True)
    return view_invoice(one(db, sql(INVOICES, " AND i.id=%s"), (user.id, item)))


@router.post("/billing/invoices/{item}/cancel")
def cancel(item: UUID, user: Current, db: Database) -> Ok:
    row = first(
        db,
        "SELECT status FROM invoice_intent WHERE account_id=%s AND id=%s FOR UPDATE",
        (user.id, item),
    )
    if not row:
        missing()
    if row["status"] not in ("open", "cancelled"):
        raise HTTPException(409, "conflict")
    db.execute("UPDATE invoice_intent SET status='cancelled',link=NULL WHERE id=%s", (item,))
    return Ok()


@router.put("/billing/invoices/{item}/access")
def pause(item: UUID, body: Toggle, user: Current, db: Database) -> Ok:
    current = term(db, user)
    if not current or current["id"] != item:
        missing()
    if not first(
        db,
        "UPDATE invoice_intent SET paused=%s WHERE id=%s AND status='paid' RETURNING id",
        (not body.enabled, item),
    ):
        raise HTTPException(409, "conflict")
    return Ok()


class FilterDetails(Input):
    name: str = Field(min_length=1, max_length=40)
    pet_id: UUID
    goal: Goal
    breed: str | None = None
    local: StrictBool
    size: Size | None = None


class FilterInput(FilterDetails):
    key: UUID


class Saved(FilterDetails):
    id: UUID


@router.post("/plus/filters", status_code=201)
def save_filter(body: FilterInput, user: Current, db: Database) -> Created:
    db.execute("SELECT id FROM account WHERE id=%s FOR NO KEY UPDATE", (user.id,))
    require_plus(db, user)
    pet = first(
        db,
        "SELECT t.species FROM pet t JOIN publication p ON t.id=p.id WHERE p.owner_id=%s AND p.id=%s",
        (user.id, body.pet_id),
    )
    if not pet:
        missing()
    if body.breed and (
        body.goal == "breeding"
        or not first(
            db, "SELECT 1 FROM breed WHERE species=%s AND id=%s", (pet["species"], body.breed)
        )
    ):
        raise HTTPException(422, "invalid_input")
    item, new = new_key(db, user, "filter", body.key, body)
    if new:
        if (
            one(db, "SELECT count(*) AS n FROM saved_filter WHERE account_id=%s", (user.id,))["n"]
            >= 30
        ):
            raise HTTPException(409, "filter_limit")
        db.execute(
            """INSERT INTO saved_filter(id,account_id,pet_id,goal,name,breed,local,size) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                item,
                user.id,
                body.pet_id,
                body.goal,
                safe_text(body.name),
                body.breed,
                body.local,
                body.size,
            ),
        )
    return Created(id=item)


@router.get("/plus/filters")
def saved(user: Current, db: Database) -> list[Saved]:
    require_plus(db, user)
    return [
        Saved.model_validate(r)
        for r in rows(
            db,
            "SELECT id,pet_id,goal,name,breed,local,size FROM saved_filter WHERE account_id=%s ORDER BY name",
            (user.id,),
        )
    ]


@router.delete("/plus/filters/{item}")
def discard(item: UUID, user: Current, db: Database) -> Ok:
    if not first(
        db, "DELETE FROM saved_filter WHERE id=%s AND account_id=%s RETURNING id", (item, user.id)
    ):
        missing()
    return Ok()
