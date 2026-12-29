import httpx
import pytest
from pydantic import ValidationError
from zooffer.config import Settings, settings
from zooffer.db import Conn, checksums, installed, migrate, one


def test_readiness_and_migration_idempotence(client: httpx.Client, db: Conn) -> None:
    assert client.get("/health").json() == {"ok": True}
    assert client.get("/ready").json() == {"ok": True}
    before = installed(db)
    migrate()
    assert before == installed(db) == checksums()
    assert one(db, "SELECT count(*) AS n FROM account")["n"] == 0


def test_reference(client: httpx.Client) -> None:
    ref = client.get("/api/v1/reference").json()
    assert {b["species"] for b in ref["breeds"]} == {"cat", "dog"}
    assert ref["cities"][0]["id"] == "saratov"
    assert ref["registration"]


def test_seo_and_privacy(client: httpx.Client) -> None:
    public = client.get("/?lang=en")
    assert "Introductions" in public.text and 'rel="canonical"' in public.text
    assert "/about" in client.get("/sitemap.xml").text
    assert "Disallow: /" in client.get("/robots.txt").text
    assert client.get("/cities/unknown").status_code == 404
    for path in ["/app/inbox", "/app/feed", "/staff"]:
        res = client.get(path)
        assert res.status_code == 303 and "onboarding" in res.headers["location"]
        assert "noindex" in res.headers["x-robots-tag"]
        assert "no-store" in res.headers["cache-control"]
    assert client.get("/metrics").status_code == 404
    assert client.get("/api/v1/reference", headers={"host": "elsewhere.test"}).status_code == 400


def test_fail_closed_production() -> None:
    params = settings().model_dump()
    params.update(
        mode="production",
        origin="https://example.test",
        mailbox=None,
        registration=False,
        breeding=False,
        billing="off",
        catalog=False,
    )
    safe = Settings.model_validate(params)
    assert safe.external and not safe.breeding and not safe.registration
    cases: list[dict[str, object]] = [
        {"registration": True},
        {"breeding": True},
        {"catalog": True},
        {"billing": "simulated"},
        {"billing": "telegram"},
        {"origin": "http://example.test"},
        {"mailbox": "/tmp"},
    ]
    for unsafe in cases:
        with pytest.raises(ValidationError):
            Settings.model_validate(params | unsafe)
