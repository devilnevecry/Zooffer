"""Read-only staging harness. No checkout, bot registration, outbound message or refund."""

import argparse
from uuid import UUID

from . import telegram_billing as bot
from .config import settings
from .db import Conn, checksums, first, installed, make_pool
from .http import WEBHOOK


def check_receipt(db: Conn, item: UUID, refunded: bool) -> bool:
    record = first(
        db,
        """SELECT i.status,i.mode,i.network,i.currency,i.amount,p.paid_at,p.valid_until,e.outcome,
        f.event_key AS reversal,h.prepared_by,h.submitted_by
        FROM invoice_intent i JOIN star_payment p ON p.invoice_id=i.id
        JOIN star_event e ON e.event_key=p.event_key
        LEFT JOIN star_refund f ON f.charge_hash=p.charge_hash
        LEFT JOIN pay_support h ON h.invoice_id=i.id AND h.status='refunded'
        WHERE i.id=%s AND i.prechecked_at IS NOT NULL AND i.prechecked_at<i.expires
        AND EXISTS(SELECT 1 FROM star_event q WHERE q.invoice_id=i.id AND q.kind='precheck' AND q.outcome='accepted')""",
        (item,),
    )
    if (
        not record
        or record["currency"] != "XTR"
        or record["mode"] != settings().billing
        or record["network"] != settings().bot_network
        or record["outcome"] != "paid"
    ):
        return False
    if refunded:
        return bool(
            record["status"] == "refunded"
            and record["reversal"]
            and record["prepared_by"]
            and record["submitted_by"]
            and record["submitted_by"] != record["prepared_by"]
        )
    return bool(
        record["status"] == "paid"
        and not record["reversal"]
        and (record["valid_until"] - record["paid_at"]).total_seconds() == 30 * 86400
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["preflight", "paid", "refunded"])
    parser.add_argument("--invoice", type=UUID)
    parser.add_argument("--provider-read", action="store_true")
    args = parser.parse_args()
    cfg = settings()
    if not (
        cfg.mode == "staging"
        and cfg.billing == "telegram"
        and cfg.billing_approval
        and cfg.checkout_users
    ):
        raise SystemExit("An approved staging allowlist and billing configuration are required")
    pool = make_pool()
    with pool, pool.connection() as db:
        db.execute("SET TRANSACTION READ ONLY")
        if installed(db) != checksums():
            raise SystemExit("Check migrations")
        if args.phase != "preflight" and (
            not args.invoice or not check_receipt(db, args.invoice, args.phase == "refunded")
        ):
            raise SystemExit("No matching evidence. Check the bot ledger and support case")
    if args.provider_read:
        try:
            info = bot.call("getMe", {})
            hook = bot.call("getWebhookInfo", {})
        except bot.BotUnavailable:
            raise SystemExit("Telegram read unavailable") from None
        if not (
            isinstance(info, dict)
            and info.get("is_bot") is True
            and isinstance(hook, dict)
            and hook.get("url") == cfg.origin + WEBHOOK
            and {"message", "pre_checkout_query"}.issubset(hook.get("allowed_updates", []))
        ):
            raise SystemExit("Review bot identity, exact webhook and explicit update types")
    print(
        "Staging evidence checked",
        args.phase,
        cfg.bot_network,
        "provider read" if args.provider_read else "database only",
    )


if __name__ == "__main__":
    main()
