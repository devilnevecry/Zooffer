"""Offline, host-admin-only role assignment. Never runs at startup."""

import argparse
import getpass

import pyotp

from .auth import seal
from .db import pool


def run() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "account", help="Account UUID from the operator-verified identity"
    )
    parser.add_argument("role", choices=["moderator", "support", "revoke"])
    args = parser.parse_args()
    role = None if args.role == "revoke" else args.role
    key = None
    if role:
        secret = getpass.getpass(
            "Enter a fresh TOTP secret from the approved vault: "
        ).strip()
        if len(secret) < 32 or not pyotp.TOTP(secret).verify(
            getpass.getpass("Current six-digit code: ")
        ):
            raise SystemExit("TOTP not verified")
        key = seal(secret.encode(), "otp")
    with pool, pool.connection() as c:
        if not c.execute(
            "update accounts set staff=%s,otp=%s,last_step=null where id=%s returning id",
            (role, key, args.account),
        ).fetchone():
            raise SystemExit("Unknown account")
        c.execute("delete from sessions where owner=%s", (args.account,))
        c.execute(
            "insert into audit(action,subject,reason) values('provision',%s,%s)",
            (args.account, args.role),
        )


if __name__ == "__main__":
    run()
