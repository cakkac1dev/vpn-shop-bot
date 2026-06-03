"""Запуск админ-бота (отдельный процесс)."""

from __future__ import annotations

import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import load_admin_bot_settings
from database import Database

from .middlewares import AdminInjectMiddleware, AdminOnlyMiddleware
from .router import router as admin_router


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_admin_bot_settings()

    shop_token = os.getenv("BOT_TOKEN", "").strip()
    shop_bot: Bot | None
    if shop_token:
        shop_bot = Bot(shop_token)
    else:
        shop_bot = None
        logging.warning(
            "BOT_TOKEN не найден в .env: ответы тикетов, выдача ключей и рассылка "
            "будут отправляться с админ-бота (пользователь должен был написать ему /start)."
        )

    db = Database()
    await db.connect()

    bot = Bot(settings.bot_token)
    dp = Dispatcher(storage=MemoryStorage())

    dp.update.middleware(AdminInjectMiddleware(db, settings, shop_bot))
    dp.update.middleware(AdminOnlyMiddleware(settings))
    dp.include_router(admin_router)

    try:
        await dp.start_polling(bot)
    finally:
        await db.close()
        await bot.session.close()
        if shop_bot is not None:
            await shop_bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
