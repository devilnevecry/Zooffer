"""Actual browser against real local API + PostgreSQL; no interception except external Telegram assets."""

from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import os, uuid, json, time, hashlib, hmac
from urllib.parse import urlencode
from PIL import Image

base = "http://127.0.0.1:4173"
art = Path(os.environ["QA_ARTIFACTS"])
art.mkdir(parents=True, exist_ok=True)
photo = art / "synthetic-pet.png"
Image.new("RGB", (96, 64), (210, 150, 40)).save(photo)


def visit(page, path):
    page.goto(base + path, wait_until="domcontentloaded")


def overflow(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), (
        page.url
    )


def register(page, name):
    visit(page, "/register")
    expect(page.locator("input[name=email]")).to_be_visible()
    page.locator("input[name=name]").fill(name)
    page.locator("input[name=city]").fill("Саратов")
    page.locator("input[name=email]").fill(uuid.uuid4().hex + "@example.com")
    page.locator("input[name=password]").fill("Synthetic-password-17")
    for n in ["adult", "terms", "privacy"]:
        page.locator("input[name=" + n + "]").check()
    page.get_by_role("button", name="Создать профиль").click()
    expect(page).to_have_url(base + "/app")


def pet(page, name, sex):
    visit(page, "/app/pets")
    page.get_by_role("button", name="Добавить", exact=False).click()
    page.locator("input[name=name]").fill(name)
    page.locator("input[name=city]").fill("Саратов")
    page.locator("select[name=species]").select_option("dog")
    page.locator("input[name=breed]").fill("Poodle")
    page.locator("select[name=sex]").select_option(sex)
    page.locator("input[name=age_months]").fill("36")
    page.locator("textarea[name=bio]").fill("Synthetic UI test")
    page.locator("input[name=photo]").set_input_files(str(photo))
    for n in ["breeding", "health_checked", "vaccinated", "pedigree", "welfare_agreed"]:
        page.locator("input[name=" + n + "]").check()
    page.get_by_role("button", name="Сохранить анкету").click()
    expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
    expect(page.get_by_role("img", name=name, exact=True)).to_be_visible()


def discover(page, own, target):
    visit(page, "/app/discovery")
    expect(page.locator("select")).to_be_visible()
    page.locator("select").select_option(label=own + " · Poodle")
    expect(page.get_by_role("heading", name=target)).to_be_visible()
    page.get_by_role("button", name="Нравится").click()


with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.environ["CHROMIUM_EXECUTABLE"],
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    a = browser.new_page(
        viewport={"width": 1440, "height": 1000}, reduced_motion="reduce"
    )
    b = browser.new_page(
        viewport={"width": 390, "height": 844}, reduced_motion="reduce"
    )
    errors = []
    for page in (a, b):
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("https://telegram.org/**", lambda route: route.abort())
    visit(a, "/")
    expect(a.locator("h1")).to_contain_text("У каждого")
    overflow(a)
    a.screenshot(path=str(art / "landing-real.png"))
    register(a, "QA А")
    register(b, "QA Б")
    pet(a, "UI Альфа", "male")
    pet(b, "UI Бета", "female")
    discover(a, "UI Альфа", "UI Бета")
    discover(b, "UI Бета", "UI Альфа")
    expect(b.get_by_role("heading", name="Это взаимно!")).to_be_visible()
    b.get_by_role("link", name="Открыть чат").click()
    expect(b.locator("input[name=text]")).to_be_visible()
    mid = b.url.split("/")[-1]
    b.locator("input[name=text]").fill("Synthetic mutual UI chat")
    b.locator("form.compose button[type=submit]").click()
    expect(b.get_by_text("Synthetic mutual UI chat", exact=False)).to_be_visible()
    visit(a, "/app/matches/" + mid)
    expect(a.get_by_text("Synthetic mutual UI chat", exact=False)).to_be_visible()
    overflow(b)
    b.screenshot(path=str(art / "chat-mobile-real.png"))
    visit(b, "/app/premium")
    expect(b.get_by_text("Оплата пока закрыта")).to_be_visible()
    overflow(b)
    for path in (
        "/app",
        "/app/lost",
        "/app/nearby",
        "/app/places",
        "/app/services",
        "/app/events",
        "/app/groups",
        "/app/profile",
        "/not-a-page",
    ):
        visit(b, path)
        expect(b.locator("h1")).to_be_visible()
        overflow(b)
    tg_token = os.getenv("TELEGRAM_BOT_TOKEN")
    if tg_token:
        fields = {
            "auth_date": str(int(time.time())),
            "user": json.dumps(
                {
                    "id": int(uuid.uuid4().hex[:12], 16),
                    "first_name": "Synthetic Telegram UI",
                }
            ),
        }
        signed = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
        sec = hmac.new(b"WebAppData", tg_token.encode(), hashlib.sha256).digest()
        fields["hash"] = hmac.new(sec, signed.encode(), hashlib.sha256).hexdigest()
        tg = browser.new_page(
            viewport={"width": 320, "height": 780}, reduced_motion="reduce"
        )
        tg.on("pageerror", lambda e: errors.append(str(e)))
        tg.route("https://telegram.org/**", lambda route: route.abort())
        tg.add_init_script(
            "window.Telegram={WebApp:{initData:"
            + json.dumps(urlencode(fields))
            + ",ready(){},expand(){},openInvoice(){throw Error('live invoice forbidden')}}}"
        )
        visit(tg, "/tg")
        form = tg.locator("form").filter(has_text="Войти через Telegram")
        expect(form).to_be_visible()
        form.locator("input[name=city]").fill("Саратов")
        for n in ("adult", "terms", "privacy"):
            form.locator("input[name=" + n + "]").check()
        form.get_by_role("button", name="Подтвердить вход").click()
        expect(tg).to_have_url(base + "/app")
        overflow(tg)
        tg.screenshot(path=str(art / "telegram-synthetic-real-api.png"))
        print(
            "Synthetic signed Telegram SDK fixture authenticated via actual backend at 320px; no Telegram calls."
        )
    assert not errors, errors
    browser.close()
print(
    "Actual local PG+API+web: desktop/mobile registration, 2 pet uploads, reciprocal discovery/match, mutual chat send/read, disabled payments and mobile routes/404 passed."
)
