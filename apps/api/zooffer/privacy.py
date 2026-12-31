"""Data rights. Construct exports by allowlist, never by reflecting database columns."""

from typing import Any

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, StrictBool

from .auth import Current, clear_cookie, consent, recent
from .base import Input, Locale, Ok
from .db import Database, rows
from .security import vault

router = APIRouter()


class Preferences(Input):
    notifications: StrictBool
    nearby_alerts: StrictBool
    locale: Locale


@router.put("/me/preferences")
def preferences(body: Preferences, user: Current, db: Database) -> Ok:
    db.execute(
        "UPDATE account SET nearby_alerts=%s,notifications=%s,locale=%s WHERE id=%s",
        (body.nearby_alerts, body.notifications, body.locale, user.id),
    )
    for purpose in ("nearby_alerts", "notifications"):
        if getattr(user, purpose) != getattr(body, purpose):
            consent(db, user.id, purpose, getattr(body, purpose))
    return Ok()


class Export(BaseModel):
    profile: dict[str, Any]
    records: dict[str, list[dict[str, Any]]]


@router.get("/me/export")
def export(user: Current, db: Database, response: Response) -> Export:
    recent(user)
    args = (user.id,)
    records = {
        "messages": rows(
            db, "SELECT id,conversation,body,created_at FROM message WHERE sender=%s", args
        ),
        "votes": rows(
            db,
            "SELECT source,target,goal,liked,vote.created_at FROM vote JOIN publication ON source=id WHERE owner_id=%s",
            args,
        ),
        "reports": rows(
            db, "SELECT id,reason,kind,created_at,resolved_at FROM report WHERE reporter=%s", args
        ),
        "shares": rows(
            db,
            "SELECT s.id,s.media_id,s.expires FROM document_share s JOIN media m ON m.id=s.media_id WHERE m.owner_id=%s",
            args,
        ),
        "identities": [
            {
                "provider": r["provider"],
                "value": vault().decrypt(r["sealed"]).decode(),
                "linked_at": r["linked_at"],
            }
            for r in rows(
                db, "SELECT provider,sealed,linked_at FROM identity WHERE account_id=%s", args
            )
        ],
        "consents": rows(
            db,
            "SELECT purpose,version,granted,created_at FROM consent WHERE account_id=%s ORDER BY created_at",
            args,
        ),
        "pets": rows(
            db, "SELECT p.* FROM pet p JOIN publication u ON p.id=u.id WHERE u.owner_id=%s", args
        ),
        "publications": rows(
            db,
            "SELECT id,title,body,kind,media_id,state,revision,created_at,updated_at,reviewed_at,reason FROM publication WHERE owner_id=%s",
            args,
        ),
        "proofs": rows(
            db,
            "SELECT e.pet_id,e.policy_id,e.status,e.reason,e.expires,e.checks,e.reviewed_at FROM proof e JOIN publication p ON p.id=e.pet_id WHERE p.owner_id=%s",
            args,
        ),
        "media": rows(
            db,
            "SELECT id,purpose,created_at,'/api/v1/media/'||id AS authenticated_download FROM media WHERE owner_id=%s",
            args,
        ),
        "groups": rows(
            db, "SELECT community_id,active,created_at FROM membership WHERE member=%s", args
        ),
        "reactions": rows(db, "SELECT post_id,created_at FROM reaction WHERE actor=%s", args),
        "following": rows(db, "SELECT target,created_at FROM follow WHERE follower=%s", args),
        "posts": rows(
            db, "SELECT p.* FROM post p JOIN publication x ON x.id=p.id WHERE x.owner_id=%s", args
        ),
        "comments": rows(
            db,
            "SELECT c.* FROM comment c JOIN publication x ON x.id=c.id WHERE x.owner_id=%s",
            args,
        ),
        "local": rows(
            db,
            "SELECT l.* FROM local_item l JOIN publication p ON l.id=p.id WHERE p.owner_id=%s",
            args,
        ),
        "rsvps": rows(db, "SELECT walk_id,created_at FROM rsvp WHERE account_id=%s", args),
        "sightings": [
            {
                "report": r["report_id"],
                "district": r["district"],
                "seen_at": r["seen_at"],
                "body": vault().decrypt(r["sealed"]).decode(),
            }
            for r in rows(db, "SELECT * FROM sighting WHERE witness=%s", args)
        ],
        "listings": rows(
            db,
            "SELECT l.id,l.district,l.category,l.organization,l.details,l.available,l.verified_until,l.revoked_at FROM listing l JOIN publication p ON p.id=l.id WHERE p.owner_id=%s",
            args,
        ),
        "requests": [
            {
                "id": r["id"],
                "listing": r["listing_id"],
                "slot": r["slot"],
                "state": r["state"],
                "channel": r["channel"],
                "body": vault().decrypt(r["sealed"]).decode()
                if r["requester"] == user.id
                else None,
            }
            for r in rows(
                db,
                "SELECT * FROM service_request WHERE requester=%s OR provider=%s",
                (user.id, user.id),
            )
        ],
        "request_notes": [
            {
                "request": r["request_id"],
                "created_at": r["created_at"],
                "body": vault().decrypt(r["sealed"]).decode(),
            }
            for r in rows(db, "SELECT * FROM request_note WHERE sender=%s", args)
        ],
        "saved_filters": rows(
            db,
            "SELECT id,pet_id,goal,name,breed,size,local FROM saved_filter WHERE account_id=%s",
            args,
        ),
        "billing": rows(
            db,
            """SELECT i.id,i.status,i.created_at,i.amount,i.days,i.terms,i.currency,i.paused,p.paid_at,p.valid_until,r.created_at AS refunded_at
         FROM invoice_intent i LEFT JOIN star_payment p ON i.id=p.invoice_id LEFT JOIN star_refund r ON r.invoice_id=i.id WHERE i.account_id=%s""",
            args,
        ),
        "support": [
            {
                "id": r["id"],
                "invoice_id": r["invoice_id"],
                "status": r["status"],
                "created_at": r["created_at"],
                "body": vault().decrypt(r["sealed"]).decode(),
                "reply": vault().decrypt(r["reply"]).decode() if r["reply"] else None,
            }
            for r in rows(db, "SELECT * FROM pay_support WHERE account_id=%s", args)
        ],
        "blocks": rows(db, "SELECT target_id,created_at FROM block WHERE owner_id=%s", args),
    }
    response.headers["Content-Disposition"] = 'attachment; filename="zooffer.json"'
    return Export(profile=user.model_dump(exclude={"fresh", "step_up"}), records=records)


class Delete(Input):
    confirm: StrictBool


@router.post("/me/deletion")
def delete(body: Delete, user: Current, db: Database, response: Response) -> Ok:
    recent(user)
    if not body.confirm:
        raise HTTPException(422, "confirmation_required")
    if user.role != "owner":
        raise HTTPException(409, "staff_release_required")
    db.execute(
        "DELETE FROM email_challenge WHERE subject_hash IN (SELECT subject_hash FROM identity WHERE account_id=%s)",
        (user.id,),
    )
    db.execute(
        "UPDATE invoice_intent SET status='cancelled',link=NULL WHERE account_id=%s AND status='open'",
        (user.id,),
    )
    db.execute(
        "UPDATE pay_support SET sealed=%s,reply=NULL WHERE account_id=%s",
        (vault().encrypt(b"erased"), user.id),
    )
    db.execute("DELETE FROM account WHERE id=%s", (user.id,))
    clear_cookie(response)
    return Ok()
