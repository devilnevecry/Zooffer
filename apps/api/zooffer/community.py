"""District feed, moderated threads and groups. Private scopes are checked on every projection."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field, StrictBool

from .auth import Current, Member
from .base import Input, Ok
from .content import State, missing, new_key, own, publish, revise
from .db import Conn, Database, Row, first, one, rows, sql
from .media import image_response
from .security import digest
from .trust import block, report

router = APIRouter()
type Category = Literal["post", "question", "story"]


class Created(BaseModel):
    id: UUID


class GroupInput(Input):
    key: UUID
    title: str = Field(min_length=2, max_length=80)
    rules: str = Field(min_length=3, max_length=700)
    breed: str | None = None
    private: StrictBool


class Group(Created):
    title: str
    rules: str
    breed: str | None
    private: bool
    state: State
    mine: bool
    joined: bool
    waiting: bool
    members: int


GROUPS = """SELECT c.*, p.title,p.body AS rules,p.state,p.owner_id=%s AS mine,coalesce(m.active,false) AS joined,
    (m.active IS FALSE) AS waiting,(SELECT count(*) FROM membership WHERE community_id=c.id AND active) AS members
    FROM community c JOIN publication p ON p.id=c.id JOIN account a ON a.id=p.owner_id
    LEFT JOIN membership m ON m.community_id=c.id AND m.member=%s
    WHERE a.city=%s AND NOT a.suspended AND NOT blocked(a.id,%s) AND (p.state='published' OR p.owner_id=%s) """


def group_data(db: Conn, user: Member, item: UUID) -> Group:
    r = first(db, GROUPS + "AND c.id=%s", (user.id, user.id, user.city, user.id, user.id, item))
    if not r:
        missing()
    return Group(**r)


@router.post("/groups", status_code=201)
def create_group(body: GroupInput, user: Current, db: Database) -> Created:
    item, new = new_key(db, user, "group", body.key, body)
    if new:
        publish(db, user, item, "group", title=body.title, body=body.rules)
        db.execute("INSERT INTO community VALUES(%s,%s,%s)", (item, body.breed, body.private))
        db.execute(
            "INSERT INTO membership(community_id,member,active) VALUES(%s,%s,true)", (item, user.id)
        )
    return Created(id=item)


@router.get("/groups")
def groups(
    user: Current, db: Database, cursor: UUID | None = None, breed: str | None = None
) -> list[Group]:
    return [
        Group(**r)
        for r in rows(
            db,
            GROUPS
            + "AND (%s::uuid IS NULL OR c.id>%s) AND (%s::text IS NULL OR c.breed=%s) ORDER BY c.id LIMIT 50",
            (user.id, user.id, user.city, user.id, user.id, cursor, cursor, breed, breed),
        )
    ]


@router.get("/groups/{item}")
def group(item: UUID, user: Current, db: Database) -> Group:
    return group_data(db, user, item)


@router.delete("/groups/{item}")
def delete_group(item: UUID, user: Current, db: Database) -> Ok:
    own(db, user, item, "group")
    db.execute("DELETE FROM publication WHERE id=%s", (item,))
    return Ok()


class Toggle(Input):
    enabled: StrictBool


@router.put("/groups/{item}/membership")
def join(item: UUID, body: Toggle, user: Current, db: Database) -> Group:
    info = group_data(db, user, item)
    if info.mine or info.state != "published":
        raise HTTPException(409, "conflict")
    if body.enabled:
        db.execute(
            "INSERT INTO membership(community_id,member,active) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
            (item, user.id, not info.private),
        )
    else:
        db.execute("DELETE FROM membership WHERE community_id=%s AND member=%s", (item, user.id))
    return group_data(db, user, item)


class Applicant(Created):
    created_at: datetime
    alias: str


def alias(actor: UUID) -> str:
    return digest("community", str(actor))[:6]


@router.get("/groups/{item}/requests")
def applicants(item: UUID, user: Current, db: Database) -> list[Applicant]:
    own(db, user, item, "group")
    return [
        Applicant(**r, alias=alias(r["member"]))
        for r in rows(
            db,
            """SELECT * FROM membership WHERE community_id=%s AND NOT active AND NOT blocked(member,%s)
           ORDER BY created_at,id LIMIT 50""",
            (item, user.id),
        )
    ]


@router.put("/groups/{item}/requests/{entry}")
def admit(item: UUID, entry: UUID, body: Toggle, user: Current, db: Database) -> Ok:
    own(db, user, item, "group")
    if body.enabled:
        r = first(
            db,
            "UPDATE membership SET active=true WHERE community_id=%s AND id=%s AND NOT blocked(member,%s) RETURNING id",
            (item, entry, user.id),
        )
    else:
        r = first(
            db,
            "DELETE FROM membership WHERE community_id=%s AND id=%s AND member<>%s RETURNING id",
            (item, entry, user.id),
        )
    if not r:
        missing()
    return Ok()


class PostEdit(Input):
    body: str = Field(min_length=1, max_length=2500)
    media_id: UUID | None = None
    pet_id: UUID | None = None


class PostCreate(PostEdit):
    key: UUID
    group_id: UUID | None = None
    category: Category


class PostUpdate(PostEdit):
    revision: int = Field(gt=0)


class Post(Created):
    author: str
    mine: bool
    title: str
    body: str
    state: State
    revision: int
    updated_at: datetime
    created_at: datetime
    category: Category
    group_id: UUID | None
    group_name: str | None
    pet_id: UUID | None
    photo: bool
    media_id: UUID | None
    expires: datetime | None
    reactions: int
    reacted: bool
    comments: int
    following: bool
    reason: str | None


def post_view(r: Row, user: Member) -> Post:
    mine = r["owner_id"] == user.id
    r["photo"] = r["media_id"] is not None
    if not mine:
        r["media_id"] = None
        r["pet_id"] = None
        r["reason"] = None
    return Post(**r, author=alias(r["owner_id"]), mine=mine)


POSTS = """SELECT pub.*,p.pet_id,p.category,p.expires,p.group_id,g.title AS group_name,
    (SELECT count(*) FROM reaction r WHERE r.post_id=pub.id AND NOT blocked(r.actor,%s)) AS reactions,
    EXISTS(SELECT 1 FROM reaction r WHERE r.post_id=pub.id AND actor=%s) AS reacted,
    (SELECT count(*) FROM comment c JOIN publication cp ON cp.id=c.id JOIN account ca ON ca.id=cp.owner_id
     WHERE c.post_id=pub.id AND cp.state='published' AND NOT ca.suspended AND NOT blocked(cp.owner_id,%s)) AS comments,
    EXISTS(SELECT 1 FROM follow WHERE follower=%s AND target=pub.owner_id) AS following
    FROM post p JOIN publication pub ON p.id=pub.id LEFT JOIN publication g ON p.group_id=g.id
    WHERE visible_post(pub.id,%s) """


def post_row(db: Conn, user: Member, item: UUID, writing: bool = False) -> Row:
    r = first(db, POSTS + "AND p.id=%s", (user.id,) * 5 + (item,))
    if not r:
        missing()
    if writing:
        if r["state"] != "published":
            raise HTTPException(409, "awaiting_review")
        group_write(db, user, r["group_id"])
    return r


def group_write(db: Conn, user: Member, group_id: UUID | None) -> None:
    if group_id:
        info = group_data(db, user, group_id)
        if not info.joined or info.state != "published":
            raise HTTPException(403, "join_required")


def pet_name(db: Conn, user: Member, pet_id: UUID | None) -> str:
    if not pet_id:
        return ""
    return str(own(db, user, pet_id, "pet")["title"])


@router.post("/posts", status_code=201)
def create_post(body: PostCreate, user: Current, db: Database) -> Created:
    item, new = new_key(db, user, "post", body.key, body)
    if new:
        group_write(db, user, body.group_id)
        story = body.category == "story"
        publish(
            db,
            user,
            item,
            "story" if story else "post",
            title=pet_name(db, user, body.pet_id),
            body=body.body,
            media_id=body.media_id,
        )
        db.execute(
            """INSERT INTO post(id,pet_id,group_id,category,expires)
        VALUES(%s,%s,%s,%s,CASE WHEN %s THEN now()+interval '24 hours' END)""",
            (item, body.pet_id, body.group_id, body.category, story),
        )
    return Created(id=item)


@router.patch("/posts/{item}")
def update_post(item: UUID, body: PostUpdate, user: Current, db: Database) -> Ok:
    r = post_row(db, user, item)
    if not r["owner_id"] == user.id or r["state"] == "closed":
        missing()
    group_write(db, user, r["group_id"])
    revise(
        db,
        user,
        item,
        r["kind"],
        body.revision,
        title=pet_name(db, user, body.pet_id),
        body=body.body,
        media_id=body.media_id,
    )
    db.execute("UPDATE post SET pet_id=%s WHERE id=%s", (body.pet_id, item))
    return Ok()


@router.delete("/posts/{item}")
def delete_post(item: UUID, user: Current, db: Database) -> Ok:
    if not first(
        db,
        "DELETE FROM publication WHERE id=%s AND owner_id=%s AND kind IN ('post','story') RETURNING id",
        (item, user.id),
    ):
        missing()
    return Ok()


@router.get("/feed")
def feed(
    user: Current,
    db: Database,
    tab: Literal["nearby", "following", "questions", "mine"] = "nearby",
    group_id: UUID | None = None,
    cursor: UUID | None = None,
    limit: int = Query(20, ge=1, le=50),
) -> list[Post]:
    if group_id and not first(db, "SELECT 1 WHERE visible_group(%s,%s)", (group_id, user.id)):
        missing()
    result = rows(
        db,
        sql(
            POSTS,
            """AND (%s::uuid IS NULL OR p.group_id=%s)
         AND (%s<>'following' OR EXISTS(SELECT 1 FROM follow WHERE follower=%s AND target=pub.owner_id))
         AND (%s<>'questions' OR p.category='question') AND (%s<>'mine' OR pub.owner_id=%s)
         AND (%s::uuid IS NULL OR (pub.created_at,pub.id)<(SELECT created_at,id FROM publication
              WHERE id=%s AND visible_post(id,%s))) ORDER BY pub.created_at DESC,pub.id DESC LIMIT %s""",
        ),
        (user.id,) * 5
        + (group_id, group_id, tab, user.id, tab, tab, user.id, cursor, cursor, user.id, limit),
    )
    return [post_view(r, user) for r in result]


@router.get("/posts/{item}")
def post(item: UUID, user: Current, db: Database) -> Post:
    return post_view(post_row(db, user, item), user)


@router.get("/posts/{item}/image", response_class=Response)
def post_image(item: UUID, user: Current, db: Database) -> Response:
    r = first(
        db,
        """SELECT m.sealed FROM publication p JOIN media m ON p.media_id=m.id
        WHERE p.id=%s AND visible_post(p.id,%s) AND m.purpose='photo'""",
        (item, user.id),
    )
    if not r:
        missing()
    return image_response(r["sealed"])


@router.put("/posts/{item}/reaction")
def react(item: UUID, body: Toggle, user: Current, db: Database) -> Ok:
    post_row(db, user, item, True)
    if body.enabled:
        db.execute(
            "INSERT INTO reaction(post_id,actor) VALUES(%s,%s) ON CONFLICT DO NOTHING",
            (item, user.id),
        )
    else:
        db.execute("DELETE FROM reaction WHERE post_id=%s AND actor=%s", (item, user.id))
    return Ok()


@router.put("/posts/{item}/follow")
def follow(item: UUID, body: Toggle, user: Current, db: Database) -> Ok:
    target = post_row(db, user, item, True)["owner_id"]
    if user.id == target:
        raise HTTPException(409, "conflict")
    if body.enabled:
        db.execute(
            "INSERT INTO follow(follower,target) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (user.id, target),
        )
    else:
        db.execute("DELETE FROM follow WHERE follower=%s AND target=%s", (user.id, target))
    return Ok()


class CommentInput(Input):
    key: UUID
    body: str = Field(min_length=1, max_length=1000)


class EditComment(Input):
    revision: int = Field(gt=0)
    body: str = Field(min_length=1, max_length=1000)


class Comment(Created):
    author: str
    mine: bool
    body: str
    state: State
    revision: int
    created_at: datetime
    updated_at: datetime


@router.post("/posts/{item}/comments", status_code=201)
def respond(item: UUID, body: CommentInput, user: Current, db: Database) -> Created:
    post_row(db, user, item, True)
    key, new = new_key(db, user, "comment:" + str(item), body.key, body)
    if new:
        publish(db, user, key, "comment", body=body.body)
        db.execute("INSERT INTO comment(id,post_id) VALUES (%s,%s)", (key, item))
    return Created(id=key)


@router.get("/posts/{item}/comments")
def comments(item: UUID, user: Current, db: Database, cursor: UUID | None = None) -> list[Comment]:
    post_row(db, user, item)
    data = rows(
        db,
        """SELECT p.* FROM publication p JOIN comment c ON c.id=p.id JOIN account a ON a.id=p.owner_id
        WHERE c.post_id=%s AND (p.state='published' OR p.owner_id=%s) AND NOT blocked(p.owner_id,%s) AND NOT a.suspended
        AND (%s::uuid IS NULL OR (p.created_at,p.id)<(SELECT created_at,id FROM publication WHERE id=%s))
        ORDER BY p.created_at DESC,p.id DESC LIMIT 50""",
        (item, user.id, user.id, cursor, cursor),
    )
    return [Comment(**r, author=alias(r["owner_id"]), mine=r["owner_id"] == user.id) for r in data]


@router.patch("/comments/{item}")
def edit_comment(item: UUID, body: EditComment, user: Current, db: Database) -> Ok:
    own(db, user, item, "comment", body.revision)
    parent = one(db, "SELECT post_id FROM comment WHERE id=%s", (item,))
    post_row(db, user, parent["post_id"], True)
    revise(db, user, item, "comment", body.revision, body=body.body)
    return Ok()


@router.delete("/comments/{item}")
def delete_comment(item: UUID, user: Current, db: Database) -> Ok:
    own(db, user, item, "comment")
    db.execute("DELETE FROM publication WHERE id=%s", (item,))
    return Ok()


class Concern(Input):
    action: Literal["block", "report"]
    reason: str = Field(max_length=300)


def raise_concern(db: Conn, user: Member, r: Row, body: Concern) -> None:
    if r["owner_id"] == user.id:
        missing()
    if body.action == "block":
        block(db, user.id, r["owner_id"])
    else:
        if len(body.reason) < 3:
            raise HTTPException(422, "invalid_input")
        report(
            db,
            user.id,
            r["owner_id"],
            r["id"],
            r["kind"],
            body.reason,
            r["title"] + " " + r["body"],
        )


@router.post("/community/{item}/flag")
def flag(item: UUID, body: Concern, user: Current, db: Database) -> Ok:
    r = first(
        db,
        """SELECT p.* FROM publication p LEFT JOIN comment c ON c.id=p.id
        WHERE p.id=%s AND p.state='published' AND NOT blocked(p.owner_id,%s) AND (
        visible_post(p.id,%s) OR visible_post(c.post_id,%s) OR visible_group(p.id,%s))""",
        (item, user.id, user.id, user.id, user.id),
    )
    if not r:
        missing()
    raise_concern(db, user, r, body)
    return Ok()
