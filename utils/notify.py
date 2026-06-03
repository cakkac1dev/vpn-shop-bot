from aiogram import Bot
from aiogram.types import User


def buyer_label(user: User) -> str:
    if user.username:
        return f"@{user.username}"
    return f"id {user.id}"


async def notify_admins(
    shop_bot: Bot,
    admin_ids: frozenset[int],
    text: str,
    *,
    admin_notify_bot: Bot | None = None,
) -> None:
    """Сообщения админам: из admin_notify_bot, если задан (тот же токен, что у админ-бота)."""
    delivery = admin_notify_bot or shop_bot
    for aid in admin_ids:
        try:
            await delivery.send_message(aid, text)
        except Exception:
            continue
