import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_identity import signed


@pytest.mark.parametrize("first", [True, False])
def test_ledger(client, db, monkeypatch, first):
    monkeypatch.setenv("TEST_XTR", "99")
    a = client()
    assert (
        a.post(
            "auth/telegram",
            json={"raw": signed(18), "agree": True, "adult": True, "area": "center"},
        ).status_code
        == 200
    )
    invoice = a.post("billing/invoice").json()
    url = "webhook/telegram"
    assert a.post(url, json={}).status_code == 403

    def hook(ident, **data):
        r = a.post(
            url,
            json={"update_id": ident, **data},
            headers={"X-Telegram-Bot-Api-Secret-Token": os.environ["WEBHOOK_SECRET"]},
        )
        assert r.status_code == 200
        return r.json()["ok"]

    info = {"currency": "XTR", "invoice_payload": invoice["id"], "total_amount": 99}

    def check(n, **overrides):
        return hook(
            n, pre_checkout_query=info | {"from": {"id": 18}, "id": str(n)} | overrides
        )

    assert not check(1, total_amount=1)
    assert not check(2, currency="USD")
    assert not check(3, **{"from": {"id": 1}})
    before = time.monotonic()
    assert check(4) and check(4) and time.monotonic() - before < 10

    def receipt(n, refund=False, **overrides):
        return hook(
            n,
            message={
                "date": int(time.time()) + 1,
                "from": {"id": 18},
                "refunded_payment" if refund else "successful_payment": info
                | {"telegram_payment_charge_id": "A"}
                | overrides,
            },
        )

    if first:
        assert receipt(5, True)
    with ThreadPoolExecutor(3) as pool:
        assert all(pool.map(receipt, [6, 6, 7]))
    assert bool(a.get("me").json()["until"]) != first
    assert receipt(8, True)
    assert not a.get("me").json()["until"]
    assert receipt(9, True, invoice_payload="missing", telegram_payment_charge_id="B")
    assert db.execute("select count(*) as n from ledger").fetchone()["n"] == 3
