import os, re, json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE = os.getenv("ZOFFER_WEB_URL", "http://127.0.0.1:4173")
OUT = Path(os.getenv("ZOFFER_WEB_ARTIFACTS", "assets"))
OUT.mkdir(exist_ok=True)
USER = {"id": 1, "name": "Тест", "city": "Саратов", "role": "user"}
PET = {
    "id": 1,
    "name": "Марта",
    "species": "cat",
    "breed": "Мейн-кун",
    "sex": "female",
    "age_months": 36,
    "city": "Саратов",
    "bio": "Тестовая анкета",
    "breeding": True,
    "health_checked": True,
    "vaccinated": True,
    "pedigree": True,
    "welfare_agreed": True,
    "owner_id": 1,
}
OTHER = {**PET, "id": 2, "name": "Тим", "sex": "male", "owner_id": 2}
writes = []


def mock(route):
    req = route.request
    path = req.url.split("/api", 1)[1].split("?", 1)[0]
    data = []
    if req.method != "GET":
        writes.append((path, req.method))
    if path == "/auth/config":
        data = {
            "email_enabled": True,
            "telegram_enabled": False,
            "signups_enabled": True,
            "matching_enabled": True,
            "legal_version": "2026-12-v2",
        }
    elif path == "/auth/login":
        data = {"token": "local-fixture-only", "user": USER}
    elif path == "/me":
        data = USER
    elif path == "/pets":
        data = [PET]
    elif path == "/discovery":
        data = [OTHER]
    elif path == "/swipes":
        data = {"match_id": 10}
    elif path == "/matches":
        data = [{"id": 10, "other_pet": OTHER}]
    elif path == "/matches/10/messages":
        data = [
            {
                "id": 1,
                "sender_id": 1,
                "text": "Тестовая переписка",
                "created_at": "2026-01-01T10:00:00Z",
            }
        ]
    elif path == "/community/feed":
        data = {"items": []}
    elif path == "/billing/plans":
        data = {"enabled": False, "plans": []}
    elif path == "/billing/status":
        data = {"active": False}
    elif path == "/billing/orders":
        data = {"items": []}
    elif path == "/billing/presets":
        data = {"items": [], "limit": 2}
    route.fulfill(status=200, content_type="application/json", body=json.dumps(data))


def no_overflow(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


with sync_playwright() as p:
    args = {"args": ["--no-sandbox"]}
    if os.getenv("CHROMIUM_EXECUTABLE"):
        args["executable_path"] = os.environ["CHROMIUM_EXECUTABLE"]
    browser = p.chromium.launch(**args)
    for width, height in [(1440, 1000), (390, 844), (320, 740)]:
        page = browser.new_page(
            viewport={"width": width, "height": height}, reduced_motion="reduce"
        )
        page.route("**/api/**", mock)
        page.goto(BASE)
        expect(
            page.get_by_role("heading", name=re.compile("У каждого.*свой"))
        ).to_be_visible()
        no_overflow(page)
        page.screenshot(path=OUT / f"home-{width}.png", animations="disabled")
        page.goto(BASE + "/login")
        page.get_by_label("Email").fill("fixture@example.test")
        page.get_by_label("Пароль").fill("local-demo")
        page.get_by_role("button", name="Войти", exact=True).click()
        expect(
            page.get_by_role("heading", name="Свои рядом.", exact=True)
        ).to_be_visible()
        no_overflow(page)
        page.goto(BASE + "/app/discovery")
        page.get_by_label("Для кого ищем пару?").select_option("1")
        expect(page.get_by_role("heading", name="Тим")).to_be_visible()
        no_overflow(page)
        page.screenshot(path=OUT / f"discovery-{width}.png", animations="disabled")
        page.get_by_role("button", name="Нравится").click()
        expect(page.get_by_role("heading", name="Это взаимно!")).to_be_visible()
        page.get_by_role("link", name="Открыть чат").click()
        expect(page.get_by_text("Тестовая переписка")).to_be_visible()
        page.goto(BASE + "/app/premium")
        expect(page.get_by_text("Оплата пока закрыта")).to_be_visible()
        page.goto(BASE + "/not-existing")
        expect(page.get_by_role("heading", name=re.compile("404"))).to_be_visible()
        no_overflow(page)
        page.screenshot(path=OUT / f"404-{width}.png", animations="disabled")
        page.close()
    browser.close()
    assert not any(x[0] == "/billing/invoice" for x in writes)
    print(
        "Desktop and 390/320px landing, auth, discovery, mutual chat, payment gate and 404 passed."
    )
