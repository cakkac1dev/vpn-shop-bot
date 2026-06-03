"""Авто-отмена заявок на ручную оплату по таймауту."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot

from database import Database
from utils.notify import notify_admins

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def run_order_timeouts_pass(
    shop_bot: Bot,
    admin_notify_bot: Bot | None,
    db: Database,
    settings,
) -> None:
    hours = int(settings.manual_order_timeout_hours)
    if hours <= 0:
        return
    before = _utcnow() - timedelta(hours=hours)
    before_iso = before.isoformat()
    rows = await db.list_pending_manual_orders_created_before(before_iso)
    for row in rows:
        oid = int(row["id"])
        uid = int(row["user_id"])
        plan_code = str(row["plan_code"])
        price_rub = int(row["price_rub"])
        ok = await db.cancel_order(oid)
        if not ok:
            continue
        try:
            await shop_bot.send_message(
                uid,
                "Заявка на оплату отменена: истекло время ожидания. "
                "При необходимости оформите новую в «Купить VPN».",
            )
        except Exception:
            logger.debug("timeout notify user fail oid=%s uid=%s", oid, uid, exc_info=True)

        if settings.admin_ids:
            await notify_admins(
                shop_bot,
                settings.admin_ids,
                (
                    f"Авто-отмена заявки #{oid} (таймаут {hours} ч., ожидание оплаты)\n"
                    f"user_id: {uid}\n"
                    f"Тариф: {plan_code}, сумма: {price_rub} ₽"
                ),
                admin_notify_bot=admin_notify_bot,
            )


async def order_timeouts_loop(
    shop_bot: Bot,
    admin_notify_bot: Bot | None,
    db: Database,
    settings,
) -> None:
    await asyncio.sleep(180)
    while True:
        try:
            await run_order_timeouts_pass(shop_bot, admin_notify_bot, db, settings)
        except Exception:
            logger.exception("order timeouts pass")
        await asyncio.sleep(900)
