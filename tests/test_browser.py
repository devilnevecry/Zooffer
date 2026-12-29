"""Full HTTP/browser boundary. Fixtures exist only in zooffer_test."""

import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

import pytest
from playwright.sync_api import expect, sync_playwright
from test_identity import PET, signed

base = os.environ["ORIGIN"]
evidence = Path("qa/screens")


@pytest.fixture(scope="module")
def browser():
    assert base == "http://127.0.0.1:8100"
    assert Path("web/dist/index.html").exists()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "api.main:app",
            "--port",
            "8100",
            "--no-access-log",
        ],
        env={
            **os.environ,
            "TILES": "https://tiles.invalid/{z}/{x}/{y}.png",
            "ATTRIBUTION": "Test tiles",
        },
    )
    try:
        for _ in range(60):
            if proc.poll() is not None:
                raise RuntimeError("uvicorn exited")
            try:
                with urlopen(base + "/ready", timeout=1) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(0.2)
        with sync_playwright() as pw:
            b = pw.chromium.launch(
                executable_path=shutil.which("chromium")
                if not os.getenv("CI")
                else None
            )
            yield b
            b.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def visit(page, route):
    response = page.goto(base + route)
    assert response.ok, route
    page.locator("h1").first.wait_for()
    page.locator("[role=status]").first.wait_for(state="hidden")
    page.evaluate("document.fonts.ready")


def register(page, name, telegram=False):
    visit(
        page,
        "/app/onboarding"
        + ("#tgWebAppData=" + quote(signed(5001), safe="") if telegram else ""),
    )
    if not telegram:
        page.get_by_label("Логин").fill(name)
        page.get_by_label("Пароль").fill("fixture passphrase")
    for check in page.get_by_role("checkbox").all():
        check.check()
    page.get_by_role("button", name="Продолжить").click()
    page.wait_for_url("**/app/pets")
    page.get_by_text("Добавить питомца").click()
    page.get_by_label("Кличка").fill(name)
    page.get_by_label("Дата рождения").fill("2021-01-01")
    page.get_by_label("Для дружбы").check()
    page.get_by_text("Сохранить", exact=True).click()
    page.wait_for_url("**/app/pets")
    expect(page.get_by_text(name, exact=True)).to_be_visible()


def test_e2e(browser, db):
    a, b = [browser.new_page(viewport={"width": w, "height": 820}) for w in (390, 1440)]
    for page in (a, b):
        page.set_default_timeout(6000)
    register(a, "alpha")
    register(b, "beta", True)
    db.execute("update pets set reviewed=true")
    for page, other in [(a, "beta"), (b, "alpha")]:
        visit(page, "/app/discover?goal=friend")
        expect(page.get_by_role("heading", name=other)).to_be_visible()
        page.get_by_role("button", name="Нравится").click()
        page.wait_for_load_state()
    b.wait_for_url("**/app/matches/*")
    b.get_by_label("Сообщение", exact=True).fill("Тест диалога")
    b.get_by_role("button", name="Отправить").click()
    visit(a, "/app/inbox")
    a.get_by_text("beta").click()
    expect(a.get_by_text("Тест диалога")).to_be_visible()
    a.close()
    b.close()


def test_screen_matrix(browser, owner, db):
    evidence.mkdir(exist_ok=True, parents=True)
    a = owner("screen")
    pet = a.post("pets", json=PET).json()["id"]
    other = owner("second")
    target = other.post("pets", json=PET | {"name": "Бета"}).json()["id"]
    db.execute("update pets set reviewed=true")
    a.post(f"votes?pet={pet}&target={target}&goal=friend&like=true")
    room = other.post(f"votes?pet={target}&target={pet}&goal=friend&like=true").json()[
        "match"
    ]
    entries = {}
    for route, kind in [
        ("services", "service"),
        ("walks", "walk"),
        ("shelters", "shelter"),
        ("lost", "lost"),
        ("groups", "group"),
        ("posts", "post"),
    ]:
        event = (
            {
                "starts": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
                "capacity": 3,
            }
            if kind == "walk"
            else {}
        )
        entries[route] = other.post(
            "entries",
            json={
                "body": "Тестовая запись · проверка интерфейса",
                "area": "center",
                "kind": kind,
                **event,
            },
        ).json()["id"]
    db.execute("update entries set state='approved'")
    db.execute("update accounts set staff='moderator' where login='screen'")
    p = browser.new_page(reduced_motion="reduce")
    p.set_default_timeout(6500)
    errors = []
    p.route("https://tiles.invalid/**", lambda route: route.abort())
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.context.add_cookies([{"name": "sid", "value": a.cookies["sid"], "url": base}])
    routes = ["/", "/about", "/privacy", "/cities/pilot", "/safety", "/staff"] + [
        "/app/" + r
        for r in (
            "onboarding",
            "pets",
            "pets/new",
            "feed",
            "map",
            "inbox",
            "discover",
            "settings",
            "plus",
            "lost",
            "walks",
            "groups",
            "services",
            "shelters",
            "market",
            "notifications",
        )
    ]
    details = {**entries, "pets": pet, "matches": room}
    routes.extend("/app/" + r + "/" + v for r, v in details.items())
    issues = {}
    for route in routes:
        visit(p, route)
        if route == "/app/map":
            p.get_by_text("Карта недоступна", exact=False).wait_for()
        assert p.url == base + route
        assert "Попробуйте ещё раз" not in p.locator("body").inner_text()
        label = route.strip("/").replace("app/", "").replace("/", "-") or "home"
        if route.split("/")[-1] in details.values():
            label = route.split("/")[-2] + "-detail"
        for width in (320, 390, 768, 1440):
            p.set_viewport_size({"width": width, "height": 900})
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
                route,
                width,
            )
            height = p.evaluate("document.documentElement.scrollHeight")
            if height > 900:
                p.set_viewport_size({"width": width, "height": height})
            p.screenshot(
                path=evidence / f"{label}-{width}.png",
                full_page=True,
                animations="disabled",
            )
        if label in (
            "home",
            "onboarding",
            "feed",
            "discover",
            "pets-new",
            "map",
            "settings",
        ):
            p.evaluate(Path("web/node_modules/axe-core/axe.min.js").read_text())
            violations = p.evaluate(
                """async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(x=>[x.id,x.nodes.map(n=>n.target)])"""
            )
            if violations:
                issues[label] = violations
    p.unroute("https://tiles.invalid/**")
    p.route(
        "https://tiles.invalid/**",
        lambda route: route.fulfill(
            content_type="image/svg+xml",
            body='<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#e8f0fd"/></svg>',
        ),
    )
    visit(p, "/app/map")
    p.locator(".leaflet-tile-loaded").first.wait_for()
    expect(p.get_by_text("Test tiles", exact=False)).to_be_visible()
    visit(p, "/app/discover?lang=en")
    expect(p.get_by_role("heading", name="Find a match")).to_be_visible()
    p.keyboard.press("Tab")
    assert p.evaluate("document.activeElement.tagName") == "A"
    p.close()
    assert not errors, errors
    assert not issues, issues
