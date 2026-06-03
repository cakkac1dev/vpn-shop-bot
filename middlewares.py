from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware, Bot
from aiogram.types import CallbackQuery, Message, PreCheckoutQuery, TelegramObject

from config import Settings
from database import Database


class InjectMiddleware(BaseMiddleware):
    def __init__(
        self,
        db: Database,
        settings: Settings,
        admin_notify_bot: Bot | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._admin_notify_bot = admin_notify_bot

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        data["db"] = self._db
        data["settings"] = self._settings
        data["admin_notify_bot"] = self._admin_notify_bot
        # Inject user language for i18n — никогда не роняем апдейт
        try:
            user = data.get("event_from_user")
            data["lang"] = await self._db.get_user_language(user.id) if user else "ru"
        except Exception:
            data["lang"] = "ru"
        return await handler(event, data)


class BlockMiddleware(BaseMiddleware):
    def __init__(self, db: Database) -> None:
        self._db = db

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None:
            if isinstance(event, Message):
                user = event.from_user
            elif isinstance(event, CallbackQuery):
                user = event.from_user
            elif isinstance(event, PreCheckoutQuery):
                user = event.from_user
        if user and await self._db.is_blocked(user.id):
            if isinstance(event, Message):
                await event.answer("Доступ ограничен.")
            elif isinstance(event, CallbackQuery):
                await event.answer("Доступ ограничен.", show_alert=True)
            elif isinstance(event, PreCheckoutQuery):
                await event.answer(ok=False, error_message="Доступ ограничен.")
            return None
        return await handler(event, data)
