"""
Бот магазина VPN (без админки — она в отдельном процессе).

Запуск магазина:
  python bot.py

Админ-бот (тот же .env: ADMIN_BOT_TOKEN, BOT_TOKEN для ЛС клиентам):
  python admin_bot.py

Оба сразу в одном процессе:
  python run_all.py
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import load_settings
from crypto_checker import crypto_checker_loop
from database import Database
from handlers import faq, payment_crypto, payment_stars, support, user
from middlewares import BlockMiddleware, InjectMiddleware
from order_timeouts import order_timeouts_loop
from reminders import reminders_loop


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    if not settings.admin_ids:
        logging.warning("ADMIN_IDS пуст — уведомления админам не уйдут.")

    db = Database()
    await db.connect()

    bot = Bot(settings.bot_token)
    admin_notify_bot = (
        Bot(settings.admin_bot_token) if settings.admin_bot_token else None
    )
    if settings.admin_ids and not admin_notify_bot:
        logging.warning(
            "ADMIN_BOT_TOKEN не задан — уведомления админам уйдут от бота магазина."
        )
    dp = Dispatcher(storage=MemoryStorage())

    dp.update.middleware(InjectMiddleware(db, settings, admin_notify_bot))
    dp.update.middleware(BlockMiddleware(db))

    dp.include_router(payment_stars.router)
    dp.include_router(payment_crypto.router)
    dp.include_router(faq.router)
    dp.include_router(support.router)
    dp.include_router(user.router)

    async def on_startup(bot: Bot) -> None:
        asyncio.create_task(reminders_loop(bot, db))
        asyncio.create_task(order_timeouts_loop(bot, admin_notify_bot, db, settings))
        asyncio.create_task(crypto_checker_loop(bot, db, settings))

    dp.startup.register(on_startup)

    try:
        await dp.start_polling(bot)
    finally:
        await db.close()
        if admin_notify_bot:
            await admin_notify_bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
