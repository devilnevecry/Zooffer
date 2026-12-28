from __future__ import annotations

from aiogram import F, Router
from aiogram.types import Message, PreCheckoutQuery
from sqlalchemy.ext.asyncio import AsyncSession
from zooffer.core.errors import AppError
from zooffer.services import billing_service

from .. import services

router = Router(name="payments")


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery, db: AsyncSession) -> None:
    """Validate a Stars invoice before Telegram charges the user."""
    if query.currency != "XTR":
        await query.answer(ok=False, error_message="Оплата возможна только в Telegram Stars.")
        return
    try:
        await services.validate_stars_precheckout(
            db,
            payload=query.invoice_payload,
            total_amount=query.total_amount,
            telegram_user_id=query.from_user.id,
            query_id=query.id,
            currency=query.currency,
        )
    except AppError as exc:
        await query.answer(ok=False, error_message=exc.message)
        return
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment(
    message: Message,
    db: AsyncSession,
) -> None:
    payment = message.successful_payment
    if payment is None:
        return
    payer_id = message.from_user.id if message.from_user else 0
    try:
        order = await services.confirm_stars_payment(
            db,
            payload=payment.invoice_payload,
            charge_id=payment.telegram_payment_charge_id,
            telegram_user_id=payer_id,
            total_amount=payment.total_amount,
            currency=payment.currency,
        )
    except AppError as exc:
        await db.rollback()
        await billing_service.record_stars_receipt_for_review(
            db,
            payload=payment.invoice_payload,
            charge_id=payment.telegram_payment_charge_id,
            telegram_user_id=payer_id,
            total_amount=payment.total_amount,
            currency=payment.currency,
            reason=exc.code,
        )
        if message.chat.type != "private":
            return
        await message.answer(
            "Платёж получен и передан на проверку. Напишите в /paysupport, приложив номер платежа."
        )
        return
    if message.chat.type != "private":
        return
    await message.answer(
        "<b>Оплата получена</b>\n\n"
        f"Подписка активирована. Номер заказа: <code>{order.id}</code>.\n"
        "Продление ручное: автоматических списаний нет. Управление — в /subscription."
    )


@router.message(F.refunded_payment)
async def refunded_payment(message: Message, db: AsyncSession) -> None:
    payment = message.refunded_payment
    if payment is None:
        return
    # Telegram's authenticated refund receipt carries the original invoice and charge.
    try:
        await billing_service.confirm_stars_refund(
            db,
            payload=payment.invoice_payload,
            charge_id=payment.telegram_payment_charge_id,
            total_amount=payment.total_amount,
            currency=payment.currency,
        )
    except AppError as exc:
        await db.rollback()
        try:
            completed = await billing_service.complete_unmatched_stars_refund(
                db,
                charge_id=payment.telegram_payment_charge_id,
                total_amount=payment.total_amount,
                currency=payment.currency,
            )
            if completed is not None:
                return
        except AppError:
            await db.rollback()
        await billing_service.record_stars_receipt_for_review(
            db,
            payload=payment.invoice_payload,
            charge_id=payment.telegram_payment_charge_id,
            telegram_user_id=message.from_user.id if message.from_user else 0,
            total_amount=payment.total_amount,
            currency=payment.currency,
            reason=f"refund:{exc.code}",
        )
