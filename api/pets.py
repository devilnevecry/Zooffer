from datetime import date
from io import BytesIO
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Body, HTTPException, Response
from PIL import Image, UnidentifiedImageError
from pydantic import Field

from .auth import Input, User, audit, reveal, seal, staff
from .db import DB, Conn, Row, require

router = APIRouter()
Breed = Literal[
    "dog_labrador",
    "dog_corgi",
    "dog_spitz",
    "dog_other",
    "cat_british",
    "cat_maine",
    "cat_siberian",
    "cat_other",
]


class Pet(Input):
    name: str = Field(pattern=r"^[\p{L} -]{1,32}$")
    breed: Breed
    sex: Literal["f", "m"]
    intact: bool
    friendship: bool
    breeding: bool
    # JSON dates arrive as strings in FastAPI
    born: date = Field(strict=False, ge=date(1900, 1, 1))


def values(p: Pet) -> tuple[object, ...]:
    return (p.name, p.breed, p.born, p.sex, p.intact, p.friendship, p.breeding)


@router.post("/pets")
def create(p: Pet, c: DB, u: User) -> Row:
    return require(
        c.execute(
            "insert into pets(name,breed,born,sex,intact,friendship,breeding,owner) values(%s,%s,%s,%s,%s,%s,%s,%s) returning *",
            (*values(p), u["id"]),
        ).fetchone()
    )


@router.get("/pets")
def pets(c: DB, u: User) -> list[Row]:
    return c.execute(
        """select p.*, (select jsonb_object_agg(kind,jsonb_build_object('id',id,'state',state)) from media where pet=p.id) as files
 from pets p where owner=%s order by updated desc""",
        (u["id"],),
    ).fetchall()


def revoke(c: Conn, pet: UUID) -> None:
    c.execute("delete from votes where src=%s or dst=%s", (pet, pet))
    c.execute(
        "update matches set closed=now() where closed is null and %s in (a,b)", (pet,)
    )


@router.put("/pets/{pet}")
def change(pet: UUID, p: Pet, c: DB, u: User) -> Row:
    row = require(
        c.execute(
            """update pets set name=%s,breed=%s,born=%s,sex=%s,intact=%s,friendship=%s,breeding=%s,
 reviewed=false,rejected=false,updated=now() where id=%s and owner=%s returning *""",
            (*values(p), pet, u["id"]),
        ).fetchone()
    )
    revoke(c, pet)
    c.execute(
        "update media set state='pending',revision=null,lineage=null where pet=%s and kind='proof'",
        (pet,),
    )
    return row


@router.delete("/pets/{pet}")
def remove(pet: UUID, c: DB, u: User) -> None:
    require(
        c.execute(
            "delete from pets where id=%s and owner=%s returning id", (pet, u["id"])
        ).fetchone()
    )


def sanitize(data: bytes) -> bytes:
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as im:
            if im.width * im.height > 8_000_000 or getattr(im, "is_animated", False):
                raise ValueError
            im.thumbnail((1600, 1600))
            target = BytesIO()
            im.convert("RGB").save(target, "JPEG", quality=87, exif=b"")
            return target.getvalue()
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        ValueError,
        SyntaxError,
    ):
        raise HTTPException(422, "image")


@router.post("/pets/{pet}/media")
def upload(
    pet: UUID,
    kind: Literal["photo", "proof", "vault"],
    c: DB,
    u: User,
    data: Annotated[bytes, Body(media_type="application/octet-stream")],
) -> Row:
    require(
        c.execute(
            "select id from pets where owner=%s and id=%s for update", (u["id"], pet)
        ).fetchone()
    )
    encrypted = seal(sanitize(data), kind)
    c.execute("delete from media where kind=%s and pet=%s", (kind, pet))
    if kind == "proof":
        revoke(c, pet)
    return require(
        c.execute(
            "insert into media(pet,kind,encrypted) values(%s,%s,%s) returning id,state",
            (pet, kind, encrypted),
        ).fetchone()
    )


@router.get("/media/{file}")
def download(file: UUID, c: DB, u: User) -> Response:
    row = require(
        c.execute(
            "select m.*,p.owner from media m join pets p on p.id=m.pet where m.id=%s",
            (file,),
        ).fetchone()
    )
    if row["owner"] != u["id"]:
        if row["kind"] == "vault" or row["state"] != "pending":
            raise HTTPException(404, "missing")
        staff(u)
        audit(c, u, "inspect", file, "pending review")
    return Response(reveal(row["encrypted"], row["kind"]), media_type="image/jpeg")


@router.delete("/media/{file}")
def discard(file: UUID, c: DB, u: User) -> None:
    row = require(
        c.execute(
            "delete from media using pets where media.pet=pets.id and media.id=%s and pets.owner=%s returning media.pet,media.kind",
            (file, u["id"]),
        ).fetchone()
    )
    if row["kind"] == "proof":
        revoke(c, row["pet"])
