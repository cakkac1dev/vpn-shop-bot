"""
Один процесс: бот магазина + админ-бот (общая БД).

Требуется в .env: BOT_TOKEN, ADMIN_BOT_TOKEN, ADMIN_IDS.

Запуск:
  python run_all.py
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from admin_app.middlewares import AdminInjectMiddleware, AdminOnlyMiddleware
from admin_app.router import router as admin_router
from config import load_admin_bot_settings, load_settings
from crypto_checker import crypto_checker_loop
from database import Database
from handlers import faq, payment_crypto, payment_stars, support, user
from middlewares import BlockMiddleware, InjectMiddleware
from order_timeouts import order_timeouts_loop
from reminders import reminders_loop


async def run_shop(
    shop_bot: Bot,
    admin_notify_bot: Bot | None,
    db: Database,
    settings,
) -> None:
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
    await dp.start_polling(shop_bot)


async def run_admin(admin_bot: Bot, shop_bot: Bot, db: Database, admin_settings) -> None:
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.middleware(AdminInjectMiddleware(db, admin_settings, shop_bot))
    dp.update.middleware(AdminOnlyMiddleware(admin_settings))
    dp.include_router(admin_router)
    await dp.start_polling(admin_bot)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    shop_settings = load_settings()
    if not shop_settings.admin_bot_token:
        raise SystemExit("В .env добавьте ADMIN_BOT_TOKEN для режима run_all.py")
    admin_settings = load_admin_bot_settings()

    db = Database()
    await db.connect()

    shop_bot = Bot(shop_settings.bot_token)
    admin_bot = Bot(admin_settings.bot_token)

    try:
        await asyncio.gather(
            run_shop(shop_bot, admin_bot, db, shop_settings),
            run_admin(admin_bot, shop_bot, db, admin_settings),
        )
    finally:
        await db.close()
        await shop_bot.session.close()
        await admin_bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
