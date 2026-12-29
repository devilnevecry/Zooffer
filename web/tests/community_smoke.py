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
LISTING = {"public_id":"pet-1","slug":"fixture-pet","title":"Тестовое пристройство","purpose":"adoption","price_kopecks":None,"currency":"RUB","negotiable":False,"city":{"name":"Тестовый город","slug":"fixture-city"},"primary_photo":None,"animal_name":"Луна","species":"cat","breed":None,"sex":"female","age_years":2,"has_pedigree":False,"has_pedigree_document":False,"is_featured":False,"published_at":NOW,"owner":OWNER}
SECOND = {**LISTING,"public_id":"pet-2","slug":"fixture-second","animal_name":"Оскар","species":"dog"}
ANIMAL = {"public_id":"animal-1","name":"Луна","species":"cat","breed":None,"sex":"female","age_years":2,"birth_date":None,"colour":"Белая","size":"small","has_pedigree":False,"pedigree_registry":None,"vaccinated":True,"health_notes":None,"description":"Синтетическая анкета","photos":[],"has_pedigree_document":False}
DETAIL = {**LISTING,"description":"Тестовая анкета без реальных данных","region":None,"expires_at":None,"animal":ANIMAL}
QUOTA = {"limit":10,"used":0,"remaining":10,"resets_at":NOW,"unlimited":False}
CONV = {"public_id":"fixture-chat","conversation_type":"match","counterpart":OWNER,
        "listing":{"public_id":"pet-1","slug":"fixture-pet","title":LISTING["title"],"animal_name":"Луна","primary_photo_url":None},
        "last_message":None,"unread_count":0,"last_message_at":None,"updated_at":NOW,"blocked":False}
MSGS = [{"id":f"msg-{index:02d}","body":f"Тестовое сообщение {index}","mine":False,"edited_at":None,
         "created_at":f"2026-01-01T00:{index:02d}:00Z"} for index in range(1,31)]
OWNED = []
FAVS = []
MINI_PAGE = False
NORMAL_ORDER = {"public_id":"fixture-paid-order","plan_code":"plus","provider":"telegram_stars","status":"paid","amount_kopecks":149,"currency":"XTR","confirmation_url":None,"demo":True,"created_at":NOW,"expires_at":None,"paid_at":NOW}
NORMAL_DETAIL = {"order":NORMAL_ORDER,"payment_id":"synthetic-normal-charge","events":[],"refund_status":None,"can_refund":True}
STARS_REVIEWS = [
    {"event_id":"receipt-1","order_id":None,"charge_id":"synthetic-charge-1","currency":"XTR","total_amount":50,"reason":"Тестовая несопоставленная запись","refund_state":"not_requested","can_refund":True,"can_resolve":False,"created_at":NOW},
    {"event_id":"receipt-2","order_id":"fixture-order","charge_id":"synthetic-charge-2","currency":"XTR","total_amount":100,"reason":"Тестовое дублирование","refund_state":"not_requested","can_refund":False,"can_resolve":True,"created_at":NOW},
]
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
        elif path == "/api/v1/public/listings":
            self.send_json({"items":[LISTING,SECOND],"next_cursor":None,"has_more":False})
        elif path == "/api/v1/public/listings/fixture-pet":
            self.send_json(DETAIL)
        elif path == "/api/v1/discovery/feed":
            if MINI_PAGE and "cursor=" not in self.path:
                self.send_json({"items":[LISTING],"next_cursor":"fixture-next","has_more":True,"quota":QUOTA,"guest":False})
            else:
                self.send_json({"items":[SECOND] if MINI_PAGE else [LISTING,SECOND],"next_cursor":None,"has_more":False,"quota":QUOTA,"guest":False})
        elif path == "/api/v1/discovery/quota":
            self.send_json(QUOTA)
        elif path == "/api/v1/favorites":
            self.send_json({"items":FAVS})
        elif path == "/api/v1/conversations/fixture-chat":
            self.send_json({"conversation":CONV,"messages":MSGS[-10:],"next_cursor":"older","has_more":True})
        elif path == "/api/v1/conversations/fixture-chat/messages":
            self.send_json({"items":MSGS[:-10],"next_cursor":None,"has_more":False})
        elif path == "/api/v1/admin/payments":
            self.send_json({"items":[{**NORMAL_ORDER,"user_name":"Тест"}]})
        elif path == "/api/v1/admin/payments/fixture-paid-order":
            self.send_json(NORMAL_DETAIL)
        elif path == "/api/v1/admin/stars-reviews":
            if ME["user"]["role"] not in ("admin","superadmin") or not ME["user"].get("mfa_verified"):
                self.send_json({},403)
                return
            from urllib.parse import parse_qs
            status = parse_qs(urlparse(self.path).query).get("status",["open"])[0]
            self.send_json({"items":[item for item in STARS_REVIEWS if (item["refund_state"] in ("succeeded","matched")) == (status=="resolved")]})
        elif path == "/api/v1/admin/listings":
            self.send_json({"items": [], "meta": {}})
        elif path == "/api/v1/admin/content-reviews":
            from urllib.parse import parse_qs
            status = parse_qs(urlparse(self.path).query).get("status", ["pending"])[0]
            self.send_json({"items": [item for item in REVIEWS if item["status"] == status]})
        elif path == "/api/v1/listings":
            self.send_json(OWNED)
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
        elif path.endswith("/renew") or path.endswith("/publish"):
            if path.startswith("/api/v1/listings/") and all(body.get(flag) is True for flag in ("confirm_adult","confirm_animal_welfare","confirm_photo_rights","confirm_no_prohibited","confirm_accuracy")):
                listing_id=path.split("/")[-2]
                item=next((row for row in OWNED if row["public_id"] == listing_id),None)
                if item:
                    item["status"]="pending_moderation"
                    self.send_json(item)
                    return
            self.send_json({"error":{"message":"Обязательные подтверждения отсутствуют"}},422)
        elif path == "/api/v1/discovery/swipes":
            self.send_json({"action":body["action"],"remaining":9,"limit":10,"resets_at":NOW,"unlimited":False,
                            "match_created":body["action"]=="like","conversation_public_id":"fixture-chat" if body["action"]=="like" else None})
        elif path == "/api/v1/favorites/pet-1":
            if LISTING not in FAVS: FAVS.append(LISTING)
            self.send_json({})
        elif path == "/api/v1/conversations/fixture-chat/read":
            self.send_json(CONV)
        elif path == "/api/v1/conversations/fixture-chat/messages":
            MSGS.append({"id":"msg-sent","body":body["body"],"mine":True,"edited_at":None,"created_at":"2026-01-01T00:31:00Z"})
            self.send_json(MSGS[-1])
        elif path == "/api/v1/reports":
            self.send_json({"public_id":"fixture-report"})
        elif path == "/api/v1/admin/payments/fixture-paid-order/refund":
            NORMAL_DETAIL["refund_status"]="pending"
            NORMAL_DETAIL["can_refund"]=False
            self.send_json({"error":{"message":"Подтверждение не получено"}},502)
        elif path == "/api/v1/admin/stars-reviews/receipt-1/reconcile":
            self.send_json({"error":{"message":"Доказательство не найдено"}},422)
        elif path == "/api/v1/admin/payments/fixture-paid-order/reconcile-refund":
            NORMAL_DETAIL["refund_status"]="succeeded"
            NORMAL_DETAIL["order"]["status"]="refunded"
            self.send_json(NORMAL_DETAIL)
        elif path == "/api/v1/admin/stars-reviews/receipt-1/refund":
            if ME["user"]["role"]!="superadmin" or not ME["user"].get("mfa_verified") or not STARS_REVIEWS[0]["can_refund"]:
                self.send_json({},403)
                return
            STARS_REVIEWS[0]["refund_state"]="pending"
            STARS_REVIEWS[0]["can_refund"]=False
            self.send_json({"error":{"message":"Подтверждение не получено"}},502)
        elif path == "/api/v1/admin/stars-reviews/receipt-2/resolve":
            if ME["user"]["role"]!="superadmin" or not ME["user"].get("mfa_verified"):
                self.send_json({},403)
                return
            STARS_REVIEWS[1]["refund_state"]="matched"
            STARS_REVIEWS[1]["can_resolve"]=False
            self.send_json(STARS_REVIEWS[1])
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
    global MINI_PAGE
    api = ThreadingHTTPServer(("127.0.0.1", 8000), Fixture)
    threading.Thread(target=api.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_EXECUTABLE", "/usr/bin/chromium"), args=["--no-sandbox"])
        desktop = browser.new_page(viewport={"width": 1440, "height": 1100}, color_scheme="light", reduced_motion="reduce")
        desktop.route("https://telegram.org/**", lambda route: route.abort())
        desktop.goto(BASE + "/")
        expect(desktop.locator("h1")).to_contain_text("Хорошо,")
        expect(desktop.get_by_role("link", name="Открыть сообщество")).to_be_visible()
        expect(desktop.locator(".daily-card")).to_have_count(4)
        check_no_overflow(desktop)
        desktop.evaluate("document.fonts.ready")
        desktop.screenshot(path=ARTIFACTS / "home-desktop.png", animations="disabled")
        desktop.get_by_role("link", name="Открыть сообщество").click()
        expect(desktop.get_by_role("heading", name="Хорошо, когда свои рядом.")).to_be_visible()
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
        expect(desktop.get_by_role("link", name="Открыть сообщество")).to_be_visible()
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
            mobile.goto(BASE + "/")
            expect(mobile.get_by_role("link", name="Открыть сообщество")).to_be_visible()
            check_no_overflow(mobile)
            mobile.screenshot(path=ARTIFACTS / f"home-dark-{width}.png", full_page=True, animations="disabled")
            mobile.get_by_role("link", name="Открыть сообщество").click()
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
        # Core journeys against a synthetic pet directory, matching and messages.
        desktop.goto(BASE + "/search")
        expect(desktop.get_by_role("heading", name="Луна", exact=True)).to_be_visible()
        desktop.screenshot(path=ARTIFACTS / "search-desktop.png", animations="disabled")
        desktop.get_by_role("link", name="Луна", exact=False).click()
        expect(desktop.get_by_text("Тестовая анкета без реальных данных")).to_be_visible()
        desktop.screenshot(path=ARTIFACTS / "listing-desktop.png", animations="disabled")
        fav = desktop.get_by_role("button", name="В избранное",exact=True)
        fav.click()
        expect(desktop.get_by_role("button",name="В избранном",exact=True)).to_have_attribute("aria-pressed","true")
        desktop.get_by_role("button", name="Написать владельцу").click()
        expect(desktop.get_by_role("dialog",name="Начать переписку")).to_be_visible()
        desktop.keyboard.press("Escape")
        desktop.goto(BASE + "/discovery")
        expect(desktop.get_by_role("heading",name="Луна",exact=True).first).to_be_visible()
        desktop.get_by_role("button",name="Нравится (стрелка вправо)").click()
        expect(desktop.get_by_role("dialog",name="Это взаимно")).to_be_visible()
        swipe_count = len([path for path,_,_ in WRITES if path=="/api/v1/discovery/swipes"])
        desktop.keyboard.press("ArrowRight")
        expect(desktop.get_by_role("dialog",name="Это взаимно")).to_be_visible()
        assert len([path for path,_,_ in WRITES if path=="/api/v1/discovery/swipes"])==swipe_count
        desktop.get_by_role("link",name="Открыть чат").click()
        expect(desktop.get_by_text("Тестовое сообщение 30",exact=True)).to_be_visible()
        desktop.get_by_role("button",name="Показать более ранние").click()
        expect(desktop.get_by_text("Тестовое сообщение 1",exact=True)).to_be_visible()
        desktop.wait_for_timeout(4500)
        expect(desktop.get_by_text("Тестовое сообщение 1",exact=True)).to_be_visible()
        desktop.get_by_label("Сообщение",exact=True).fill("Локальный тест переписки")
        desktop.get_by_role("button",name="Отправить",exact=True).click()
        expect(desktop.get_by_text("Локальный тест переписки",exact=True)).to_be_visible()
        expect(desktop.get_by_text("Тестовое сообщение 1",exact=True)).to_be_visible()
        desktop.screenshot(path=ARTIFACTS / "chat-fixture.png",full_page=True)
        MINI_PAGE=True
        mini.goto(BASE + "/tg")
        expect(mini.get_by_role("heading",name="Луна",exact=True)).to_be_visible(timeout=15000)
        mini.screenshot(path=ARTIFACTS / "miniapp-discovery.png", animations="disabled")
        mini.get_by_role("button",name="Пропустить",exact=True).click()
        expect(mini.get_by_role("button",name="Загрузить ещё")).to_be_visible()
        mini.get_by_role("button",name="Загрузить ещё").click()
        expect(mini.get_by_role("heading",name="Оскар",exact=True)).to_be_visible()
        MINI_PAGE=False
        mini.goto(BASE + "/tg/subscription")
        # Renew and re-publish require five new confirmations; cancellation sends nothing.
        OWNED.extend([{**LISTING,"public_id":"owned-1","title":"Тестовое истёкшее объявление","updated_at":NOW,"status":"expired"},
                      {**LISTING,"public_id":"owned-2","title":"Тестовый черновик","updated_at":NOW,"status":"draft"}])
        desktop.goto(BASE + "/account/listings")
        desktop.get_by_role("button",name="Продлить",exact=True).click()
        renew=desktop.get_by_role("dialog",name="Продлить объявление")
        expect(renew).to_be_visible()
        submit=renew.get_by_role("button",name="Отправить на проверку")
        expect(submit).to_be_disabled()
        expect(renew.get_by_role("checkbox",checked=False)).to_have_count(5)
        renew.get_by_role("button",name="Отмена",exact=True).click()
        assert not any(path.endswith("/renew") for path,_,_ in WRITES)
        desktop.get_by_role("button",name="Продлить",exact=True).click()
        for checkbox in renew.get_by_role("checkbox").all():
            checkbox.check()
        submit.click()
        expect(renew).to_have_count(0)
        assert any(path=="/api/v1/listings/owned-1/renew" and all(body.values()) for path,body,_ in WRITES)
        desktop.get_by_role("button",name="Опубликовать",exact=True).click()
        publish=desktop.get_by_role("dialog",name="Отправить на проверку")
        expect(publish.get_by_role("checkbox",checked=False)).to_have_count(5)
        publish.get_by_role("button",name="Отмена",exact=True).click()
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
        # Authentic-unmatched Stars review UI mock only: permissions, explicit confirmation, uncertain refund refetch.
        desktop.goto(BASE + "/admin/payments/stars-reviews")
        expect(desktop.get_by_role("heading",name="Нет доступа к сверке Stars")).to_be_visible()
        ME["user"] = {**ME["user"],"role":"admin"}
        desktop.goto(BASE + "/admin/payments/stars-reviews")
        expect(desktop.get_by_role("heading",name="Сверка Stars",exact=True)).to_be_visible()
        expect(desktop.get_by_text("Тестовая несопоставленная запись")).to_be_visible()
        expect(desktop.get_by_role("button",name="Запросить возврат Stars")).to_have_count(0)
        expect(desktop.get_by_role("button",name="Закрыть сверку")).to_have_count(0)
        ME["user"] = {**ME["user"],"role":"superadmin"}
        desktop.goto(BASE + "/admin/payments/stars-reviews")
        refund=desktop.get_by_role("button",name="Запросить возврат Stars")
        refund.click()
        review=desktop.get_by_role("dialog",name="Подтвердить запрос возврата")
        expect(review.get_by_text("synthetic-charge-1",exact=True)).to_be_visible()
        expect(review.get_by_text("50 XTR",exact=True)).to_be_visible()
        confirm=review.get_by_role("button",name="Подтвердить запрос возврата")
        expect(confirm).to_be_disabled()
        review.get_by_label("Обоснование решения").fill("Локальная тестовая сверка")
        expect(confirm).to_be_disabled()
        review.get_by_role("checkbox").check()
        review.get_by_role("button",name="Отмена",exact=True).click()
        assert not any(path=="/api/v1/admin/stars-reviews/receipt-1/refund" for path,_,_ in WRITES)
        refund.click()
        review.get_by_label("Обоснование решения").fill("Локальная тестовая сверка")
        review.get_by_role("checkbox").check()
        confirm.click()
        expect(desktop.get_by_text("Возврат ожидает подтверждения",exact=True)).to_be_visible()
        expect(desktop.get_by_role("button",name="Запросить возврат Stars")).to_have_count(0)
        expect(desktop.get_by_text("Возврат не подтверждён.",exact=False)).to_be_visible()
        desktop.get_by_role("button",name="Проверить статус в Telegram").click()
        expect(desktop.get_by_text("Подтверждение в истории Telegram не найдено.",exact=False)).to_be_visible()
        expect(desktop.get_by_text("Возврат ожидает подтверждения",exact=True)).to_be_visible()
        expect(desktop.get_by_role("button",name="Запросить возврат Stars")).to_have_count(0)

        desktop.get_by_role("button",name="Закрыть сверку",exact=True).click()
        close=desktop.get_by_role("dialog",name="Закрыть сверку")
        expect(close.get_by_text("Деньги не переводятся",exact=False)).to_be_visible()
        close.get_by_label("Обоснование решения").fill("Локальный тест: сопоставлено")
        close.get_by_role("checkbox").check()
        close.get_by_role("button",name="Закрыть запись").click()
        expect(close).to_have_count(0)
        desktop.get_by_role("button",name="Закрытые",exact=True).click()
        expect(desktop.get_by_text("Сопоставлено с заказом",exact=True)).to_be_visible()
        assert len([path for path,_,_ in WRITES if path=="/api/v1/admin/stars-reviews/receipt-1/refund"])==1
        # Existing paid order admin views must use exact XTR, not RUB, and never retry uncertainty.
        desktop.goto(BASE + "/admin/payments")
        expect(desktop.get_by_text("149 XTR",exact=True)).to_be_visible()
        desktop.screenshot(path=ARTIFACTS / "admin-payments.png", animations="disabled")
        desktop.get_by_role("link",name="Открыть",exact=True).click()
        expect(desktop.get_by_text("149 XTR",exact=True)).to_be_visible()
        desktop.get_by_role("button",name="Запросить возврат",exact=True).click()
        normal=desktop.get_by_role("dialog",name="Подтвердить запрос возврата")
        expect(normal.get_by_text("synthetic-normal-charge",exact=True)).to_be_visible()
        confirm=normal.get_by_role("button",name="Подтвердить запрос возврата")
        expect(confirm).to_be_disabled()
        normal.get_by_label("Причина возврата").fill("Только локальная тестовая сверка")
        normal.get_by_role("checkbox").check()
        confirm.click()
        expect(desktop.get_by_text("Возврат ожидает подтверждения провайдера.",exact=False)).to_be_visible()
        expect(desktop.get_by_role("button",name="Запросить возврат",exact=True)).to_have_count(0)
        desktop.get_by_role("button",name="Проверить статус в Telegram").click()
        expect(desktop.get_by_text("Сверка подтвердила исходящий возврат в Telegram.",exact=False)).to_be_visible()
        expect(desktop.get_by_text("Возврат подтверждён.",exact=True)).to_be_visible()
        expect(desktop.get_by_role("button",name="Запросить возврат",exact=True)).to_have_count(0)
        assert len([path for path,_,_ in WRITES if path=="/api/v1/admin/payments/fixture-paid-order/refund"])==1
        assert len([path for path,_,_ in WRITES if path=="/api/v1/admin/payments/fixture-paid-order/reconcile-refund"])==1
        desktop.goto(BASE + "/login?next=%2F%5Cevil.example")
        expect(desktop).to_have_url(BASE + "/account")
        browser.close()
    api.shutdown()
    assert not any(method == "POST" and path in ("/api/v1/billing/orders", "/api/v1/billing/stars/invoice") for method,path in REQUESTS)
    print("Community, mobile/dark layout, pilot gates, Telegram checkout guard, consent/MFA, report focus, admin moderation, search/listing, discovery/match, chat and listing renew consent and mocked Stars review: passed")


if __name__ == "__main__":
    main()
