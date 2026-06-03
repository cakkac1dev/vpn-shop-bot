"""Выдача VLESS-ссылок из пула в зависимости от устройства.

Один пул серверов (загруженные vless-ссылки). Формат выдачи зависит от устройства:
- 📱 Телефон → base64-подписка (список ссылок закодирован в base64)
- 💻 ПК      → сами vless:// ссылки построчно (raw)
"""
from __future__ import annotations

from database import Database
from utils.vless_tools import build_subscription


async def resolve_access_for_device(
    db: Database, user_id: int, plan_code: str, order_id: int, device: str,
) -> str | None:
    """Вернуть доступ под устройство. None — если пул серверов пуст."""
    rows = await db.list_server_links(active_only=True)
    if not rows:
        return None
    links = [str(r["vless_link"]) for r in rows]

    if device == "pc":
        # ПК — сами ссылки построчно
        return "\n".join(links)
    # Телефон — base64-подписка
    return build_subscription(links)
