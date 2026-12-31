"""No network calls to a bot. HTTP integration uses the real isolated PostgreSQL ledger."""

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from zooffer import payhelp, stars
from zooffer import telegram_billing as bot
from zooffer.auth import Member
from zooffer.config import Settings, settings
from zooffer.db import Conn, one
from zooffer.http import WEBHOOK

from qa.helpers import API, REG, account, email_proof, other, pet, staff

BILL = API + "/billing"
FILTERS = API + "/plus/filters"
INVOICE = BILL + "/invoices"
HELP = BILL + "/help"
STAFF = API + "/staff/billing"
PRICE = 149


def order() -> dict[str, Any]:
    return {
        "key": str(uuid4()),
        "amount": PRICE,
        "terms": settings().payment_terms,
        "accepted": True,
    }


def buy(client: httpx.Client) -> str:
    result = client.post(INVOICE, json=order())
    assert result.status_code == 201, result.text
    assert (
        result.json()["days"] == 30
        and result.json()["currency"] == "XTR"
        and result.json()["link"] is None
    )
    return str(result.json()["id"])


def terms(item: str) -> dict[str, Any]:
    return {"currency": "XTR", "total_amount": PRICE, "invoice_payload": "zp1_" + UUID(item).hex}


def checkout(item: str, num: int = 1, payer: int = 1, **extra: Any) -> dict[str, Any]:
    return {
        "update_id": num,
        "pre_checkout_query": terms(item)
        | {"id": "pre-" + str(num), "from": {"id": payer}}
        | extra,
    }


def receipt(
    item: str,
    num: int = 2,
    payer: int = 1,
    refund: bool = False,
    charge: str = "receipt-1",
    **extra: Any,
) -> dict[str, Any]:
    field = "refunded_payment" if refund else "successful_payment"
    return {
        "update_id": num,
        "message": {
            "from": {"id": payer},
            "chat": {"id": payer, "type": "private"},
            "date": int(time.time()),
            field: terms(item) | {"telegram_payment_charge_id": charge} | extra,
        },
    }


def post(client: httpx.Client, body: dict[str, Any], expected: int = 200) -> None:
    cfg = settings()
    assert cfg.webhook_secret and cfg.mode == "test"
    result = client.post(
        WEBHOOK,
        json=body,
        headers={"X-Telegram-Bot-Api-Secret-Token": cfg.webhook_secret.get_secret_value()},
    )
    assert result.status_code == expected, result.text


def count(db: Conn, kind: str) -> int:
    return int(one(db, "SELECT count(*) n FROM star_event WHERE outcome=%s", (kind,))["n"])


def test_payer_terms_invoice_immutability_expiry_and_cancellation(
    client: httpx.Client, db: Conn
) -> None:
    account(client, 1)
    config = client.get(BILL).json()
    assert config["mode"] == "simulated" and config["price"] == PRICE
    for bad in (
        {"accepted": False},
        {"terms": "earlier"},
        {"amount": 1},
        {"currency": "USD"},
        {"amount": True},
    ):
        assert client.post(INVOICE, json=order() | bad).status_code in (409, 422)
    body = order()
    with ThreadPoolExecutor(2) as pool:
        pair = list(pool.map(lambda _: client.post(INVOICE, json=body), range(2)))
    assert all(x.status_code == 201 for x in pair)
    item = pair[0].json()["id"]
    assert pair[1].json()["id"] == item
    assert client.post(INVOICE, json=order()).status_code == 409
    with pytest.raises(psycopg.Error):
        db.execute("UPDATE invoice_intent SET amount=1 WHERE id=%s", (item,))
    url = f"{INVOICE}/{item}/cancel"
    with other() as b, other() as email:
        account(b, 2)
        assert b.post(url).status_code == 404
        assert b.get(BILL).json()["recent"] == []
        assert (
            b.post(
                HELP, json={"key": str(uuid4()), "body": "Чужой счёт", "invoice_id": item}
            ).status_code
            == 404
        )
        challenge = email_proof(email)
        assert email.post(API + "/auth/web", json=challenge | {"registration": REG}).is_success
        assert email.post(INVOICE, json=order()).status_code == 403
    assert client.post(url).is_success
    post(client, checkout(item))
    assert count(db, "declined") == 1
    post(client, receipt(item))
    assert not client.get(BILL).json()["active"]
    assert count(db, "unapproved") == 1
    # Insert an already expired immutable snapshot without altering production time checks.
    stale = str(uuid4())
    db.execute(
        """INSERT INTO invoice_intent(id,account_id,payer,mode,network,payload,sku,amount,currency,days,terms,created_at,expires,status)
         SELECT %s,account_id,payer,mode,network,%s,sku,amount,currency,days,terms,now()-interval '20 min',now()-interval '5 min','open' FROM invoice_intent WHERE id=%s""",
        (stale, terms(stale)["invoice_payload"], item),
    )
    post(client, checkout(stale, 3))
    assert count(db, "declined") == 2
    assert buy(client) != stale


def test_secret_precheckout_time_and_invalid_updates(client: httpx.Client, db: Conn) -> None:
    account(client, 1)
    item = buy(client)
    assert client.post(WEBHOOK, json=checkout(item)).status_code == 403
    assert (
        client.post(
            WEBHOOK, headers={"X-Telegram-Bot-Api-Secret-Token": "bad"}, json={}
        ).status_code
        == 403
    )
    post(client, checkout(item, total_amount=True), 422)
    post(client, checkout(item, total_amount="149"), 422)
    bad_checks: list[dict[str, Any]] = [
        {"payer": 2},
        {"currency": "RUB"},
        {"total_amount": 1},
        {"invoice_payload": "unknown"},
    ]
    for n, bad in enumerate(bad_checks, 10):
        post(client, checkout(item, n, **bad))
    assert count(db, "declined") == 4
    assert client.get(BILL).json()["recent"][0]["status"] == "open"
    start = time.monotonic()
    post(client, checkout(item))
    assert time.monotonic() - start < 10
    post(client, checkout(item))
    assert count(db, "accepted") == 1
    assert not client.get(BILL).json()["active"]
    assert client.post(f"{INVOICE}/{item}/cancel").status_code == 409
    bad_receipts: list[dict[str, Any]] = [
        {"payer": 2},
        {"currency": "USD"},
        {"total_amount": 1},
        {"is_recurring": True},
        {"invoice_payload": "stolen"},
    ]
    for n, invalid in enumerate(bad_receipts, 20):
        post(client, receipt(item, n, **invalid))
    assert count(db, "conflict") == 4 and count(db, "unmatched") == 1
    assert not client.get(BILL).json()["active"]
    post(client, receipt(item, 20))
    assert one(db, "SELECT 1 FROM payment_issue WHERE reason='changed_replay'")
    post(
        client,
        {
            "update_id": 7,
            "message": {
                "chat": {"id": 1, "type": "private"},
                "from": {"id": 1},
                "date": int(time.time()),
                "text": "/paysupport",
            },
        },
    )
    assert one(db, "SELECT 1 FROM star_event WHERE kind='paysupport'")


def test_duplicate_paid_filter_access_and_refund(client: httpx.Client, db: Conn) -> None:
    uid = account(client, 1)
    animal = pet(client)
    item = buy(client)
    body = {
        "key": str(uuid4()),
        "pet_id": animal,
        "goal": "friendship",
        "size": "large",
        "local": True,
        "name": "Соседи",
        "breed": "lab",
    }
    assert client.post(FILTERS, json=body).status_code == 403
    post(client, checkout(item))
    event = receipt(item)
    with ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                lambda data: post(client, data), [event, event, receipt(item, 4), receipt(item, 5)]
            )
        )
    assert count(db, "paid") == 1
    assert (
        one(db, "SELECT count(*) n FROM star_payment WHERE valid_until=paid_at+interval '30 days'")[
            "n"
        ]
        == 1
    )
    post(client, receipt(item, 6, charge="unexpected-extra"))
    assert count(db, "conflict") == 1
    assert client.get(BILL).json()["active"]
    assert client.post(INVOICE, json=order()).status_code == 409
    saved = client.post(FILTERS, json=body)
    assert saved.status_code == 201, saved.text
    assert client.get(FILTERS).json()[0]["name"] == "Соседи"
    with other() as b:
        account(b, 2)
        assert (
            client.post(FILTERS, json=body | {"key": str(uuid4()), "pet_id": pet(b)}).status_code
            == 404
        )
        assert b.get(FILTERS).status_code == 403
        assert b.delete(FILTERS + "/" + saved.json()["id"]).status_code == 404
    assert client.put(f"{INVOICE}/{item}/access", json={"enabled": False}).is_success
    assert client.get(FILTERS).status_code == 403
    assert client.put(f"{INVOICE}/{item}/access", json={"enabled": True}).is_success
    assert client.get(BILL).json()["active"]
    post(client, receipt(item, 7, refund=True, payer=2))
    assert client.get(BILL).json()["active"]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda n: post(client, receipt(item, n, refund=True)), (8, 9)))
    post(client, receipt(item, 10))
    assert not client.get(BILL).json()["active"]
    assert client.get(FILTERS).status_code == 403
    assert one(db, "SELECT count(*) n FROM star_refund")["n"] == 1
    with pytest.raises(psycopg.Error):
        db.execute("DELETE FROM star_payment")
    with pytest.raises(psycopg.Error):
        db.execute("DELETE FROM star_event")
    data = client.get(API + "/me/export").json()["records"]
    assert data["billing"][0]["refunded_at"] and data["saved_filters"]
    assert client.post(API + "/me/deletion", json={"confirm": True}).is_success
    assert (
        one(db, "SELECT account_id FROM invoice_intent WHERE id=%s", (item,))["account_id"] is None
    )
    assert one(db, "SELECT count(*) n FROM saved_filter WHERE account_id=%s", (uid,))["n"] == 0


def test_refund_first_unknown_and_racing_settlement(client: httpx.Client, db: Conn) -> None:
    account(client, 1)
    item = buy(client)
    post(client, checkout(item))
    post(client, receipt(item, 2, refund=True))
    post(client, receipt(item, 3))
    assert count(db, "refund_first") == 1
    assert not client.get(BILL).json()["active"]
    assert one(db, "SELECT count(*) n FROM star_payment")["n"] == 1
    next_item = buy(client)
    post(client, checkout(next_item, 4))
    post(client, receipt(str(uuid4()), 5, refund=True, charge="unknown"))
    post(client, receipt(next_item, 6, charge="unknown"))
    assert not client.get(BILL).json()["active"]
    assert one(db, "SELECT count(*) n FROM payment_issue")["n"] >= 2
    with ThreadPoolExecutor(2) as pool:
        list(
            pool.map(
                lambda n: post(client, receipt(next_item, n, charge="race", refund=n == 8)), (7, 8)
            )
        )
    assert client.get(BILL).json()["recent"][0]["status"] == "refunded"
    assert not client.get(BILL).json()["active"]


def prepared(client: httpx.Client, support: httpx.Client, item: str) -> str:
    post(client, checkout(item))
    post(client, receipt(item))
    res = client.post(
        HELP, json={"key": str(uuid4()), "invoice_id": item, "body": "Тестовый запрос возврата"}
    )
    assert res.status_code == 201, res.text
    case = str(res.json()["id"])
    assert support.get(STAFF + "/help").json()[0]["paid"]
    assert support.put(
        STAFF + "/help/" + case,
        json={"prepare": True, "message": "Проверяем запрос", "reason": "QA review"},
    ).is_success
    return case


def test_support_separation_and_refund_idempotency(client: httpx.Client, db: Conn) -> None:
    account(client, 1)
    with other() as support, other() as admin, other() as mod, other() as b:
        staff(admin, db, 4, "admin")
        staff(support, db, 5, "support")
        staff(mod, db)
        account(b, 6)
        item = buy(client)
        case = prepared(client, support, item)
        url = STAFF + "/help/" + case + "/refund"
        body = {"amount": PRICE, "reason": "QA decision", "approved": True}
        assert (
            client.get(STAFF + "/help").status_code == mod.get(STAFF + "/help").status_code == 403
        )
        assert b.get(HELP).json() == []
        assert support.post(url, json=body).status_code == 403
        assert admin.post(url, json=body | {"amount": 1}).status_code == 409
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: admin.post(url, json=body), range(2)))
        assert all(v.status_code == 200 for v in results)
        assert admin.post(url, json=body).json()["status"] == "refunded"
        assert one(db, "SELECT count(*) n FROM staff_audit WHERE action='refund.submit'")["n"] == 1
        assert client.get(HELP).json()[0]["status"] == "refunded"
        assert not client.get(BILL).json()["active"]
        post(client, receipt(item, 9, refund=True))
        assert one(db, "SELECT count(*) n FROM star_refund")["n"] == 1
        assert (
            support.post(STAFF + "/reconcile", json={"offset": 0, "reason": "QA scan"}).status_code
            == 403
        )
        assert (
            admin.post(STAFF + "/reconcile", json={"offset": 0, "reason": "QA scan"}).json()[
                "examined"
            ]
            == 0
        )


def test_uncertain_refund_requires_evidence(
    client: httpx.Client, db: Conn, monkeypatch: pytest.MonkeyPatch
) -> None:
    account(client, 1)
    with other() as support, other() as admin:
        staff(admin, db, 4, "admin")
        staff(support, db, 5, "support")
        item = buy(client)
        case = prepared(client, support, item)
        manager = Member.model_validate(admin.get(API + "/session").json()["user"])
        attempts: list[str] = []

        def uncertain(payer: int, charge: str) -> None:
            assert payer == 1 and charge == "receipt-1"
            attempts.append(charge)
            raise bot.BotUnavailable

        monkeypatch.setattr(bot, "refund", uncertain)
        body = payhelp.Authorize(approved=True, reason="QA decision", amount=PRICE)
        assert payhelp.confirm(db, manager, UUID(case), body) == "uncertain"
        assert payhelp.confirm(db, manager, UUID(case), body) == "uncertain"
        assert attempts == ["receipt-1"]
        assert client.get(BILL).json()["active"]
        partner = {
            "type": "user",
            "transaction_type": "invoice_payment",
            "user": {"id": 1},
            "invoice_payload": terms(item)["invoice_payload"],
        }
        raw = {"id": "receipt-1", "date": int(time.time()), "amount": PRICE}
        entries = [raw | {"source": partner}, raw | {"receiver": partner}]
        assert payhelp.examine(db, entries, 0).recorded == 2
        assert payhelp.examine(db, entries, 0).recorded == 0
        assert not client.get(BILL).json()["active"]
        assert client.get(HELP).json()[0]["status"] == "refunded"
        issue = admin.get(STAFF + "/issues").json()[0]
        assert issue["reason"] == "uncertain"
        closure = {"reference": "QA-EVIDENCE", "reason": "Provider refund seen"}
        assert admin.post(STAFF + "/issues/" + issue["id"] + "/resolve", json=closure).is_success
        assert admin.get(STAFF + "/issues").json() == []


def test_precheckout_budget_failure(
    client: httpx.Client, db: Conn, monkeypatch: pytest.MonkeyPatch
) -> None:
    account(client, 1)
    item = buy(client)
    query = stars.PreCheck.model_validate(checkout(item)["pre_checkout_query"])
    calls: list[bool] = []

    def answer(ref: str, accepted: bool, seconds: float) -> None:
        calls.append(accepted)
        assert not accepted and seconds < 0
        raise bot.BotUnavailable

    monkeypatch.setattr(bot, "answer", answer)
    result = stars.precheck(db, query, "late", "fingerprint", time.monotonic() - 10)
    assert result == "uncertain" and calls == [False]
    assert client.get(BILL).json()["recent"][0]["status"] == "open"


def test_external_adapter_contract() -> None:
    cfg = Settings.model_validate(
        settings().model_dump()
        | {
            "mode": "staging",
            "origin": "https://pilot.example.test",
            "mailbox": None,
            "approval": "QA-OPERATOR",
            "welfare_approval": "QA",
            "catalog_approval": "QA",
            "billing": "telegram",
            "payment_terms": "qa-terms",
            "billing_approval": "QA",
            "checkout_users": "1",
        }
    )

    def send(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST" and request.url.host == "api.telegram.org"
        assert request.url.path.endswith("/test/answerPreCheckoutQuery")
        assert json.loads(request.content) == {"ok": False}
        return httpx.Response(200, json={"ok": True, "result": True})

    assert (
        asyncio.run(
            bot.exchange(cfg, "answerPreCheckoutQuery", {"ok": False}, 2, httpx.MockTransport(send))
        )
        is True
    )
    for response in (
        httpx.Response(200, json={"ok": False, "description": "unavailable"}),
        httpx.Response(302, headers={"Location": "https://example.test"}),
    ):

        def bad(request: httpx.Request, response: httpx.Response = response) -> httpx.Response:
            return response

        with pytest.raises(bot.BotUnavailable):
            asyncio.run(bot.exchange(cfg, "refundStarPayment", {}, 2, httpx.MockTransport(bad)))


def test_staging_evidence_and_paused_sales(
    client: httpx.Client, db: Conn, monkeypatch: pytest.MonkeyPatch
) -> None:
    from zooffer.drill import check_receipt
    from zooffer.unpaid import release

    account(client, 1)
    item = buy(client)
    post(client, checkout(item))
    assert not release(db, UUID(item), "NO-EVIDENCE")
    assert not check_receipt(db, UUID(item), False)
    post(client, receipt(item))
    assert check_receipt(db, UUID(item), False)
    assert not check_receipt(db, UUID(item), True)
    paused = settings().model_copy(update={"pause_checkout": True})
    monkeypatch.setattr(stars, "settings", lambda: paused)
    assert not stars.permitted(1)
    assert client.get(BILL).json()["active"]
    stale = str(uuid4())
    db.execute(
        """INSERT INTO invoice_intent(id,account_id,payer,mode,network,payload,sku,amount,currency,days,terms,created_at,expires,status)
         SELECT %s,account_id,payer,mode,network,%s,sku,amount,currency,days,terms,now()-interval '26 hours',now()-interval '25 hours','uncertain' FROM invoice_intent WHERE id=%s""",
        (stale, terms(stale)["invoice_payload"], item),
    )
    assert release(db, UUID(stale), "QA-STALE")
    assert not release(db, UUID(stale), "QA-STALE")
    assert (
        one(db, "SELECT action FROM staff_audit WHERE target=%s", (stale,))["action"]
        == "invoice.no_debit"
    )
