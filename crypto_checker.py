"""Фоновая задача: каждые 30 с проверяет оплаченные крипто-инвойсы CryptoPay."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from aiogram import Bot

from config import PLANS, Settings
from database import Database, PLAN_MONTHS
from handlers.payment_crypto import get_invoices
from utils.i18n import t
from utils.subscription import resolve_access_for_device

logger = logging.getLogger(__name__)


async def _resolve_access(db: Database, settings: Settings, user_id: int, plan_code: str, oid: int) -> str:
    """Выдача по выбранному устройству (ПК → VLESS, мобила → склад)."""
    device = await db.get_pending_device(user_id)
    access = await resolve_access_for_device(db, user_id, plan_code, oid, device)
    if access:
        return access
    return (
        f"Crypto ({settings.crypto_asset}) paid.\n"
        "Ключ будет выдан в ближайшее время. Напишите в поддержку."
    )


async def _deliver(bot: Bot, db: Database, settings: Settings, order) -> None:
    oid = int(order["id"])
    user_id = int(order["user_id"])
    plan_code = str(order["plan_code"])
    months = PLAN_MONTHS.get(plan_code, 1)

    access = await _resolve_access(db, settings, user_id, plan_code, oid)

    updated = await db.mark_order_paid(
        oid, access, months,
        referral_bonus_days=settings.referral_bonus_days,
    )
    if not updated:
        return

    lang = await db.get_user_language(user_id)
    sub = await db.get_subscription(user_id)
    exp = "—"
    if sub:
        try:
            exp = datetime.fromisoformat(str(sub["expires_at"])).strftime("%d.%m.%Y %H:%M UTC")
        except ValueError:
            exp = str(sub["expires_at"])

    plan_title = PLANS.get(plan_code, {}).get("title", plan_code)
    text = t("access_delivered", lang, title=plan_title, expires=exp, key=access)
    if await db.get_pending_device(user_id) == "pc":
        text += t("pc_hint", lang)
    try:
        await bot.send_message(user_id, text, parse_mode="HTML")
    except Exception:
        logger.warning("Could not notify user %s about crypto payment order #%s", user_id, oid)


async def crypto_checker_loop(bot: Bot, db: Database, settings: Settings) -> None:
    await asyncio.sleep(60)
    while True:
        try:
            await _check_pass(bot, db, settings)
        except Exception:
            logger.exception("crypto_checker pass failed")
        await asyncio.sleep(30)


async def _check_pass(bot: Bot, db: Database, settings: Settings) -> None:
    if not settings.crypto_bot_token:
        return
    orders = await db.list_pending_crypto_orders()
    if not orders:
        return

    invoice_ids = [str(o["crypto_invoice_id"]) for o in orders if o["crypto_invoice_id"]]
    if not invoice_ids:
        return

    invoices = await get_invoices(settings.crypto_bot_token, invoice_ids)
    paid = {
        str(inv["invoice_id"])
        for inv in invoices
        if inv.get("status") == "paid"
    }
    if not paid:
        return

    for order in orders:
        iid = str(order["crypto_invoice_id"] or "")
        if iid in paid:
            await _deliver(bot, db, settings, order)
