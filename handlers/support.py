"""Тикеты поддержки: пользователь пишет текст, админ отвечает в админ-боте."""

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import Settings
from database import Database
from states import SupportStates
from utils.notify import buyer_label, notify_admins

router = Router(name="support")


@router.callback_query(F.data == "ticket:new")
async def ticket_start(cq: CallbackQuery, state: FSMContext) -> None:
    if cq.from_user is None:
        await cq.answer()
        return
    await state.set_state(SupportStates.waiting_ticket_body)
    if cq.message:
        await cq.message.edit_text(
            "Опишите проблему одним сообщением (можно приложить детали). "
            "Мы создадим тикет и передадим администраторам."
        )
    await cq.answer()


@router.message(SupportStates.waiting_ticket_body, F.text)
async def ticket_submit(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
    admin_notify_bot: Bot | None = None,
) -> None:
    if message.from_user is None:
        return
    body = (message.text or "").strip()
    if len(body) < 5:
        await message.answer("Слишком коротко. Опишите проблему чуть подробнее.")
        return
    tid = await db.create_ticket(message.from_user.id, body[:4000])
    await state.clear()
    await message.answer(
        "Обращение принято. Ожидайте ответа здесь в Telegram.\n"
        "Если срочно — можно также написать в поддержку через кнопку меню."
    )
    buyer = buyer_label(message.from_user)
    admin_hint = ""
    if settings.admin_bot_username:
        admin_hint = (
            f"\n\nОтветить можно в админ-боте @{settings.admin_bot_username}:\n"
            f"/reply_ticket {tid} ваш текст"
        )
    else:
        admin_hint = (
            f"\n\nОтветить (в вашем админ-боте, см. .env ADMIN_BOT_USERNAME):\n"
            f"/reply_ticket {tid} ваш текст"
        )
    await notify_admins(
        message.bot,
        settings.admin_ids,
        (
            f"Новый тикет #{tid}\n"
            f"От: {buyer} (user_id {message.from_user.id})\n\n"
            f"{body[:3400]}"
            f"{admin_hint}"
        ),
        admin_notify_bot=admin_notify_bot,
    )
