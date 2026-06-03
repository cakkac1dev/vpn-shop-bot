"""Напоминания о скором окончании подписки (фоновая задача)."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from database import Database
from utils.i18n import t

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _renew_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t("buy_btn", lang), callback_data="hub:buy")]]
    )


async def run_reminders_pass(bot: Bot, db: Database) -> None:
    rows = await db.list_subscriptions_for_reminders()
    now = _utcnow()
    for r in rows:
        uid = int(r["user_id"])
        if await db.is_blocked(uid):
            continue
        try:
            exp = datetime.fromisoformat(str(r["expires_at"]))
        except ValueError:
            continue

        lang = await db.get_user_language(uid)
        delta_sec = (exp - now).total_seconds()
        days_left = delta_sec / 86400.0

        if 2.0 <= days_left <= 3.0 and not int(r["reminder_3d"]):
            try:
                await bot.send_message(uid, t("reminder_3d", lang), parse_mode="HTML", reply_markup=_renew_kb(lang))
                await db.set_subscription_reminder_flag(uid, "reminder_3d")
            except Exception:
                logger.debug("reminder 3d fail uid=%s", uid, exc_info=True)

        elif 0.0 < days_left <= 1.0 and not int(r["reminder_1d"]):
            try:
                await bot.send_message(uid, t("reminder_1d", lang), parse_mode="HTML", reply_markup=_renew_kb(lang))
                await db.set_subscription_reminder_flag(uid, "reminder_1d")
            except Exception:
                logger.debug("reminder 1d fail uid=%s", uid, exc_info=True)

        elif exp <= now and not int(r["reminder_expired"]):
            try:
                await bot.send_message(uid, t("reminder_expired", lang), parse_mode="HTML", reply_markup=_renew_kb(lang))
                await db.set_subscription_reminder_flag(uid, "reminder_expired")
            except Exception:
                logger.debug("reminder exp fail uid=%s", uid, exc_info=True)


async def reminders_loop(bot: Bot, db: Database) -> None:
    await asyncio.sleep(120)
    while True:
        try:
            await run_reminders_pass(bot, db)
        except Exception:
            logger.exception("reminders pass")
        await asyncio.sleep(3600)
