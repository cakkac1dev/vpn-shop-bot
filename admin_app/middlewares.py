"""Middleware для админ-бота: БД, настройки, опционально клиент магазин-бота для ЛС пользователям."""

from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from config import Settings
from database import Database


class AdminInjectMiddleware(BaseMiddleware):
    def __init__(self, db: Database, settings: Settings, shop_bot) -> None:
        self._db = db
        self._settings = settings
        self._shop_bot = shop_bot

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        data["db"] = self._db
        data["settings"] = self._settings
        data["shop_bot"] = self._shop_bot
        return await handler(event, data)


class AdminOnlyMiddleware(BaseMiddleware):
    """Только user_id из ADMIN_IDS."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        uid = data.get("event_from_user")
        if uid is None:
            if isinstance(event, Message):
                uid = event.from_user
            elif isinstance(event, CallbackQuery):
                uid = event.from_user
        user_id = uid.id if uid else None
        if user_id is None or user_id not in self._settings.admin_ids:
            if isinstance(event, Message):
                await event.answer("Этот бот только для администраторов сервиса.")
            elif isinstance(event, CallbackQuery):
                await event.answer("Нет доступа.", show_alert=True)
            return None
        return await handler(event, data)
