import os
import re
from html import escape
from pathlib import Path

from fastapi import HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from .auth import local, origin, session
from .db import DB

root = Path("web/dist")
pages = {
    "": (
        "Питомцы рядом",
        "Pets nearby",
        "Знакомства владельцев собак и кошек, прогулки и помощь в вашем городе.",
        "Connect with dog and cat owners, arrange walks and find help nearby.",
    ),
    "safety": (
        "Безопасность",
        "Safety",
        "Подбор требует взаимного согласия. Проверка документов не заменяет приём у ветеринара. Не указывайте адрес и телефон.",
        "Matching requires mutual consent. Document checks cannot replace a vet visit. Keep your address and phone private.",
    ),
    "about": (
        "О проекте",
        "About Zooffer",
        "Zooffer объединяет владельцев собак и кошек. Базовые функции и помощь в поиске питомца бесплатны.",
        "Zooffer brings dog and cat owners together. Core features and lost pet alerts are free.",
    ),
    "cities/pilot": (
        "Город пилота",
        "Pilot city",
        "Город запуска ещё не утверждён. Геолокация не нужна.",
        "The pilot city is pending approval. No GPS needed.",
    ),
    "privacy": (
        "Приватность",
        "Privacy",
        "Версия v1 для локального теста. Сохраняем логин, район, анкеты и сообщения до удаления аккаунта. Публикации доступны участникам после модерации. Экспорт и удаление в настройках. Не используйте настоящие данные.",
        "Local test v1. Login, area, profiles and messages are stored until account removal. Moderated posts are shared with members. Export and erase in Settings. Use synthetic data only.",
    ),
}
allowed = re.compile(
    r"(staff|app/(onboarding|feed|discover|pets|map|inbox|settings|plus|walks|lost|services|groups|shelters|market|matches|posts|notifications)(/[a-f0-9-]{36}|/new)?)"
)


def page(req: Request, path: str, c: DB) -> Response:
    if path == "robots.txt":
        return Response(
            f"User-agent: *\nDisallow: /app/\nDisallow: /api/\nDisallow: /staff\nSitemap: {origin}/sitemap.xml",
            media_type="text/plain",
        )
    if path == "sitemap.xml":
        urls = "".join(
            f"<url><loc>{escape(origin)}/{slug}{lang}</loc></url>"
            for slug in ("", "about", "safety")
            for lang in ("", "?lang=en")
        )
        return Response(
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + urls
            + "</urlset>",
            media_type="application/xml",
        )
    file = (root / path).resolve()
    if (
        root.resolve() in file.parents
        and file.is_file()
        and file.suffix in (".js", ".css", ".svg", ".woff2", ".png", ".txt")
    ):
        return FileResponse(file)
    if path not in pages and not allowed.fullmatch(path):
        raise HTTPException(404, "missing")
    if (
        path not in pages
        and path != "app/onboarding"
        and not c.execute(
            "select owner from sessions where digest=%s and expires>now()",
            (session(req),),
        ).fetchone()
    ):
        return RedirectResponse(
            "/app/onboarding",
            headers={"X-Robots-Tag": "noindex", "Cache-Control": "no-store"},
        )
    en = req.query_params.get("lang") == "en"
    meta = '<meta name="zo-local" content="' + str(int(local)) + '">'
    body = ""
    if path in pages:
        title = pages[path][int(en)]
        summary = pages[path][int(en) + 2]
        url = escape(origin + "/" + path)
        canonical = url + ("?lang=en" if en else "")
        meta += f'<meta name="description" content="{summary}"><meta property="og:title" content="{title} · Zooffer"><link rel="canonical" href="{canonical}"><link rel="alternate" hreflang="en" href="{url}?lang=en"><link rel="alternate" hreflang="ru" href="{url}">'
        body = f'<main><h1>{title}</h1><p>{summary}</p><a href="/app/onboarding">Zooffer</a></main>'
    else:
        title = "Zooffer"
    if path == "cities/pilot" or path == "privacy" or path not in pages:
        meta += '<meta name="robots" content="noindex">'
    template = (
        (root / "index.html")
        .read_text()
        .replace("<title>Zooffer</title>", f"<title>{title} · Zooffer</title>" + meta)
    )
    base = os.getenv("TILES", "")
    if (
        base
        and re.fullmatch(r"https://[a-zA-Z0-9.-]+/[a-zA-Z0-9/{}/._-]+", base)
        and os.getenv("ATTRIBUTION")
    ):
        template = template.replace(
            "</head>",
            f'<meta name="tiles" content="{base}"><meta name="credit" content="{escape(os.environ["ATTRIBUTION"])}"></head>',
        )
    return HTMLResponse(
        template.replace(
            '<div id="root"></div>', f'<div id="root">{body}</div>'
        ).replace('lang="ru"', 'lang="en"' if en else 'lang="ru"')
    )
