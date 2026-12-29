"""Offline enrollment. Keep the TOTP provisioning file outside the repository."""

import argparse
import os
from pathlib import Path
from uuid import UUID

import psycopg
import pyotp
from psycopg.rows import dict_row

from .config import settings
from .db import first
from .security import vault


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("account", type=UUID)
    parser.add_argument("role", choices=("admin", "moderator", "reviewer", "support", "owner"))
    parser.add_argument("--reason", required=True)
    parser.add_argument("--provision", type=Path)
    args = parser.parse_args()
    cfg = settings()
    if cfg.external and not cfg.approval:
        parser.error("operator approval required")
    if not args.reason.strip() or len(args.reason) > 140:
        parser.error("use an opaque ticket reference, 1–140 characters")
    os.umask(0o077)
    with psycopg.connect(cfg.database_url.get_secret_value(), row_factory=dict_row) as db:
        db.execute("SELECT pg_advisory_xact_lock(187423)")
        if not first(db, "SELECT id FROM account WHERE id=%s FOR UPDATE", (args.account,)):
            parser.error("unknown account")
        key = None
        if args.role != "owner":
            if not args.provision:
                parser.error("provide an exclusive, secure --provision file")
            secret = pyotp.random_base32()
            key = vault().encrypt(secret.encode())
            with args.provision.open("x") as f:
                f.write(
                    pyotp.TOTP(secret).provisioning_uri(str(args.account), issuer_name="Zooffer")
                )
        db.execute(
            "UPDATE account SET role=%s,mfa=%s,last_otp=-1 WHERE id=%s",
            (args.role, key, args.account),
        )
        db.execute("DELETE FROM web_session WHERE account_id=%s", (args.account,))
        db.execute(
            "INSERT INTO staff_audit(actor_role,action,target,reason) VALUES ('operator',%s,%s,%s)",
            ("enroll." + args.role, str(args.account), args.reason),
        )
    print("Role updated. Sessions revoked.")


if __name__ == "__main__":
    main()
