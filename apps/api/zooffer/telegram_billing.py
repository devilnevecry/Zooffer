"""Explicit Telegram Stars methods. No URLs or authorization material in errors or logs."""

import asyncio
import re
from typing import Any, Literal

import httpx

from .config import Settings, settings

type Method = Literal[
    "createInvoiceLink",
    "answerPreCheckoutQuery",
    "refundStarPayment",
    "getStarTransactions",
    "sendMessage",
    "getMe",
    "getWebhookInfo",
]


class BotUnavailable(Exception):
    """A timeout may mean Telegram processed the operation. Never retry a refund on this signal."""


async def exchange(
    cfg: Settings,
    method: Method,
    data: dict[str, Any],
    seconds: float,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Any:
    if (
        cfg.billing != "telegram"
        or not cfg.bot_token
        or not cfg.external
        or not cfg.billing_approval
    ):
        raise BotUnavailable
    path = "test/" if cfg.bot_network == "sandbox" else ""
    url = f"https://api.telegram.org/bot{cfg.bot_token.get_secret_value()}/{path}{method}"
    try:
        async with (
            asyncio.timeout(seconds),
            httpx.AsyncClient(
                timeout=seconds, trust_env=False, transport=transport, follow_redirects=False
            ) as client,
        ):
            response = await client.post(url, json=data)
            if response.status_code != 200 or len(response.content) > 1_000_000:
                raise BotUnavailable
            answer = response.json()
            if (
                not isinstance(answer, dict)
                or answer.get("ok") is not True
                or "result" not in answer
            ):
                raise BotUnavailable
            return answer["result"]
    except (TimeoutError, httpx.HTTPError, ValueError, UnicodeError, RecursionError):
        raise BotUnavailable from None


def call(method: Method, data: dict[str, Any], seconds: float = 5) -> Any:
    cfg = settings()
    if seconds <= 0 or cfg.billing == "off":
        raise BotUnavailable
    if cfg.billing == "simulated" and cfg.mode == "test":
        if method == "getStarTransactions":
            return {"transactions": []}
        return True
    return asyncio.run(exchange(cfg, method, data, seconds))


def invoice_link(payload: str, amount: int) -> str | None:
    if settings().billing == "simulated" and settings().mode == "test":
        return None
    link = call(
        "createInvoiceLink",
        {
            "title": "Zooffer Plus · 30 days",
            "description": "Saved discovery filters for 30 days. No automatic renewal. Use /paysupport for help.",
            "payload": payload,
            "provider_token": "",
            "currency": "XTR",
            "prices": [{"label": "Zooffer Plus", "amount": amount}],
        },
    )
    if not isinstance(link, str) or not re.fullmatch(
        r"https://t\.me/(?:\$|invoice/)[A-Za-z0-9_-]{1,192}", link
    ):
        raise BotUnavailable
    return link


def answer(query: str, accepted: bool, seconds: float) -> None:
    data: dict[str, Any] = {"pre_checkout_query_id": query, "ok": accepted}
    if not accepted:
        data["error_message"] = (
            "Счёт недоступен. Откройте Zooffer заново. / Invoice unavailable. Reopen Zooffer."
        )
    if call("answerPreCheckoutQuery", data, min(4.0, seconds)) is not True:
        raise BotUnavailable


def refund(payer: int, charge: str) -> None:
    if (
        call("refundStarPayment", {"user_id": payer, "telegram_payment_charge_id": charge})
        is not True
    ):
        raise BotUnavailable


def paysupport(chat: int) -> None:
    url = settings().origin + "/app/plus"
    result = call(
        "sendMessage",
        {
            "chat_id": chat,
            "text": f"Помощь с оплатой и возвратами · Payment help and refunds\n{url}\nНе отправляйте коды и данные карты. Never share codes or card details.",
            "link_preview_options": {"is_disabled": True},
        },
    )
    if result is not True and (not isinstance(result, dict) or "message_id" not in result):
        raise BotUnavailable
