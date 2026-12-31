"""User help, split refund authority and reconciliation. Never resubmit an uncertain refund."""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StrictBool, ValidationError

from . import telegram_billing as bot
from .auth import Current, Member, audit, require_staff
from .base import Input, Ok
from .billing import actor_id, identity
from .community import Created
from .config import settings
from .content import missing, new_key, safe_text
from .db import Conn, Database, Row, first, one, rows
from .security import digest, vault
from .stars import Settlement, guard, journal, replay, settle, terminate

router = APIRouter()
type HelpStatus = Literal["open", "prepared", "uncertain", "refunded", "resolved"]


class HelpInput(Input):
    key: UUID
    invoice_id: UUID | None = None
    body: str = Field(min_length=5, max_length=800)


class Help(Created):
    invoice_id: UUID | None
    body: str
    reply: str | None
    status: HelpStatus
    created_at: datetime
    updated_at: datetime


def help_view(r: Row) -> Help:
    return Help(
        **(
            r
            | {
                "body": vault().decrypt(r["sealed"]).decode(),
                "reply": vault().decrypt(r["reply"]).decode() if r["reply"] else None,
            }
        )
    )


@router.post("/billing/help", status_code=201)
def contact(body: HelpInput, user: Current, db: Database) -> Created:
    if body.invoice_id and not first(
        db, "SELECT 1 FROM invoice_intent WHERE id=%s AND account_id=%s", (body.invoice_id, user.id)
    ):
        missing()
    key, new = new_key(db, user, "paysupport", body.key, body)
    if new:
        db.execute("SELECT id FROM account WHERE id=%s FOR NO KEY UPDATE", (user.id,))
        if (
            one(
                db,
                "SELECT count(*) AS n FROM pay_support WHERE account_id=%s AND status='open'",
                (user.id,),
            )["n"]
            >= 5
        ):
            raise HTTPException(409, "help_limit")
        db.execute(
            "INSERT INTO pay_support(id,account_id,invoice_id,status,sealed) VALUES(%s,%s,%s,'open',%s)",
            (key, user.id, body.invoice_id, vault().encrypt(safe_text(body.body).encode())),
        )
    return Created(id=key)


@router.get("/billing/help")
def my_cases(user: Current, db: Database) -> list[Help]:
    return [
        help_view(r)
        for r in rows(
            db,
            "SELECT * FROM pay_support WHERE account_id=%s ORDER BY updated_at DESC LIMIT 50",
            (user.id,),
        )
    ]


class StaffCase(Help):
    amount: int | None
    paid: bool
    refunded: bool


@router.get("/staff/billing/help")
def queue(user: Current, db: Database) -> list[StaffCase]:
    require_staff(user, "support", "admin")
    result = rows(
        db,
        """SELECT h.*,i.amount,p.charge_hash IS NOT NULL AS paid,f.charge_hash IS NOT NULL AS refunded FROM pay_support h
       LEFT JOIN invoice_intent i ON i.id=h.invoice_id LEFT JOIN star_payment p ON i.id=p.invoice_id
       LEFT JOIN star_refund f ON f.charge_hash=p.charge_hash
       WHERE h.account_id<>%s AND ((%s AND h.status='open') OR (%s AND h.status IN ('prepared','uncertain') AND h.prepared_by<>%s))
       ORDER BY h.updated_at LIMIT 50""",
        (user.id, user.role == "support", user.role == "admin", user.id),
    )
    return [
        StaffCase(
            **help_view(r).model_dump(), amount=r["amount"], paid=r["paid"], refunded=r["refunded"]
        )
        for r in result
    ]


class Reply(Input):
    prepare: StrictBool
    message: str = Field(min_length=3, max_length=600)
    reason: str = Field(min_length=3, max_length=180)


@router.put("/staff/billing/help/{item}")
def respond(item: UUID, body: Reply, user: Current, db: Database) -> Ok:
    require_staff(user, "support")
    r = first(
        db, "SELECT * FROM pay_support WHERE id=%s AND account_id<>%s FOR UPDATE", (item, user.id)
    )
    if not r:
        missing()
    if r["status"] != "open":
        raise HTTPException(409, "conflict")
    if body.prepare and not first(
        db,
        """SELECT i.id FROM invoice_intent i JOIN star_payment p ON p.invoice_id=i.id
        LEFT JOIN star_refund f ON p.charge_hash=f.charge_hash
        WHERE i.id=%s AND i.account_id=%s AND f.charge_hash IS NULL AND i.status='paid'""",
        (r["invoice_id"], r["account_id"]),
    ):
        raise HTTPException(409, "not_refundable")
    db.execute(
        """UPDATE pay_support SET reply=%s,status=%s,prepared_by=%s,updated_at=now() WHERE id=%s""",
        (
            vault().encrypt(safe_text(body.message).encode()),
            "prepared" if body.prepare else "resolved",
            user.id if body.prepare else None,
            item,
        ),
    )
    audit(
        db,
        user,
        "refund.prepare" if body.prepare else "support.reply",
        item,
        safe_text(body.reason),
    )
    return Ok()


class Authorize(Input):
    approved: StrictBool
    reason: str = Field(min_length=3, max_length=180)
    amount: int = Field(gt=0, strict=True)


def confirm(db: Conn, user: Member, item: UUID, body: Authorize) -> HelpStatus:
    reason = safe_text(body.reason)
    record = first(
        db,
        """SELECT h.*,i.payer,i.mode,i.network,i.amount,i.status AS invoice_status,p.charge_hash,p.sealed_charge
          FROM pay_support h JOIN invoice_intent i ON i.id=h.invoice_id AND i.account_id=h.account_id
          JOIN star_payment p ON p.invoice_id=i.id
          WHERE h.id=%s AND h.account_id<>%s AND h.prepared_by<>%s FOR UPDATE OF h""",
        (item, user.id, user.id),
    )
    if not record:
        missing()
    if record["status"] in ("uncertain", "refunded"):
        return "refunded" if record["status"] == "refunded" else "uncertain"
    if record["status"] != "prepared" or record["amount"] != body.amount:
        raise HTTPException(409, "stale")
    if not body.approved:
        db.execute(
            "UPDATE pay_support SET status='resolved',updated_at=now(),reply=%s WHERE id=%s",
            (vault().encrypt(reason.encode()), item),
        )
        audit(db, user, "refund.decline", item, reason)
        return "resolved"
    cfg = settings()
    charge = record["charge_hash"]
    inv = record["invoice_id"]
    tg = identity(db, record["account_id"])
    if (
        not tg
        or tg["subject_hash"] != record["payer"]
        or record["mode"] != cfg.billing
        or record["network"] != cfg.bot_network
        or record["invoice_status"] != "paid"
        or first(db, "SELECT 1 FROM star_refund WHERE charge_hash=%s", (charge,))
    ):
        raise HTTPException(409, "not_refundable")
    # Commit a single irreversible reservation before remote I/O. A crash at any
    # later instruction is reconciled from provider evidence, never by another debit.
    db.execute(
        "UPDATE pay_support SET status='uncertain',submitted_at=clock_timestamp(),submitted_by=%s,updated_at=clock_timestamp() WHERE id=%s",
        (user.id, item),
    )
    audit(db, user, "refund.submit", item, reason)
    db.commit()
    key = "refund:" + str(item)
    fp = digest("refund", str(inv) + charge)
    try:
        bot.refund(actor_id(tg), vault().decrypt(record["sealed_charge"]).decode())
    except bot.BotUnavailable:
        journal(db, key, fp, "refund", "uncertain", inv, charge)
        return "uncertain"
    guard(db, "charge:" + charge)
    if first(db, "SELECT 1 FROM star_refund WHERE charge_hash=%s", (charge,)):
        journal(db, key, fp, "refund", "duplicate", inv, charge)
    else:
        journal(db, key, fp, "refund", "refunded", inv, charge)
        terminate(db, key, charge, inv)
    audit(db, user, "refund.confirmed", item, "refundStarPayment")
    return "refunded"


class RefundResult(BaseModel):
    status: HelpStatus


@router.post("/staff/billing/help/{item}/refund")
def authorize(item: UUID, body: Authorize, user: Current, db: Database) -> RefundResult:
    require_staff(user, "admin")
    return RefundResult(status=confirm(db, user, item, body))


class ReconcileInput(Input):
    offset: int = Field(ge=0, le=1000000000)
    reason: str = Field(min_length=3, max_length=180)


class ReconcileResult(BaseModel):
    fetched: int
    examined: int
    recorded: int
    next_offset: int


def examine(db: Conn, transactions: list[Any], offset: int) -> ReconcileResult:
    examined = 0
    recorded = 0
    for t in transactions:
        if not isinstance(t, dict) or ("receiver" in t) == ("source" in t):
            continue
        refund = "receiver" in t
        partner = t.get("receiver" if refund else "source")
        if (
            not isinstance(partner, dict)
            or partner.get("type") != "user"
            or partner.get("transaction_type") != "invoice_payment"
        ):
            continue
        examined += 1
        try:
            charge = t["id"]
            payer = partner["user"]["id"]
            when = t["date"]
            if (
                type(payer) is not int
                or payer <= 0
                or type(when) is not int
                or when <= 0
                or when >= 2**34
                or t.get("nanostar_amount", 0) != 0
            ):
                raise ValueError
            terms = Settlement(
                telegram_payment_charge_id=charge,
                invoice_payload=partner.get("invoice_payload") or "no-payload",
                total_amount=t["amount"],
                currency="XTR",
            )
        except (KeyError, TypeError, ValueError, ValidationError):
            raise HTTPException(502, "invalid_receipt") from None
        key = "scan:" + ("out:" if refund else "in:") + digest("star-charge", charge)
        fp = digest("scan", str(payer) + terms.model_dump_json())
        if replay(db, key, fp):
            continue
        settle(db, terms, payer, datetime.fromtimestamp(when, UTC), refund, key, fp, reconcile=True)
        recorded += 1
    return ReconcileResult(
        fetched=len(transactions),
        examined=examined,
        recorded=recorded,
        next_offset=offset + len(transactions),
    )


@router.post("/staff/billing/reconcile")
def scan(body: ReconcileInput, user: Current, db: Database) -> ReconcileResult:
    require_staff(user, "admin")
    try:
        page = bot.call("getStarTransactions", {"offset": body.offset, "limit": 100})
    except bot.BotUnavailable:
        raise HTTPException(503, "billing_unavailable") from None
    if (
        not isinstance(page, dict)
        or not isinstance(page.get("transactions"), list)
        or len(page["transactions"]) > 100
    ):
        raise HTTPException(502, "invalid_receipt")
    result = examine(db, page["transactions"], body.offset)
    audit(db, user, "billing.reconcile", str(body.offset), safe_text(body.reason))
    return result


class Issue(Created):
    invoice_id: UUID | None
    reason: str
    kind: str
    amount: int | None
    created_at: datetime


@router.get("/staff/billing/issues")
def issues(user: Current, db: Database) -> list[Issue]:
    require_staff(user, "admin")
    return [
        Issue(**r)
        for r in rows(
            db,
            """SELECT p.id,e.invoice_id,p.reason,e.kind,e.amount,p.created_at FROM payment_issue p JOIN star_event e ON p.event_key=e.event_key
      WHERE p.resolved_at IS NULL ORDER BY p.created_at LIMIT 50""",
        )
    ]


class ResolutionInput(Input):
    reference: str = Field(pattern=r"^[a-zA-Z0-9_-]{4,48}$")
    reason: str = Field(min_length=5, max_length=180)


@router.post("/staff/billing/issues/{item}/resolve")
def resolve(item: UUID, body: ResolutionInput, user: Current, db: Database) -> Ok:
    require_staff(user, "admin")
    reason = safe_text(body.reason)
    if not first(
        db,
        "UPDATE payment_issue SET resolved_at=now(),resolution=%s WHERE id=%s AND resolved_at IS NULL RETURNING id",
        (body.reference, item),
    ):
        missing()
    audit(db, user, "billing.note_resolution", item, body.reference + " " + reason)
    return Ok()
