"""Browser smoke against a local Next build and synthetic HTTP API; no production data or payments."""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect

NOW = "2026-01-01T00:00:00Z"
OWNER = {"display_name": "Тестовый владелец"}
USER = {"public_id": "fixture", "email": None, "role": "user", "first_name": "Тест", "last_name": None,
        "city_id": None, "onboarding_completed": True, "mfa_enabled": False, "mfa_required": False, "mfa_verified": False, "created_at": NOW}
PLAN = {"code": "plus", "name": "Plus", "description": "Тестовый тариф", "price_kopecks": 10000,
        "currency": "RUB", "stars_amount": 50, "period_days": 30, "entitlements": [], "is_placeholder_price": False}
PREVIEW = {"can_buy": True, "reason": "", "current_plan": None, "plan_name": "Plus", "description": "",
           "entitlements": [], "months": 1, "plan_days": 30, "unused_days": 0, "total_days": 30,
           "base_stars": 50, "charge_stars": 50, "credit_stars": 0, "upgrade": False, "renewal": False}
REQUESTS = []
ME = {"user": USER, "csrf_token": "fixture-only"}
WRITES = []
REVIEWS = [{"target_type":"story","target_public_id":"fixture-story","status":"pending","title":"Тестовая история","preview":"Текст для проверки","reason":None,"updated_at":NOW}]
BASE = os.environ.get("ZOFFER_TEST_BASE", "http://127.0.0.1:3100")
ARTIFACTS = Path(os.environ.get("ZOFFER_TEST_ARTIFACTS", "/tmp/zooffer-ui"))
ARTIFACTS.mkdir(parents=True, exist_ok=True)


class Fixture(BaseHTTPRequestHandler):
    def send_json(self, payload, status=200):
        raw = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass

    def do_GET(self):
        path = urlparse(self.path).path
        REQUESTS.append(("GET", path))
        rows = {
            "/api/v1/lost": [{"public_id": "lost-1", "title": "Потерялась Луна", "status": "searching",
                              "description": "Белая кошка", "species": "cat", "owner": OWNER,
                              "last_seen_at": NOW, "last_seen_description": "Около парка"}],
            "/api/v1/market/products": [{"public_id": "product-1", "title": "Игрушка", "price_kopecks": 12550, "stock": 0}],
            "/api/v1/market/shops": [{"public_id": "shop-1", "name": "Тестовый магазин", "verified": True, "owner": OWNER}],
            "/api/v1/services/profiles": [{"public_id": "service-1", "category": "vet", "title": "Тестовый ветеринар", "price_from_kopecks": 50000, "verified": False}],
            "/api/v1/places": [{"public_id": "place-1", "category": "park", "name": "Тестовый парк", "description": "Площадка"}],
        }
        if path in rows:
            self.send_json({"items": rows[path]})
        elif path == "/api/v1/events":
            self.send_json({"error": {"message": "fixture unavailable"}}, 503)
        elif path == "/api/v1/auth/me":
            self.send_json(ME)
        elif path == "/api/v1/notifications/unread-count":
            self.send_json({"unread_count": 0})
        elif path == "/api/v1/admin/listings":
            self.send_json({"items": [], "meta": {}})
        elif path == "/api/v1/admin/content-reviews":
            from urllib.parse import parse_qs
            status = parse_qs(urlparse(self.path).query).get("status", ["pending"])[0]
            self.send_json({"items": [item for item in REVIEWS if item["status"] == status]})
        elif path == "/api/v1/listings":
            self.send_json([])
        elif path == "/api/v1/public/dictionaries":
            self.send_json({"regions": [], "cities": [], "breeds": []})
        elif path == "/api/v1/public/home":
            self.send_json({"featured": [], "recent": [], "categories": []})
        elif path == "/api/v1/billing/subscription":
            self.send_json({"status": "none", "plan_code": None, "plan_name": None, "current_period_end": None,
                            "cancel_at_period_end": False, "entitlements": [], "quota_limit": 10, "quota_unlimited": False,
                            "payments_available": True, "payments_demo": False, "payment_provider": "unexpected_provider"})
        elif path == "/api/v1/public/plans":
            self.send_json({"items": [PLAN]})
        else:
            self.send_json({"items": []})

    def do_POST(self):
        path = urlparse(self.path).path
        REQUESTS.append(("POST", path))
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        body = json.loads(raw) if raw else {}
        WRITES.append((path, body, self.headers.get("X-CSRF-Token")))
        if path == "/api/v1/auth/mfa/verify":
            if body != {"code": "123456"}:
                self.send_json({"error": {"message": "Неверный код"}}, 403)
                return
            ME["user"] = {**ME["user"], "mfa_required": False, "mfa_verified": True}
            ME["csrf_token"] = "fixture-rotated"
            self.send_json(ME)
        elif path == "/api/v1/auth/telegram/miniapp":
            self.send_json(ME)
        elif path == "/api/v1/billing/preview":
            self.send_json(PREVIEW)
        elif path == "/api/v1/reports":
            self.send_json({"public_id":"fixture-report"})
        elif path == "/api/v1/admin/content-reviews/story/fixture-story":
            REVIEWS[0]["status"] = "approved" if body["action"] == "approve" else "rejected"
            REVIEWS[0]["reason"] = body["reason"]
            self.send_json(REVIEWS[0])
        else:
            self.send_json({}, 403)

    def do_PATCH(self):
        path = urlparse(self.path).path
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        body = json.loads(raw)
        REQUESTS.append(("PATCH", path))
        WRITES.append((path, body, self.headers.get("X-CSRF-Token")))
        if path == "/api/v1/auth/profile" and all(body.get(key) is True for key in ("accepted_terms", "accepted_privacy", "confirm_adult")) and body.get("first_name"):
            ME["user"] = {**ME["user"], "first_name": body["first_name"], "onboarding_completed": True}
            self.send_json(ME["user"])
        else:
            self.send_json({"error": {"message": "Разрешения обязательны"}}, 422)


def check_no_overflow(page):
    overflow = page.evaluate("""() => ({width: innerWidth, scroll:document.documentElement.scrollWidth, elements:[...document.querySelectorAll('*')].map(el=>({tag:el.tagName, cls:el.className?.baseVal || el.className, right:Math.round(el.getBoundingClientRect().right), left:Math.round(el.getBoundingClientRect().left)})).filter(r=>r.right > innerWidth+1 || r.left < -1).slice(0,20)})""")
    assert overflow["scroll"] <= overflow["width"] + 1, f"horizontal overflow: {overflow}"


def main():
    api = ThreadingHTTPServer(("127.0.0.1", 8000), Fixture)
    threading.Thread(target=api.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_EXECUTABLE", "/usr/bin/chromium"), args=["--no-sandbox"])
        desktop = browser.new_page(viewport={"width": 1440, "height": 1000}, color_scheme="light")
        desktop.route("https://telegram.org/**", lambda route: route.abort())
        desktop.goto(BASE + "/community")
        expect(desktop.get_by_role("heading", name="Больше, чем знакомство.")).to_be_visible()
        expect(desktop.get_by_role("link", name="Потерянные питомцы")).to_be_visible()
        desktop.screenshot(path=ARTIFACTS / "community-desktop.png", full_page=True)
        desktop.get_by_role("link", name="Потерянные питомцы").click()
        expect(desktop.get_by_role("heading", name="Потерялась Луна")).to_be_visible()
        expect(desktop.get_by_text("Ищут", exact=True)).to_be_visible()
        expect(desktop.get_by_text("Кошка", exact=True)).to_be_visible()
        desktop.screenshot(path=ARTIFACTS / "lost-desktop.png", full_page=True)
        # Report stays inside local fixture; focus must remain in dialog after input changes.
        report = desktop.get_by_role("button", name="Пожаловаться", exact=True)
        report.click()
        dialog = desktop.get_by_role("dialog")
        expect(dialog).to_be_visible()
        detail = dialog.get_by_label("Подробности (необязательно)")
        detail.fill("Тестовая жалоба")
        expect(detail).to_be_focused()
        desktop.keyboard.press("Escape")
        expect(dialog).to_have_count(0)
        expect(report).to_be_focused()
        report.click()
        dialog.get_by_label("Причина").select_option("other")
        detail.fill("Только локальная проверка.")
        dialog.get_by_role("button",name="Отправить жалобу").click()
        expect(dialog).to_have_count(0)
        assert any(path=="/api/v1/reports" and body["target_type"]=="lost" for path,body,_ in WRITES)
        desktop.goto(BASE + "/market")
        expect(desktop.get_by_text("Игрушка", exact=True)).to_be_visible()
        expect(desktop.get_by_text("125,50", exact=False)).to_be_visible()
        expect(desktop.get_by_text("Нет в наличии")).to_be_visible()
        expect(desktop.get_by_text("Отметка проверки")).to_be_visible()
        desktop.goto(BASE + "/events")
        expect(desktop.get_by_text("Раздел временно недоступен")).to_be_visible()
        expect(desktop.get_by_role("link", name="Обновить страницу")).to_be_visible()
        desktop.goto(BASE + "/stories")
        expect(desktop.get_by_text("Пока нет опубликованных историй")).to_be_visible()
        expect(desktop.get_by_text("Раздел временно недоступен")).to_have_count(0)
        desktop.goto(BASE + "/")
        expect(desktop.get_by_role("link", name="Жизнь с питомцем")).to_be_visible()
        expect(desktop.locator("a[href='/catalog/sale']")).to_have_count(0)
        expect(desktop.locator("a[href='/catalog/adoption']")).to_have_count(1)
        response = desktop.goto(BASE + "/catalog/sale")
        expect(desktop.get_by_role("heading", name="Страница не найдена")).to_be_visible()
        expect(desktop.locator("meta[name='robots']").first).to_have_attribute("content", "noindex, nofollow")
        desktop.goto(BASE + "/account/listings/new")
        expect(desktop.get_by_role("button", name="Отдам в добрые руки", exact=False)).to_be_visible()
        expect(desktop.get_by_role("button", name="Продажа", exact=False)).to_have_count(0)
        expect(desktop.get_by_role("button", name="Вязка", exact=False)).to_have_count(0)
        for width in (390, 320):
            mobile = browser.new_page(viewport={"width": width, "height": 844}, color_scheme="dark", reduced_motion="reduce")
            mobile.route("https://telegram.org/**", lambda route: route.abort())
            mobile.goto(BASE + "/community")
            expect(mobile.get_by_role("link", name="Сообщество", exact=True).first).to_be_visible()
            check_no_overflow(mobile)
            expect(mobile.locator("html")).to_have_attribute("data-theme", "dark")
            expect(mobile.get_by_role("link", name="Специалисты")).to_be_visible()
            mobile.get_by_role("link", name="Специалисты").click()
            expect(mobile.get_by_text("Тестовый ветеринар")).to_be_visible()
            check_no_overflow(mobile)
            mobile.screenshot(path=ARTIFACTS / f"services-dark-{width}.png", full_page=True)
            mobile.close()

        mini = browser.new_page(viewport={"width": 390, "height": 844}, color_scheme="dark", reduced_motion="reduce")
        mini.route("https://telegram.org/**", lambda route: route.abort())
        mini.add_init_script("""
          window.Telegram = {WebApp: {
            initData: 'synthetic-fixture', colorScheme:'dark', platform:'android',
            themeParams:{bg_color:'#18222d',secondary_bg_color:'#202b36',text_color:'#f5f5f5'},
            ready(){}, expand(){}, close(){}, setHeaderColor(){},setBackgroundColor(){},onEvent(){},offEvent(){},
            openInvoice(){throw new Error('Payment must stay disabled')},
          }};
        """)
        mini.goto(BASE + "/tg/subscription")
        expect(mini.get_by_role("heading", name="Подписка", exact=True)).to_be_visible(timeout=15000)
        expect(mini.get_by_text("Оплата в Telegram Stars сейчас недоступна.", exact=False)).to_be_visible()
        expect(mini.get_by_role("button", name="Оплата недоступна", exact=True)).to_be_disabled()
        expect(mini.get_by_role("button", name="Оплатить", exact=False)).to_have_count(0)
        expect(mini.get_by_text("100 ₽", exact=True)).to_have_count(0)
        check_no_overflow(mini)
        mini.screenshot(path=ARTIFACTS / "miniapp-dark-payment-disabled.png", full_page=True)
        # Pending Telegram account: cannot access Mini App actions before explicit consent.
        ME["user"] = {**USER, "first_name": None, "onboarding_completed": False}
        mini.reload()
        expect(mini.get_by_role("heading", name="Завершите настройку")).to_be_visible(timeout=15000)
        expect(mini.get_by_role("button", name="Создать профиль")).to_be_disabled()
        expect(mini.get_by_role("heading", name="Подписка", exact=True)).to_have_count(0)
        mini.get_by_label("Публичное имя").fill("Тест")
        mini.get_by_label("Мне исполнилось 18 лет.").check()
        mini.get_by_role("checkbox", name="Я ознакомился с условиями использования").check()
        expect(mini.get_by_role("button", name="Создать профиль")).to_be_disabled()
        mini.get_by_role("checkbox", name="Я ознакомился с политикой конфиденциальности").check()
        expect(mini.get_by_role("button", name="Создать профиль")).to_be_enabled()
        mini.screenshot(path=ARTIFACTS / "miniapp-onboarding-fixture.png", full_page=True)
        mini.get_by_role("button", name="Создать профиль").click()
        expect(mini.get_by_role("heading", name="Подписка", exact=True)).to_be_visible(timeout=15000)
        # Web: MFA is verified first; then explicit consent. No external redirect.
        ME["user"] = {**USER, "mfa_enabled": True, "mfa_required": True, "mfa_verified": False, "onboarding_completed": False}
        ME["csrf_token"] = "fixture-only"
        desktop.goto(BASE + "/account/listings/new")
        expect(desktop.get_by_role("heading", name="Подтвердите вход")).to_be_visible()
        assert "/complete-account" in desktop.url
        desktop.get_by_label("Код подтверждения").fill("000000")
        desktop.get_by_role("button", name="Подтвердить").click()
        expect(desktop.get_by_text("Неверный код", exact=True)).to_be_visible()
        desktop.get_by_label("Код подтверждения").fill("123456")
        desktop.get_by_role("button", name="Подтвердить").click()
        expect(desktop.get_by_role("heading", name="Завершите настройку")).to_be_visible()
        desktop.get_by_label("Публичное имя").fill("Тест")
        desktop.get_by_label("Мне исполнилось 18 лет.").check()
        desktop.get_by_role("checkbox", name="Я ознакомился с условиями использования").check()
        desktop.get_by_role("checkbox", name="Я ознакомился с политикой конфиденциальности").check()
        desktop.get_by_role("button", name="Создать профиль").click()
        expect(desktop.get_by_role("heading", name="Новое объявление")).to_be_visible(timeout=15000)
        assert WRITES[-1][0] == "/api/v1/auth/profile" and WRITES[-1][2] == "fixture-rotated"
        ME["user"] = {**ME["user"], "role":"moderator", "mfa_verified":True}
        desktop.goto(BASE + "/admin/moderation")
        expect(desktop.get_by_role("heading", name="Материалы сообщества")).to_be_visible()
        expect(desktop.get_by_role("heading", name="Тестовая история")).to_be_visible()
        approve = desktop.get_by_role("button", name="Одобрить",exact=True)
        expect(approve).to_be_disabled()
        desktop.get_by_label("Обоснование решения", exact=False).fill("Проверено на тестовой записи")
        approve.click()
        expect(desktop.get_by_text("Нет материалов с этим статусом")).to_be_visible()
        desktop.get_by_role("button",name="Одобрено",exact=True).click()
        expect(desktop.get_by_role("heading",name="Тестовая история")).to_be_visible()
        desktop.screenshot(path=ARTIFACTS / "admin-review-fixture.png",full_page=True)
        desktop.goto(BASE + "/login?next=%2F%5Cevil.example")
        expect(desktop).to_have_url(BASE + "/account")
        browser.close()
    api.shutdown()
    assert not any(method == "POST" and path in ("/api/v1/billing/orders", "/api/v1/billing/stars/invoice") for method,path in REQUESTS)
    print("Community, mobile/dark layout, pilot gates, Telegram checkout guard, consent/MFA, report focus and admin moderation: passed")


if __name__ == "__main__":
    main()
