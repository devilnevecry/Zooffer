from __future__ import annotations

import asyncio
import uuid
from uuid import UUID, uuid4

import pyotp
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from tests.helpers import register
from zooffer.config import settings
from zooffer.core.errors import ValidationAppError
from zooffer.db.models import (
    CartItem,
    ContentReview,
    Order,
    Product,
    Shop,
    User,
)
from zooffer.main import app
from zooffer.services import market_service


async def test_generic_review_publish_reject_and_requeue(client, db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "manual_content_review", True)
    author = await register(client, "community-author@example.com")
    created = await client.post("/api/v1/stories", json={"title": "Наш питомец", "body": "История"})
    assert created.status_code == 201, created.text
    public_id = created.json()["public_id"]
    path = f"/api/v1/stories/{public_id}"
    assert (await client.get(path)).status_code == 404
    assert (await client.get("/api/v1/stories?status=draft")).status_code == 422
    assert (await client.post(f"{path}/publish")).status_code == 200
    assert (await client.get(path)).status_code == 404
    assert (await client.get("/api/v1/admin/content-reviews")).status_code == 403

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as mod:
        moderator = await register(mod, "community-mod@example.com")
        user = await db.scalar(select(User).where(User.public_id == UUID(moderator["public_id"])))
        assert user is not None
        user.role = "moderator"
        await db.commit()
        setup = await mod.post("/api/v1/auth/mfa/setup")
        code = pyotp.TOTP(setup.json()["secret"]).now()
        confirmed = await mod.post("/api/v1/auth/mfa/confirm", json={"code": code})
        assert confirmed.status_code == 200
        if confirmed.json().get("csrf_token"):
            mod.headers["X-CSRF-Token"] = confirmed.json()["csrf_token"]
        queue = await mod.get("/api/v1/admin/content-reviews")
        assert queue.status_code == 200, queue.text
        assert any(row["target_public_id"] == public_id for row in queue.json()["items"])
        decision_url = f"/api/v1/admin/content-reviews/story/{public_id}"
        approved = await mod.post(decision_url, json={"action": "approve", "reason": "Проверено"})
        assert approved.status_code == 200, approved.text
        assert (await client.get(path)).status_code == 200
        report = await mod.post(
            "/api/v1/reports",
            json={
                "target_type": "story",
                "target_public_id": public_id,
                "reason": "other",
            },
        )
        assert report.status_code == 201, report.text
        duplicate = await mod.post(
            "/api/v1/reports",
            json={
                "target_type": "story",
                "target_public_id": public_id,
                "reason": "other",
            },
        )
        assert duplicate.status_code == 409
        edited = await client.patch(path, json={"body": "Новый материал"})
        assert edited.status_code == 200, edited.text
        assert (await client.get(path)).status_code == 404
        await mod.post(decision_url, json={"action": "reject", "reason": "Не проверено"})
        assert (await client.get(path)).status_code == 404
    assert author["public_id"]
    status = await db.scalar(
        select(ContentReview.status).where(
            ContentReview.target_type == "story", ContentReview.target_public_id == UUID(public_id)
        )
    )
    assert status == "rejected"


async def test_market_direct_visibility_and_concurrent_stock(db, engine) -> None:
    seller, buyer_a, buyer_b = [
        User(id=uuid4(), public_id=uuid4(), status="active") for _ in range(3)
    ]
    db.add_all([seller, buyer_a, buyer_b])
    await db.flush()
    shop = Shop(id=uuid4(), public_id=uuid4(), owner_id=seller.id, name="Shop", status="pending")
    db.add(shop)
    await db.flush()
    product = Product(
        id=uuid4(),
        public_id=uuid4(),
        shop_id=shop.id,
        title="Bowl",
        price_kopecks=10000,
        stock=1,
        status="draft",
    )
    db.add(product)
    await db.commit()
    from zooffer.core.errors import NotFoundError

    with pytest.raises(NotFoundError):
        await market_service.get_shop(db, shop.public_id)
    with pytest.raises(NotFoundError):
        await market_service.get_product(db, product.public_id)
    shop.status = "approved"
    shop.verified = True
    product.status = "published"
    await db.commit()
    buyer_ids = [buyer_a.id, buyer_b.id]
    for buyer in [buyer_a, buyer_b]:
        db.add(CartItem(id=uuid4(), user_id=buyer.id, product_id=product.id, quantity=1))
    await db.commit()
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def checkout(buyer_id: uuid.UUID):
        async with factory() as session:
            buyer = await session.get(User, buyer_id)
            try:
                await market_service.create_order(session, buyer)
                return True
            except ValidationAppError as error:
                assert error.code == "insufficient_stock"
                return False

    assert sorted(await asyncio.gather(*(checkout(i) for i in buyer_ids))) == [False, True]
    assert await db.scalar(select(func.count()).select_from(Order)) == 1
    assert await db.scalar(select(Product.stock).where(Product.id == product.id)) == 0


async def test_lost_precise_sighting_not_public(client) -> None:
    await register(client, "lost-owner@example.com")
    created = await client.post(
        "/api/v1/lost",
        json={
            "title": "Пропал кот",
            "last_seen_latitude": 55.123456,
            "last_seen_longitude": 37.987654,
        },
    )
    assert created.status_code == 201, created.text
    path = f"/api/v1/lost/{created.json()['public_id']}"
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as visitor:
        public = await visitor.get(path)
        assert public.json()["last_seen_latitude"] == 55.12
        assert public.json()["last_seen_longitude"] == 37.99
        assert (await visitor.get(path + "/sightings")).status_code == 401
        await register(visitor, "lost-helper@example.com")
        invalid = await visitor.post(path + "/sightings", json={"latitude": 999, "longitude": 0})
        assert invalid.status_code == 422
        sent = await visitor.post(
            path + "/sightings",
            json={
                "latitude": 55.123456,
                "longitude": 37.987654,
                "notes": "Рядом с парком",
            },
        )
        assert sent.status_code == 201, sent.text
        assert (await visitor.get(path + "/sightings")).status_code == 404
    details = await client.get(path + "/sightings")
    assert details.status_code == 200, details.text
    assert details.json()["items"][0]["latitude"] == 55.123456
