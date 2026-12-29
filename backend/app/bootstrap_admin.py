"""Offline operator command; account must already exist. Never accepts secrets in CLI arguments."""

import argparse, os, json
from .auth import User
from .db import SessionLocal


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--user-id", type=int, required=True)
    a = p.parse_args()
    if not json.loads(os.getenv("ADMIN_TOTP_SECRETS", "{}")).get(str(a.user_id)):
        raise SystemExit(
            "Set that user's independent base32 TOTP secret in ADMIN_TOTP_SECRETS first"
        )
    with SessionLocal() as db:
        user = db.get(User, a.user_id)
        if not user:
            raise SystemExit("User not found")
        user.role = "admin"
        db.commit()
    print("Staff role set. Every staff action still requires MFA.")


if __name__ == "__main__":
    main()
