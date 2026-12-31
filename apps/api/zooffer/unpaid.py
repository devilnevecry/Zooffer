"""Close a stalled pre-check only after an operator confirms there was no debit."""

import argparse
from uuid import UUID

from .db import Conn, first, make_pool


def release(db: Conn, item: UUID, reference: str) -> bool:
    locked = first(
        db,
        """SELECT id FROM invoice_intent WHERE id=%s AND status IN ('prechecked','uncertain')
        AND expires<now()-interval '24 hours' FOR UPDATE""",
        (item,),
    )
    if not locked or first(
        db,
        """SELECT 1 FROM star_event WHERE invoice_id=%s AND kind IN ('payment','refund','reconcile')""",
        (item,),
    ):
        return False
    db.execute("UPDATE invoice_intent SET status='expired' WHERE id=%s", (item,))
    db.execute(
        """INSERT INTO staff_audit(actor_role,action,target,reason) VALUES ('operator','invoice.no_debit',%s,%s)""",
        (str(item), reference),
    )
    return True


def main() -> None:
    import re

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("invoice", type=UUID)
    parser.add_argument("--verified-no-debit", required=True, metavar="EVIDENCE_ID")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{4,48}", args.verified_no_debit):
        parser.error("Use a restricted reference, without customer data")
    with make_pool() as pool, pool.connection() as db:
        if not release(db, args.invoice, args.verified_no_debit):
            raise SystemExit(
                "Record ineligible. Require 24 hours since expiry and no settlement evidence"
            )
    print("Stalled invoice closed and audited")


if __name__ == "__main__":
    main()
