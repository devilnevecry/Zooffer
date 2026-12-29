"""Isolated Stars contract harness. Never contacts Telegram or enables live checkout."""

import hmac
import os
import time
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException

from .auth import User, mode, staff
from .community import Text
from .db import DB, Row, require

router = APIRouter()


def sandbox() -> None:
    if (
        mode not in ("test", "staging")
        or not os.getenv("WEBHOOK_SECRET")
        or not os.getenv("TEST_XTR")
    ):
        raise HTTPException(403, "closed")


@router.post("/billing/invoice")
def invoice(c: DB, u: User) -> Row:
    sandbox()
    return require(
        c.execute(
            """insert into invoices(owner,payer,amount,currency,sku)
 select id,telegram,%s,'XTR','plus-test-30d' from accounts where id=%s and telegram is not null
 returning id,amount,currency,sku,created""",
            (int(os.environ["TEST_XTR"]), u["id"]),
        ).fetchone()
    )


@router.delete("/billing/invoice/{intent}")
def cancel(intent: UUID, c: DB, u: User) -> None:
    sandbox()
    require(
        c.execute(
            "update invoices set cancelled=now() where id=%s and owner=%s and checked is null returning id",
            (intent, u["id"]),
        ).fetchone()
    )


@router.get("/billing")
def history(c: DB, u: User) -> list[Row]:
    return c.execute(
        """select i.id,i.amount,i.sku,i.currency,i.created,i.cancelled,i.checked,
 exists(select from ledger where invoice=i.id and kind='paid') as paid,
 exists(select from ledger where invoice=i.id and kind='refund') as refunded
 from invoices i where i.owner=%s order by created desc limit 50""",
        (u["id"],),
    ).fetchall()


@router.post("/support")
def support(data: Text, c: DB, u: User) -> None:
    c.execute("insert into tickets(owner,body) values(%s,%s)", (u["id"], data.body))


@router.get("/staff/support")
def tickets(c: DB, u: User) -> Row:
    staff(u, "support")
    return {
        "tickets": c.execute(
            "select id,body,created from tickets order by created limit 50"
        ).fetchall(),
        "exceptions": c.execute(
            "select charge,created from ledger where kind='unknown' order by created limit 50"
        ).fetchall(),
    }


def valid(i: Row | None, p: Row, sender: Any) -> bool:
    return bool(
        i
        and type(sender) is int
        and i["payer"] == sender
        and p.get("currency") == i["currency"]
        and type(p.get("total_amount")) is int
        and p["total_amount"] == i["amount"]
    )


@router.post("/webhook/telegram")
def receive(
    update: Row, c: DB, x_telegram_bot_api_secret_token: str = Header(default="")
) -> Row:
    sandbox()
    if not hmac.compare_digest(
        os.environ["WEBHOOK_SECRET"].encode(), x_telegram_bot_api_secret_token.encode()
    ):
        raise HTTPException(403, "secret")
    c.execute("set local statement_timeout='2s'")
    try:
        ident = update["update_id"]
        if type(ident) is not int or not 0 <= ident < 2**63:
            raise ValueError
        pre = update.get("pre_checkout_query")
        msg = update.get("message", {})
        refund = "refunded_payment" in msg
        data = pre or msg["refunded_payment" if refund else "successful_payment"]
        payer = (pre or msg)["from"]["id"]
        payload = data["invoice_payload"]
        if not isinstance(payload, str):
            raise TypeError
        i = c.execute(
            "select *,created>now()-interval '10 minutes' as fresh from invoices where id::text=%s for update",
            (payload,),
        ).fetchone()
        ok = valid(i, data, payer)
        if pre:
            query = pre["id"]
            if not isinstance(query, str):
                raise ValueError
            ok = bool(
                ok and i and i["fresh"] and not i["cancelled"] and not i["checked"]
            )
            if not i:
                ok = False
            elif not c.execute(
                "insert into prechecks(id,update_id,invoice,allowed) values(%s,%s,%s,%s) on conflict do nothing returning id",
                (query, ident, i["id"], ok),
            ).fetchone():
                ok = bool(
                    valid(i, data, payer)
                    and c.execute(
                        "select 1 from prechecks where id=%s and update_id=%s and invoice=%s and allowed and created>now()-interval '8 seconds'",
                        (query, ident, i["id"]),
                    ).fetchone()
                )
            elif ok:
                c.execute("update invoices set checked=now() where id=%s", (i["id"],))
            return {
                "method": "answerPreCheckoutQuery",
                "pre_checkout_query_id": query,
                "ok": ok,
                **({} if ok else {"error_message": "Invoice unavailable"}),
            }
        charge = data["telegram_payment_charge_id"]
        if not isinstance(charge, str) or not 0 < len(charge) <= 256:
            raise ValueError
        c.execute("select pg_advisory_xact_lock(hashtextextended(%s,0))", (charge,))
        kind = "unknown"
        if ok and i:
            if refund:
                kind = "refund"
            elif (
                i["checked"]
                and not i["cancelled"]
                and type(msg.get("date")) is int
                and i["checked"].timestamp() - 2 <= msg["date"] <= time.time() + 2
            ):
                prev = c.execute(
                    "select charge from ledger where invoice=%s and kind='paid'",
                    (i["id"],),
                ).fetchone()
                if not prev or prev["charge"] == charge:
                    kind = "paid"
        c.execute(
            "insert into ledger(update_id,charge,invoice,kind) values(%s,%s,%s,%s) on conflict do nothing",
            (ident, charge, i["id"] if i else None, kind),
        )
        return {"ok": True}
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        raise HTTPException(422, "event")
