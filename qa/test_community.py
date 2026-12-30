from typing import Any
from uuid import uuid4

import httpx
from zooffer.db import Conn, one

from qa.helpers import API, account, approve, other, staff, upload


def submit(client: httpx.Client, **changes: Any) -> str:
    data = {"key": str(uuid4()), "category": "question", "body": "Где можно погулять?"} | changes
    res = client.post(API + "/posts", json=data)
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


def test_published_feed_and_comment_flow(client: httpx.Client, db: Conn) -> None:
    account(client, 1)
    client.put(
        API + "/me/preferences",
        json={"locale": "ru", "notifications": True, "nearby_alerts": False},
    )
    with other() as b, other() as mod:
        account(b, 2)
        staff(mod, db)
        item = submit(client, media_id=upload(client))
        path = API + "/posts/" + item
        assert b.get(API + "/feed").json() == []
        assert b.get(path).status_code == b.get(path + "/image").status_code == 404
        assert b.delete(path).status_code == 404
        assert b.patch(path, json={"revision": 1, "body": "Подмена"}).status_code == 404
        assert b.put(path + "/reaction", json={"enabled": True}).status_code == 404
        approve(mod, item)
        assert b.get(path + "/image").status_code == 200
        assert b.get(path).json()["media_id"] is None
        for action in ("reaction", "follow", "reaction"):
            assert b.put(path + "/" + action, json={"enabled": True}).is_success
        assert b.get(API + "/feed?tab=following").json()[0]["reactions"] == 1
        assert b.get(API + "/feed?tab=questions").json()[0]["following"]
        assert (
            b.post(
                path + "/comments", json={"key": str(uuid4()), "body": "<script>alert(1)</script>"}
            ).status_code
            == 422
        )
        answer = {"key": str(uuid4()), "body": "В парке"}
        comment = b.post(path + "/comments", json=answer).json()["id"]
        assert b.post(path + "/comments", json=answer).json()["id"] == comment
        assert client.get(path + "/comments").json() == []
        assert client.get(API + "/notifications").json() == []
        approve(mod, comment)
        assert client.get(API + "/notifications").json()[0]["target"] == item
        assert client.post(API + "/notifications/read").is_success
        assert client.get(API + "/notifications").json()[0]["seen_at"]
        reply = client.get(path + "/comments").json()[0]
        assert reply["body"] == "В парке" and not reply["mine"]
        comment_url = API + "/comments/" + comment
        assert client.delete(comment_url).status_code == 404
        edit = {"body": "У сквера", "revision": 1}
        assert b.patch(comment_url, json=edit).status_code == 200
        assert b.patch(comment_url, json=edit).status_code == 409
        assert client.get(path + "/comments").json() == []
        approve(mod, comment, 2)
        assert client.get(path + "/comments").json()[0]["updated_at"] > reply["updated_at"]
        assert client.patch(path, json=edit).is_success
        assert b.get(path).status_code == 404
        approve(mod, item, 2)
        assert b.get(path).json()["body"] == "У сквера"
        assert client.delete(path).is_success
        assert b.get(path).status_code == 404
        assert one(db, "SELECT count(*) AS n FROM publication WHERE id=%s", (comment,))["n"] == 0


def test_private_group_access(client: httpx.Client, db: Conn) -> None:
    account(client, 3)
    with other() as b, other() as mod:
        account(b, 4)
        staff(mod, db)
        group = client.post(
            API + "/groups",
            json={
                "key": str(uuid4()),
                "title": "Соседи",
                "rules": "Без рекламы",
                "private": True,
                "breed": "lab",
            },
        ).json()["id"]
        url = API + "/groups/" + group
        assert b.get(url).status_code == 404
        approve(mod, group)
        item = submit(client, group_id=group, media_id=upload(client))
        approve(mod, item)
        path = API + "/posts/" + item
        assert b.get(path).status_code == 404
        assert (
            b.post(
                API + "/posts",
                json={"key": str(uuid4()), "category": "post", "body": "Тест", "group_id": group},
            ).status_code
            == 403
        )
        assert b.put(url + "/membership", json={"enabled": True}).json()["waiting"]
        assert b.get(API + "/feed?group_id=" + group).status_code == 404
        assert b.get(url + "/requests").status_code == 404
        entry = client.get(url + "/requests").json()[0]["id"]
        assert client.put(url + "/requests/" + entry, json={"enabled": True}).is_success
        assert b.get(path).status_code == 200
        assert b.get(path + "/image").is_success
        assert b.get(API + "/feed?group_id=" + group).json()[0]["id"] == item
        assert b.put(url + "/membership", json={"enabled": False}).is_success
        assert b.get(path).status_code == b.get(path + "/image").status_code == 404
        assert b.delete(url).status_code == 404
        assert client.delete(url).status_code == 200
        assert client.get(path).status_code == 404


def test_story_expiry_and_block(client: httpx.Client, db: Conn) -> None:
    account(client, 5)
    with other() as b, other() as mod:
        account(b, 6)
        staff(mod, db)
        one_id = submit(client, category="story")
        second = submit(client)
        approve(mod, one_id)
        approve(mod, second)
        assert len(b.get(API + "/feed").json()) == 2
        assert b.get(API + "/feed?limit=1&cursor=" + second).json()[0]["id"] == one_id
        db.execute("UPDATE post SET expires=now()-interval '1 second' WHERE id=%s", (one_id,))
        assert b.get(API + "/posts/" + one_id).status_code == 404
        assert b.post(
            API + "/community/" + second + "/flag", json={"action": "block", "reason": ""}
        ).is_success
        assert b.get(API + "/feed").json() == []
        assert b.get(API + "/posts/" + second).status_code == 404
