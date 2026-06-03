"""Все обработчики админ-бота: статистика, заявки, рассылка, промокоды, тикеты, блокировки."""

from __future__ import annotations

import asyncio
import html
import logging
from datetime import datetime, timedelta, timezone

import aiosqlite

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from config import PLANS, Settings
from database import Database, PLAN_MONTHS
from utils.branding import access_delivered_message_html
from .keyboards import (
    admin_kb,
    admin_main_reply_kb,
    admin_order_kb,
    admin_plan_prices_pick_kb,
    admin_root_inline_kb,
    broadcast_audience_kb,
    broadcast_confirm_kb,
    dm_confirm_kb,
    dm_user_pick_kb,
    pending_orders_kb,
    servers_manage_kb,
    stock_manage_kb,
    stock_plan_pick_kb,
)
from .states import (
    AdminIssueStates,
    AdminPlanPriceStates,
    BroadcastStates,
    DirectMessageStates,
    SearchStates,
    ServerPoolStates,
    StockUploadStates,
)

router = Router(name="admin_panel")

SUB_PROMO_HELP_HTML = (
    "<b>Промокоды</b>\n"
    "<code>/del_promo КОД</code> — удалить промокод (у пользователей снимется ожидание этого кода).\n\n"
    "<b>Подписка</b>\n"
    "<code>/sub_clear USER</code> — обнулить подписку (удалить запись). "
    "USER: <b>user_id</b> (любые цифры) или <b>@username</b> (только если пользователь уже писал боту).\n"
    "<code>/sub_grant USER ТАРИФ</code> — выдать или продлить: к дате окончания "
    "(или от «сейчас», если подписки не было) добавляется срок как при оплате "
    "<code>1m</code>, <code>3m</code> или <code>12m</code>. "
    "По числовому <code>user_id</code> профиль в базе создаётся автоматически, даже если пользователь ещё не нажимал /start.\n\n"
    "<b>Примеры</b>\n"
    "<code>/sub_clear 123456789</code>\n"
    "<code>/sub_clear @nickname</code>\n"
    "<code>/sub_grant 123456789 3m</code>"
)


def _fmt_order(order: aiosqlite.Row) -> str:
    pm = order["payment_method"] if "payment_method" in order.keys() else "manual"
    pr = order["promo_code"] if "promo_code" in order.keys() and order["promo_code"] else "—"
    return (
        f"Заявка #{order['id']}\n"
        f"user_id: {order['user_id']}\n"
        f"Статус: {order['status']}\n"
        f"Тариф: {order['plan_code']}, сумма: {order['price_rub']} ₽\n"
        f"Оплата: {pm}, промо: {pr}\n"
        f"Создана: {order['created_at']}\n"
        f"Оплачена: {order['paid_at'] or '—'}"
    )


async def _fmt_user_card(db: Database, ur: aiosqlite.Row) -> str:
    uid = int(ur["user_id"])
    sub = await db.get_subscription(uid)
    lines = [
        f"Пользователь {uid}",
        f"@{ur['username']}" if ur["username"] else "username: —",
        f"Имя: {ur['first_name'] or '—'}",
        f"Блок: {'да' if ur['is_blocked'] else 'нет'}",
        f"Регистрация: {ur['created_at']}",
    ]
    if sub:
        lines.append(f"Подписка до: {sub['expires_at']} ({sub['plan_code']})")
    else:
        lines.append("Подписка: нет")
    return "\n".join(lines)


async def _format_plan_prices_block(db: Database, settings: Settings) -> str:
    lines = ["Текущие цены (₽ / Stars):"]
    for code, meta in PLANS.items():
        pr = await db.get_plan_price_rub(code)
        st = await db.get_plan_stars(code)
        lines.append(f"• {meta['title']} ({code}): {pr} ₽ / {st}⭐")
    lines.append("")
    h = int(settings.manual_order_timeout_hours)
    if h > 0:
        lines.append(
            f"Таймаут неоплаченных заявок (ручной перевод): {h} ч. "
            "(переменная MANUAL_ORDER_TIMEOUT_HOURS в .env; 0 — выключено)."
        )
    else:
        lines.append("Авто-отмена ручных заявок выключена (MANUAL_ORDER_TIMEOUT_HOURS=0).")
    lines.append("\nВыберите тариф для изменения цены.")
    return "\n".join(lines)


async def _admin_search(db: Database, raw: str) -> str:
    q = raw.strip()
    if not q:
        return "Пустой запрос."
    if q.startswith("#"):
        tail = q[1:].strip()
        if tail.isdigit():
            order = await db.get_order(int(tail))
            if order:
                return _fmt_order(order)
            return "Заявка не найдена."
        return "После # укажите номер заявки (только цифры)."
    if q.isdigit():
        n = int(q)
        order = await db.get_order(n)
        if order:
            return _fmt_order(order)
        ur = await db.get_user_row(n)
        if ur:
            return await _fmt_user_card(db, ur)
        return "Нет ни заявки, ни пользователя с таким id."
    rows = await db.search_users_by_username(q, 12)
    if not rows:
        return "По username никого не нашёл."
    lines = [f"По «{q}» найдено:"]
    for r in rows:
        un = f"@{r['username']}" if r["username"] else "—"
        blk = " 🚫" if r["is_blocked"] else ""
        lines.append(f"{r['user_id']} {un} {r['first_name'] or ''}{blk}")
    return "\n".join(lines)


async def _audit(db: Database, admin_id: int | None, action: str, detail: str = "") -> None:
    if admin_id is None:
        return
    await db.admin_log(admin_id, action, detail[:800])


def is_admin(user_id: int | None, settings: Settings) -> bool:
    return user_id is not None and user_id in settings.admin_ids


def _send_bot(shop_bot: Bot | None, event: Message | CallbackQuery) -> Bot:
    return shop_bot if shop_bot is not None else event.bot


async def _safe_edit_text(
    message: Message,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
    parse_mode: str | None = None,
) -> None:
    try:
        await message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
    except TelegramBadRequest as exc:
        if "message is not modified" not in (exc.message or "").lower():
            raise


@router.message(CommandStart())
async def admin_start(message: Message, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await message.answer("Этот бот только для администраторов сервиса.")
        return
    await message.answer(
        "Панель управления VPN-магазином.\n\n"
        "Ключи, ответы по тикетам и рассылка уходят клиентам с бота магазина — "
        "в этом же .env должен быть BOT_TOKEN (даже если магазин запущен отдельно).\n\n"
        "Снизу кнопки и второе сообщение — инлайн-меню.",
        reply_markup=admin_main_reply_kb(),
    )
    await message.answer("Быстрые действия:", reply_markup=admin_root_inline_kb())


@router.message(F.text == "Помощь")
async def admin_help(message: Message, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        return
    await message.answer(
        "Команды:\n"
        "• /block USER_ID — блокировка\n"
        "• /unblock USER_ID — снять блок\n"
        "• /add_promo КОД % max_исп [дней] [доп_руб] — % считают скидку в ₽ сами; рубли опциональны.\n"
        "• /reply_ticket ID текст — ответ клиенту (через бота магазина)\n"
        "• /close_ticket ID — закрыть тикет\n\n"
        "Подписки и промо: кнопка ниже или «Подписки и промо» внизу.\n"
        "<code>/del_promo КОД</code>, <code>/sub_clear USER</code>, <code>/sub_grant USER 1m|3m|12m</code>.\n\n"
        "Цены тарифов (₽ и Stars) — кнопка «Цены тарифов» или инлайн-меню.\n"
        "Поиск: user_id, #номер_заявки или часть username.\n"
        "Журнал — последние действия админов.",
        parse_mode="HTML",
        reply_markup=admin_root_inline_kb(),
    )


@router.message(F.text == "Статистика")
async def txt_stats(message: Message, db: Database, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        return
    users = await db.user_count()
    stats = await db.order_stats()
    lines = [f"Пользователей: {users}", "Заказы по статусам:"]
    for k, v in sorted(stats.items()):
        lines.append(f"  {k}: {v}")
    await message.answer("\n".join(lines), reply_markup=admin_root_inline_kb())


@router.message(F.text == "Заявки на оплату")
async def txt_pending(message: Message, db: Database, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        return
    rows = await db.list_pending_orders(15)
    if not rows:
        await message.answer("Нет заявок в ожидании.", reply_markup=admin_root_inline_kb())
        return
    parts = ["Ожидают оплаты. Выберите заявку:\n"]
    for r in rows:
        parts.append(f"#{r['id']} — user {r['user_id']} — {r['plan_code']} — {r['price_rub']} ₽")
    await message.answer("\n".join(parts), reply_markup=pending_orders_kb(rows))


@router.message(F.text == "Пользователи")
async def txt_users(message: Message, db: Database, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        return
    rows = await db.list_users(20, 0)
    lines = ["Последние пользователи:\n"]
    for r in rows:
        block = " (заблокирован)" if r["is_blocked"] else ""
        un = f"@{r['username']}" if r["username"] else "—"
        lines.append(f"{r['user_id']} {un} {r['first_name'] or ''}{block}")
    await message.answer("\n".join(lines)[:4000], reply_markup=admin_root_inline_kb())


@router.message(F.text == "Рассылка")
async def txt_broadcast(message: Message, state: FSMContext, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        return
    await state.clear()
    await message.answer("Выберите аудиторию:", reply_markup=broadcast_audience_kb())


@router.message(F.text == "Промокоды")
async def txt_promos(message: Message, db: Database, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        return
    rows = await db.list_promos(40)
    if not rows:
        text = (
            "Промокодов нет.\nСоздать: /add_promo КОД % max_исп — скидка в ₽ от цены считается из %.\n\n"
            "Удалить: <code>/del_promo КОД</code>"
        )
    else:
        lines = ["Промокоды:"]
        for r in rows:
            exp = r["expires_at"] or "—"
            c = html.escape(str(r["code"]))
            lines.append(
                f"{c}: {int(r['discount_percent'])}% + {int(r['discount_rub'])}₽ | "
                f"{int(r['used_count'])}/{int(r['max_uses'])} | до {exp}"
            )
        text = "\n".join(lines)[:3800] + "\n\nУдалить: <code>/del_promo КОД</code>"
    await message.answer(text, parse_mode="HTML", reply_markup=admin_root_inline_kb())


@router.message(F.text == "Цены тарифов")
async def txt_plan_prices(message: Message, db: Database, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        return
    body = await _format_plan_prices_block(db, settings)
    await message.answer(body, reply_markup=admin_plan_prices_pick_kb())


@router.message(F.text == "Поиск")
@router.callback_query(F.data == "adm:search")
async def search_entry(event: Message | CallbackQuery, state: FSMContext, settings: Settings) -> None:
    uid = event.from_user.id if event.from_user else None
    if not is_admin(uid, settings):
        if isinstance(event, CallbackQuery):
            await event.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(SearchStates.waiting_query)
    hint = (
        "Введите запрос одним сообщением:\n"
        "• число — заявка с таким id или пользователь;\n"
        "• #42 — заявка №42;\n"
        "• часть ника — поиск по username."
    )
    if isinstance(event, CallbackQuery):
        if event.message:
            await event.message.answer(hint)
        await event.answer()
    else:
        await event.answer(hint)


@router.message(SearchStates.waiting_query, F.text)
async def search_run(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await state.clear()
        return
    q = (message.text or "").strip()
    await state.clear()
    result = await _admin_search(db, q)
    await message.answer(result, reply_markup=admin_root_inline_kb())


@router.message(F.text == "Журнал")
@router.callback_query(F.data == "adm:logs")
async def admin_logs(event: Message | CallbackQuery, db: Database, settings: Settings) -> None:
    uid = event.from_user.id if event.from_user else None
    if not is_admin(uid, settings):
        if isinstance(event, CallbackQuery):
            await event.answer("Нет доступа", show_alert=True)
        return
    rows = await db.list_admin_logs(22)
    if not rows:
        text = "Журнал пуст."
    else:
        lines = ["Последние действия:"]
        for r in rows:
            lines.append(f"{r['created_at'][:16]} | {r['action']} | {r['detail'] or '—'}")
        text = "\n".join(lines)[:4000]
    if isinstance(event, CallbackQuery):
        if event.message:
            await _safe_edit_text(event.message, text, reply_markup=admin_kb())
        await event.answer()
    else:
        await event.answer(text, reply_markup=admin_root_inline_kb())


@router.message(Command("block"))
async def cmd_block(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await message.answer("Недостаточно прав.")
        return
    arg = (command.args or "").strip()
    if not arg.isdigit():
        await message.answer("Использование: /block USER_ID")
        return
    uid = int(arg)
    if uid in settings.admin_ids:
        await message.answer("Нельзя заблокировать администратора.")
        return
    await db.set_blocked(uid, True)
    await _audit(db, message.from_user.id if message.from_user else None, "block", str(uid))
    await message.answer(f"Пользователь {uid} заблокирован.")


@router.message(Command("unblock"))
async def cmd_unblock(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await message.answer("Недостаточно прав.")
        return
    arg = (command.args or "").strip()
    if not arg.isdigit():
        await message.answer("Использование: /unblock USER_ID")
        return
    uid = int(arg)
    await db.set_blocked(uid, False)
    await _audit(db, message.from_user.id if message.from_user else None, "unblock", str(uid))
    await message.answer(f"Пользователь {uid} разблокирован.")


@router.message(Command("add_promo"))
async def cmd_add_promo(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await message.answer("Недостаточно прав.")
        return
    raw = (command.args or "").strip().split()
    if len(raw) < 3:
        await message.answer(
            "Формат: /add_promo КОД процент max_исп [дней_действия] [доп_скидка_руб]\n\n"
            "• Скидка в ₽ от цены считается <b>автоматически</b> из процента — указывать рубли не обязательно.\n"
            "• Только процент: <code>/add_promo WELCOME 10 500</code> — 10% скидки, до 500 использований.\n"
            "• Срок жизни промо (опционально): <code>/add_promo WELCOME 10 500 30</code> — плюс 30 дней.\n"
            "• Доп. скидка в ₽ к сумме после процента (редко): "
            "<code>/add_promo WELCOME 10 500 30 50</code> — ещё −50 ₽.",
            parse_mode="HTML",
        )
        return
    code = raw[0]
    try:
        pct = int(raw[1])
        maxu = int(raw[2])
    except ValueError:
        await message.answer("Процент и max_использований — числа.")
        return
    days: int | None = None
    rub_off = 0
    if len(raw) >= 4:
        try:
            days = int(raw[3])
        except ValueError:
            await message.answer("Дни — число.")
            return
    if len(raw) >= 5:
        try:
            rub_off = int(raw[4])
        except ValueError:
            await message.answer("Скидка ₽ — число.")
            return
    expires_at = None
    if days is not None and days > 0:
        exp = datetime.now(timezone.utc) + timedelta(days=days)
        expires_at = exp.isoformat()
    await db.add_promo(code, pct, rub_off, maxu, expires_at)
    await _audit(db, message.from_user.id if message.from_user else None, "add_promo", code)
    lines = [
        f"Промокод <b>{code}</b> сохранён.",
        f"Процент: <b>{pct}%</b> (скидка в ₽ от цены тарифа считается при оплате автоматически).",
        f"Макс. использований: {maxu}.",
    ]
    if expires_at:
        lines.append(f"Действует до: {expires_at[:10]}")
    if rub_off > 0:
        lines.append(f"Дополнительно к цене после процента: <b>−{rub_off} ₽</b>.")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("reply_ticket"))
async def cmd_reply_ticket(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
    shop_bot: Bot | None,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await message.answer("Недостаточно прав.")
        return
    args = (command.args or "").strip()
    parts = args.split(maxsplit=1)
    if len(parts) < 2 or not parts[0].isdigit():
        await message.answer("Формат: /reply_ticket ID ваш ответ")
        return
    tid = int(parts[0])
    reply_text = parts[1].strip()
    ticket = await db.get_ticket(tid)
    if not ticket or str(ticket["status"]) != "open":
        await message.answer("Тикет не найден или закрыт.")
        return
    uid = int(ticket["user_id"])
    bot = _send_bot(shop_bot, message)
    try:
        await bot.send_message(uid, f"Ответ по вашему обращению в поддержку:\n\n{reply_text}")
    except Exception:
        await message.answer("Не удалось доставить сообщение пользователю (проверьте BOT_TOKEN у админ-процесса).")
    else:
        await _audit(
            db,
            message.from_user.id if message.from_user else None,
            "reply_ticket",
            f"#{tid} -> {uid}",
        )
        await message.answer("Ответ отправлен с бота магазина.")


@router.message(Command("close_ticket"))
async def cmd_close_ticket(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await message.answer("Недостаточно прав.")
        return
    arg = (command.args or "").strip()
    if not arg.isdigit():
        await message.answer("Формат: /close_ticket ID")
        return
    tid = int(arg)
    ok = await db.close_ticket(tid)
    if ok:
        await _audit(db, message.from_user.id if message.from_user else None, "close_ticket", str(tid))
    await message.answer("Тикет закрыт." if ok else "Тикет не найден или уже закрыт.")


@router.message(F.text == "Подписки и промо")
async def txt_sub_promo_help(message: Message, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        return
    await message.answer(
        SUB_PROMO_HELP_HTML,
        parse_mode="HTML",
        reply_markup=admin_root_inline_kb(),
    )


@router.callback_query(F.data == "adm:subhelp")
async def adm_subhelp(cq: CallbackQuery, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    if cq.message:
        await _safe_edit_text(
            cq.message,SUB_PROMO_HELP_HTML, parse_mode="HTML", reply_markup=admin_kb())
    await cq.answer()


@router.message(Command("del_promo"))
async def cmd_del_promo(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await message.answer("Недостаточно прав.")
        return
    code = (command.args or "").strip()
    if not code:
        await message.answer("Формат: <code>/del_promo КОД</code>", parse_mode="HTML")
        return
    ok = await db.delete_promo(code)
    if ok:
        await _audit(db, message.from_user.id if message.from_user else None, "del_promo", code)
        await message.answer(f"Промокод <code>{html.escape(code)}</code> удалён.", parse_mode="HTML")
    else:
        await message.answer("Такого промокода в базе нет.")


@router.message(Command("sub_clear"))
async def cmd_sub_clear(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await message.answer("Недостаточно прав.")
        return
    arg = (command.args or "").strip()
    if not arg:
        await message.answer(
            "Формат: <code>/sub_clear USER</code>\n"
            "USER — user_id или @username (для @username пользователь должен быть в базе после /start).",
            parse_mode="HTML",
        )
        return
    if arg.isdigit():
        uid = int(arg)
    else:
        uid, err = await db.resolve_target_user_id(arg)
        if err:
            await message.answer(err)
            return
    ok = await db.admin_clear_subscription(uid)
    await _audit(db, message.from_user.id if message.from_user else None, "sub_clear", str(uid))
    if ok:
        await message.answer(f"Подписка пользователя <code>{uid}</code> сброшена.", parse_mode="HTML")
    else:
        await message.answer(f"У пользователя <code>{uid}</code> не было записи подписки.", parse_mode="HTML")


@router.message(Command("sub_grant"))
async def cmd_sub_grant(
    message: Message,
    command: CommandObject,
    db: Database,
    settings: Settings,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await message.answer("Недостаточно прав.")
        return
    parts = (command.args or "").strip().split()
    if len(parts) != 2:
        await message.answer(
            "Формат: <code>/sub_grant USER ТАРИФ</code>\n"
            "USER — user_id или @username.\n"
            "ТАРИФ: <code>1m</code>, <code>3m</code> или <code>12m</code> — срок добавится к дате окончания "
            "(или от текущего момента, если подписки не было).",
            parse_mode="HTML",
        )
        return
    user_raw, plan_code = parts[0], parts[1].strip().lower()
    if plan_code not in PLANS:
        await message.answer("Тариф должен быть: <code>1m</code>, <code>3m</code> или <code>12m</code>.", parse_mode="HTML")
        return
    if user_raw.isdigit():
        uid = int(user_raw)
    else:
        uid, err = await db.resolve_target_user_id(user_raw)
        if err:
            await message.answer(err)
            return
    await db.admin_stack_subscription_plan(uid, plan_code)
    sub = await db.get_subscription(uid)
    await _audit(
        db,
        message.from_user.id if message.from_user else None,
        "sub_grant",
        f"{uid} {plan_code}",
    )
    if sub:
        exp = html.escape(str(sub["expires_at"]))
        pc = html.escape(str(sub["plan_code"]))
        await message.answer(
            f"Готово. user_id <code>{uid}</code>.\n"
            f"Подписка до: <b>{exp}</b> (тариф в базе: <code>{pc}</code>).",
            parse_mode="HTML",
        )
    else:
        await message.answer("Запись не создана — сообщите разработчику.")


@router.callback_query(F.data == "adm:stats")
async def adm_stats(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    users = await db.user_count()
    stats = await db.order_stats()
    lines = [f"Пользователей: {users}", "Заказы по статусам:"]
    for k, v in sorted(stats.items()):
        lines.append(f"  {k}: {v}")
    if cq.message:
        await _safe_edit_text(
            cq.message,"\n".join(lines), reply_markup=admin_kb())
    await cq.answer()


@router.callback_query(F.data == "adm:pending")
async def adm_pending(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    rows = await db.list_pending_orders(15)
    if not rows:
        if cq.message:
            await _safe_edit_text(
            cq.message,"Нет заявок в ожидании.", reply_markup=admin_kb())
        await cq.answer()
        return
    parts = ["Ожидают оплаты. Выберите заявку:\n"]
    for r in rows:
        parts.append(f"#{r['id']} — user {r['user_id']} — {r['plan_code']} — {r['price_rub']} ₽")
    if cq.message:
        await _safe_edit_text(
            cq.message,"\n".join(parts), reply_markup=pending_orders_kb(rows))
    await cq.answer()


@router.callback_query(F.data.startswith("adm_open:"))
async def adm_open_order(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = int(cq.data.split(":", 1)[1])
    order = await db.get_order(oid)
    if not order or str(order["status"]) != "pending":
        await cq.answer("Заявка не в ожидании", show_alert=True)
        return
    plan_code = str(order["plan_code"])
    device = await db.get_pending_device(int(order["user_id"]))
    srv_cnt = await db.server_pool_count()
    auto_available = srv_cnt > 0
    if device == "pc":
        src = f"💻 ПК → vless-ссылки ({srv_cnt} серв.)"
    else:
        src = f"📱 Телефон → base64-подписка ({srv_cnt} серв.)"
    text = (
        f"Заявка #{oid}\n"
        f"user_id: {order['user_id']}\n"
        f"Тариф: {plan_code}\n"
        f"Сумма: {order['price_rub']} ₽\n"
        f"Создана: {order['created_at']}\n"
        f"Устройство: {src}"
    )
    if cq.message:
        await _safe_edit_text(
            cq.message,
            text,
            reply_markup=admin_order_kb(oid, int(order["user_id"]), 1 if auto_available else 0),
        )
    await cq.answer()


@router.callback_query(F.data.startswith("adm_copyuid:"))
async def adm_copy_uid(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = int(cq.data.split(":", 1)[1])
    order = await db.get_order(oid)
    if not order:
        await cq.answer("Заявка не найдена", show_alert=True)
        return
    uid = int(order["user_id"])
    if cq.message:
        await cq.message.answer(f"user_id для копирования:\n`{uid}`", parse_mode="Markdown")
    await cq.answer("Смотри сообщение выше")


@router.callback_query(F.data == "adm:back")
async def adm_back(cq: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    st = await state.get_state()
    if st and (
        str(st).startswith("AdminIssueStates") or str(st).startswith("BroadcastStates")
    ):
        pass
    else:
        await state.clear()
    if cq.message:
        await _safe_edit_text(
            cq.message,"Меню:", reply_markup=admin_kb())
    await cq.answer()


@router.callback_query(F.data == "adm:promos")
async def adm_promos(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    rows = await db.list_promos(40)
    if not rows:
        text = (
            "Промокодов пока нет.\n/add_promo КОД % max_исп — рубли от цены считает бот.\n\n"
            "Удалить: <code>/del_promo КОД</code>"
        )
    else:
        lines = ["Промокоды:"]
        for r in rows:
            exp = r["expires_at"] or "—"
            c = html.escape(str(r["code"]))
            lines.append(
                f"{c}: {int(r['discount_percent'])}% + {int(r['discount_rub'])}₽ | "
                f"{int(r['used_count'])}/{int(r['max_uses'])} | exp {exp}"
            )
        text = "\n".join(lines)[:3800] + "\n\nУдалить: <code>/del_promo КОД</code>"
    if cq.message:
        await _safe_edit_text(
            cq.message,text, parse_mode="HTML", reply_markup=admin_kb())
    await cq.answer()


@router.callback_query(F.data == "adm:users")
async def adm_users(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    rows = await db.list_users(20, 0)
    lines = ["Последние пользователи:\n"]
    for r in rows:
        block = " (заблокирован)" if r["is_blocked"] else ""
        un = f"@{r['username']}" if r["username"] else "—"
        lines.append(f"{r['user_id']} {un} {r['first_name'] or ''}{block}")
    if cq.message:
        await _safe_edit_text(
            cq.message,"\n".join(lines)[:4000], reply_markup=admin_kb())
    await cq.answer()


@router.callback_query(F.data.startswith("adm_cancel:"))
async def adm_cancel_order(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = int(cq.data.split(":", 1)[1])
    ok = await db.cancel_order(oid)
    if ok:
        await _audit(db, cq.from_user.id if cq.from_user else None, "cancel_order", str(oid))
    if cq.message:
        await _safe_edit_text(
            cq.message,
            ("Заявка отменена." if ok else "Не удалось отменить."),
            reply_markup=admin_kb(),
        )
    await cq.answer()


@router.callback_query(F.data.startswith("adm_pay:"))
async def adm_pay_start(cq: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = int(cq.data.split(":", 1)[1])
    await state.set_state(AdminIssueStates.waiting_payload)
    await state.update_data(order_id=oid)
    if cq.message:
        await cq.message.answer(
            f"Заявка #{oid}: пришлите одним сообщением данные для пользователя "
            "(ссылка подписки, ключ, инструкция)."
        )
    await cq.answer()


@router.message(AdminIssueStates.waiting_payload, F.text | F.caption)
async def adm_pay_finish(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
    shop_bot: Bot | None,
) -> None:
    data = await state.get_data()
    oid = int(data.get("order_id", 0))
    if not oid:
        await state.clear()
        await message.answer("Сессия сброшена. Откройте заявку снова.")
        return
    order = await db.get_order(oid)
    if not order or str(order["status"]) != "pending":
        await state.clear()
        await message.answer("Заявка не в статусе ожидания.")
        return
    plan_code = str(order["plan_code"])
    months = PLAN_MONTHS.get(plan_code, 1)
    payload = (message.text or message.caption or "").strip()
    if not payload:
        await message.answer("Пришлите текст или подпись к файлу с данными доступа.")
        return
    updated = await db.mark_order_paid(
        oid,
        payload,
        months,
        referral_bonus_days=settings.referral_bonus_days,
    )
    await state.clear()
    if not updated:
        await message.answer("Не удалось подтвердить заявку.")
        return
    await _audit(
        db,
        message.from_user.id if message.from_user else None,
        "confirm_order",
        f"#{oid}",
    )
    user_id = int(order["user_id"])
    sub = await db.get_subscription(user_id)
    plan_title = PLANS.get(plan_code, {}).get("title", plan_code)
    if sub:
        try:
            exp = datetime.fromisoformat(str(sub["expires_at"])).strftime("%d.%m.%Y %H:%M UTC")
        except ValueError:
            exp = str(sub["expires_at"])
    else:
        exp = "—"
    text = access_delivered_message_html(plan_title, exp, payload)
    bot = _send_bot(shop_bot, message)
    try:
        await bot.send_message(user_id, text, parse_mode="HTML")
    except Exception:
        await message.answer(
            f"Заявка #{oid} закрыта, но не удалось написать пользователю {user_id}. "
            "Проверьте, что в том же .env указан BOT_TOKEN магазина (админ-процесс шлёт от имени магазина)."
        )
    else:
        await message.answer(f"Заявка #{oid} закрыта, пользователь получил сообщение от бота магазина.")


@router.callback_query(F.data == "adm:prices")
async def adm_plan_prices_menu(
    cq: CallbackQuery,
    db: Database,
    settings: Settings,
    state: FSMContext,
) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    await state.clear()
    text = await _format_plan_prices_block(db, settings)
    if cq.message:
        await _safe_edit_text(
            cq.message,text[:4000], reply_markup=admin_plan_prices_pick_kb())
    await cq.answer()


@router.callback_query(F.data.startswith("adm_pricepick:"))
async def adm_plan_price_pick(
    cq: CallbackQuery,
    db: Database,
    settings: Settings,
    state: FSMContext,
) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    code = cq.data.split(":", 1)[1]
    if code not in PLANS:
        await cq.answer("Нет такого тарифа", show_alert=True)
        return
    await state.set_state(AdminPlanPriceStates.waiting_price_line)
    await state.update_data(price_plan_code=code)
    meta = PLANS[code]
    pr = await db.get_plan_price_rub(code)
    st = await db.get_plan_stars(code)
    prompt = (
        f"Тариф: {meta['title']} ({code})\n"
        f"Сейчас: {pr} ₽, {st}⭐\n\n"
        "Отправьте два целых числа через пробел: рубли stars\n"
        "Пример: 199 150\n"
        "Минимум: 1 ₽ и 1⭐. Отмена — сообщение «отмена»."
    )
    if cq.message:
        await cq.message.answer(prompt)
    await cq.answer()


@router.message(StateFilter(AdminPlanPriceStates.waiting_price_line), F.text)
async def adm_plan_price_apply(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await state.clear()
        return
    raw = (message.text or "").strip()
    if raw.lower() in ("отмена", "cancel"):
        await state.clear()
        await message.answer("Ок.", reply_markup=admin_root_inline_kb())
        return
    if raw.startswith("/"):
        await state.clear()
        await message.answer(
            "Ввод цен прерван. Отправьте команду ещё раз или откройте «Цены тарифов».",
            reply_markup=admin_root_inline_kb(),
        )
        return
    parts = raw.split()
    if len(parts) != 2:
        await message.answer("Нужно ровно два числа через пробел: рубли stars")
        return
    try:
        pr = int(parts[0])
        st = int(parts[1])
    except ValueError:
        await message.answer("Только целые числа.")
        return
    if pr < 1 or st < 1:
        await message.answer("Минимум 1 ₽ и 1⭐.")
        return
    data = await state.get_data()
    code = str(data.get("price_plan_code") or "")
    await state.clear()
    if code not in PLANS:
        await message.answer("Сессия устарела. Откройте меню цен снова.")
        return
    await db.set_plan_price_stars(code, pr, st)
    await _audit(
        db,
        message.from_user.id if message.from_user else None,
        "plan_prices",
        f"{code} -> {pr}₽ {st}⭐",
    )
    await message.answer(
        f"Сохранено: {PLANS[code]['title']} — {pr} ₽ / {st}⭐",
        reply_markup=admin_root_inline_kb(),
    )


@router.callback_query(F.data.startswith("adm_autodeliver:"))
async def adm_autodeliver(
    cq: CallbackQuery,
    db: Database,
    settings: Settings,
    shop_bot: Bot | None,
) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    oid = int(cq.data.split(":", 1)[1])
    order = await db.get_order(oid)
    if not order or str(order["status"]) != "pending":
        await cq.answer("Заявка не в ожидании", show_alert=True)
        return
    plan_code = str(order["plan_code"])
    months = PLAN_MONTHS.get(plan_code, 1)
    user_id0 = int(order["user_id"])

    from utils.subscription import resolve_access_for_device
    device = await db.get_pending_device(user_id0)
    item = await resolve_access_for_device(db, user_id0, plan_code, oid, device)
    if not item:
        await cq.answer("Пул серверов VLESS пуст. Загрузите серверы или выдайте вручную.", show_alert=True)
        return

    updated = await db.mark_order_paid(
        oid, item, months,
        referral_bonus_days=settings.referral_bonus_days,
    )
    if not updated:
        await cq.answer("Не удалось подтвердить заявку.", show_alert=True)
        return

    await _audit(
        db,
        cq.from_user.id if cq.from_user else None,
        "autodeliver",
        f"#{oid} plan={plan_code}",
    )
    user_id = int(order["user_id"])
    sub = await db.get_subscription(user_id)
    plan_title = PLANS.get(plan_code, {}).get("title", plan_code)
    exp = "—"
    if sub:
        try:
            exp = datetime.fromisoformat(str(sub["expires_at"])).strftime("%d.%m.%Y %H:%M UTC")
        except ValueError:
            exp = str(sub["expires_at"])

    from utils.i18n import t as _t
    user_lang = await db.get_user_language(user_id)
    text = _t("access_delivered", user_lang, title=plan_title, expires=exp, key=item)
    if device == "pc":
        text += _t("pc_hint", user_lang)
    bot = _send_bot(shop_bot, cq)
    try:
        await bot.send_message(user_id, text, parse_mode="HTML")
    except Exception:
        if cq.message:
            await cq.message.answer(
                f"Заявка #{oid} закрыта (автовыдача), но не удалось написать пользователю {user_id}."
            )
    else:
        if cq.message:
            await cq.message.answer(f"✅ Заявка #{oid} закрыта. Подписка выдана автоматически.")
    await cq.answer()


# ── Склад товаров ──────────────────────────────────────────────────────────

@router.message(F.text == "📦 Склад товаров")
@router.callback_query(F.data == "adm:stock")
async def stock_overview(event: Message | CallbackQuery, db: Database, settings: Settings) -> None:
    uid = event.from_user.id if event.from_user else None
    if not is_admin(uid, settings):
        if isinstance(event, CallbackQuery):
            await event.answer("Нет доступа", show_alert=True)
        return
    counts = await db.stock_counts_by_device()
    lines = ["📦 <b>Склад товаров</b>\n", "💻 ПК / 📱 Телефон — раздельные склады.\n"]
    total = 0
    for code, meta in PLANS.items():
        pc = counts.get((code, "pc"), 0)
        mob = counts.get((code, "mobile"), 0)
        total += pc + mob
        lines.append(f"• {meta['title']}: 💻 <b>{pc}</b> / 📱 <b>{mob}</b>")
    lines.append(f"\nИтого: <b>{total} шт.</b>")
    lines.append("\nВыберите тариф и устройство:")
    text = "\n".join(lines)
    kb = stock_plan_pick_kb(counts)
    if isinstance(event, CallbackQuery):
        if event.message:
            try:
                await event.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
            except Exception:
                await event.message.answer(text, parse_mode="HTML", reply_markup=kb)
        await event.answer()
    else:
        await event.answer(text, parse_mode="HTML", reply_markup=kb)


def _parse_stock_cb(data: str) -> tuple[str, str]:
    """stock_upload:1m:pc → ('1m','pc'). Старый формат stock_upload:1m → ('1m','mobile')."""
    parts = data.split(":")
    plan = parts[1] if len(parts) > 1 else ""
    device = parts[2] if len(parts) > 2 and parts[2] in ("pc", "mobile") else "mobile"
    return plan, device


@router.callback_query(F.data.startswith("stock_upload:"))
async def stock_upload_start(cq: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    plan_code, device = _parse_stock_cb(cq.data)
    if plan_code not in PLANS:
        await cq.answer("Неизвестный тариф", show_alert=True)
        return
    dev_label = "💻 ПК" if device == "pc" else "📱 Телефон"
    cnt = await db.stock_count(plan_code, device)
    preview = await db.list_stock_preview(plan_code, device, 3)
    meta = PLANS[plan_code]
    await state.set_state(StockUploadStates.waiting_items)
    await state.update_data(stock_plan_code=plan_code, stock_device=device)
    hint = (
        f"📦 <b>Загрузка: {meta['title']} ({plan_code}) — {dev_label}</b>\n\n"
        f"Сейчас на складе: <b>{cnt} шт.</b>\n"
    )
    if preview:
        esc_prev = "\n".join(html.escape(x) for x in preview)
        hint += f"Первые товары:\n<blockquote>{esc_prev}</blockquote>\n\n"
    hint += (
        "Отправьте товары <b>одним сообщением</b> — каждый с новой строки.\n"
        "<i>Отмена — напишите «отмена».</i>"
    )
    if cq.message:
        await cq.message.answer(hint, parse_mode="HTML")
    await cq.answer()


@router.message(StockUploadStates.waiting_items, F.text)
async def stock_upload_finish(
    message: Message,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await state.clear()
        return
    raw = (message.text or "").strip()
    if raw.lower() in ("отмена", "cancel"):
        await state.clear()
        await message.answer("Загрузка отменена.", reply_markup=admin_root_inline_kb())
        return
    data = await state.get_data()
    plan_code = str(data.get("stock_plan_code") or "")
    device = str(data.get("stock_device") or "mobile")
    await state.clear()
    if plan_code not in PLANS:
        await message.answer("Сессия устарела.")
        return
    items = [line for line in raw.splitlines() if line.strip()]
    if not items:
        await message.answer("Нет товаров для добавления.")
        return
    added = await db.add_stock_items(plan_code, items, device)
    total = await db.stock_count(plan_code, device)
    dev_label = "ПК" if device == "pc" else "Телефон"
    await _audit(
        db,
        message.from_user.id if message.from_user else None,
        "stock_add",
        f"{plan_code}/{device} +{added}",
    )
    await message.answer(
        f"✅ Добавлено <b>{added} шт.</b> в склад <code>{plan_code}/{dev_label}</code>.\n"
        f"Всего: <b>{total} шт.</b>",
        parse_mode="HTML",
        reply_markup=admin_root_inline_kb(),
    )


@router.callback_query(F.data.startswith("stock_clear:"))
async def stock_clear(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    plan_code, device = _parse_stock_cb(cq.data)
    if plan_code not in PLANS:
        await cq.answer("Неизвестный тариф", show_alert=True)
        return
    deleted = await db.clear_stock(plan_code, device)
    dev_label = "ПК" if device == "pc" else "Телефон"
    await _audit(
        db,
        cq.from_user.id if cq.from_user else None,
        "stock_clear",
        f"{plan_code}/{device} -{deleted}",
    )
    if cq.message:
        await cq.message.answer(
            f"🗑 Удалено <b>{deleted} шт.</b> из склада <code>{plan_code}/{dev_label}</code>.",
            parse_mode="HTML",
            reply_markup=admin_root_inline_kb(),
        )
    await cq.answer()


# ── Личное сообщение пользователю ──────────────────────────────────────────

@router.message(F.text == "✉️ Написать юзеру")
@router.callback_query(F.data == "adm:dm")
async def dm_entry(event: Message | CallbackQuery, state: FSMContext, settings: Settings) -> None:
    uid = event.from_user.id if event.from_user else None
    if not is_admin(uid, settings):
        if isinstance(event, CallbackQuery):
            await event.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(DirectMessageStates.waiting_user)
    text = (
        "✉️ <b>Личное сообщение пользователю</b>\n\n"
        "Введите <b>user_id</b>, <b>@username</b> или часть имени."
    )
    if isinstance(event, CallbackQuery):
        if event.message:
            await event.message.answer(text, parse_mode="HTML")
        await event.answer()
    else:
        await event.answer(text, parse_mode="HTML")


@router.message(DirectMessageStates.waiting_user, F.text)
async def dm_user_input(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await state.clear()
        return
    raw = (message.text or "").strip()
    if raw.lower() in ("отмена", "cancel"):
        await state.clear()
        await message.answer("Отменено.", reply_markup=admin_root_inline_kb())
        return
    if raw.isdigit() or (raw.startswith("@") and len(raw) > 1):
        uid, err = await db.resolve_target_user_id(raw)
        if err:
            rows = await db.search_users_by_username(raw.lstrip("@"), 8)
            if rows:
                await message.answer("Несколько совпадений — выберите:", reply_markup=dm_user_pick_kb(rows))
            else:
                await message.answer(f"Не найден: {err}")
            return
        await _dm_set_target(message, state, db, uid)
        return
    rows = await db.search_users_by_username(raw, 8)
    if not rows:
        await message.answer("Не найден. Введите user_id, @username или часть ника.")
        return
    if len(rows) == 1:
        await _dm_set_target(message, state, db, int(rows[0]["user_id"]))
        return
    await message.answer("Выберите пользователя:", reply_markup=dm_user_pick_kb(rows))


async def _dm_set_target(message: Message, state: FSMContext, db: Database, uid: int) -> None:
    await state.update_data(dm_target_id=uid)
    await state.set_state(DirectMessageStates.waiting_text)
    ur = await db.get_user_row(uid)
    name = f"@{ur['username']}" if ur and ur["username"] else str(uid)
    await message.answer(
        f"Получатель: <b>{name}</b> (<code>{uid}</code>)\n\n"
        "Напишите текст (HTML поддерживается, можно фото с подписью).",
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("dm_pick:"))
async def dm_pick_user(cq: CallbackQuery, state: FSMContext, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    uid = int(cq.data.split(":", 1)[1])
    if cq.message:
        await _dm_set_target(cq.message, state, db, uid)
    await cq.answer()


@router.message(DirectMessageStates.waiting_text)
async def dm_got_text(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await state.clear()
        return
    text = (message.text or message.caption or "").strip()
    if text.lower() in ("отмена", "cancel"):
        await state.clear()
        await message.answer("Отменено.", reply_markup=admin_root_inline_kb())
        return
    data = await state.get_data()
    uid = int(data.get("dm_target_id", 0))
    if not uid:
        await state.clear()
        await message.answer("Сессия сброшена.")
        return
    await state.update_data(
        dm_text=text,
        dm_photo_id=message.photo[-1].file_id if message.photo else None,
    )
    ur = await db.get_user_row(uid)
    name = f"@{ur['username']}" if ur and ur["username"] else str(uid)
    preview = (text[:200] + "…") if len(text) > 200 else text
    await message.answer(
        f"Получатель: <b>{name}</b> (<code>{uid}</code>)\n\nПредпросмотр:\n{preview}\n\nОтправить?",
        parse_mode="HTML",
        reply_markup=dm_confirm_kb(uid),
    )


@router.callback_query(F.data.startswith("dm_send:"))
async def dm_send(cq: CallbackQuery, state: FSMContext, db: Database, settings: Settings, shop_bot: Bot | None) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    uid = int(cq.data.split(":", 1)[1])
    data = await state.get_data()
    text = str(data.get("dm_text") or "")
    photo_id = data.get("dm_photo_id")
    await state.clear()
    bot = _send_bot(shop_bot, cq)
    try:
        if photo_id:
            await bot.send_photo(uid, photo_id, caption=text or None, parse_mode="HTML")
        else:
            await bot.send_message(uid, text, parse_mode="HTML")
    except Exception as e:
        if cq.message:
            await cq.message.answer(f"❌ Не удалось отправить: <code>{html.escape(str(e))}</code>",
                                    parse_mode="HTML", reply_markup=admin_root_inline_kb())
        await cq.answer()
        return
    await _audit(db, cq.from_user.id if cq.from_user else None, "dm_send", f"-> {uid}")
    if cq.message:
        await cq.message.answer(f"✅ Сообщение доставлено (<code>{uid}</code>).",
                                parse_mode="HTML", reply_markup=admin_root_inline_kb())
    await cq.answer("Отправлено!")


# ── Серверы VLESS (пул подписки для ПК) ────────────────────────────────────

@router.message(F.text == "🌐 Серверы VLESS")
@router.callback_query(F.data == "adm:servers")
async def servers_overview(event: Message | CallbackQuery, db: Database, settings: Settings) -> None:
    uid = event.from_user.id if event.from_user else None
    if not is_admin(uid, settings):
        if isinstance(event, CallbackQuery):
            await event.answer("Нет доступа", show_alert=True)
        return
    rows = await db.list_server_links(active_only=True)
    lines = [
        f"🌐 <b>Серверы VLESS:</b> {len(rows)} шт.",
        "Выдаются при покупке с выбором «💻 ПК» (подписка из всех серверов).\n",
    ]
    for r in rows[:15]:
        rem = r["remark"] or "—"
        lines.append(f"• {html.escape(str(rem))}")
    lines.append("\nЗагрузите Xray JSON-конфиг(и) или vless:// ссылки.")
    text = "\n".join(lines)
    kb = servers_manage_kb(len(rows))
    if isinstance(event, CallbackQuery):
        if event.message:
            try:
                await event.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
            except Exception:
                await event.message.answer(text, parse_mode="HTML", reply_markup=kb)
        await event.answer()
    else:
        await event.answer(text, parse_mode="HTML", reply_markup=kb)


@router.callback_query(F.data == "srv_upload")
async def srv_upload_start(cq: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(ServerPoolStates.waiting_configs)
    if cq.message:
        await cq.message.answer(
            "🌐 <b>Загрузка серверов</b>\n\n"
            "Пришлите одним сообщением:\n"
            "• Xray client JSON (один или массив), <b>или</b>\n"
            "• vless:// ссылки (каждая с новой строки).\n\n"
            "Я преобразую конфиги в vless-ссылки и добавлю в подписку для ПК.\n"
            "<i>Отмена — «отмена».</i>",
            parse_mode="HTML",
        )
    await cq.answer()


@router.message(ServerPoolStates.waiting_configs, F.text | F.caption)
async def srv_upload_finish(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await state.clear()
        return
    raw = (message.text or message.caption or "").strip()
    if raw.lower() in ("отмена", "cancel"):
        await state.clear()
        await message.answer("Отменено.", reply_markup=admin_root_inline_kb())
        return
    await state.clear()
    from utils.vless_tools import parse_configs
    links = parse_configs(raw)
    if not links:
        await message.answer(
            "Не удалось распознать ни одного сервера. Проверьте JSON или vless:// ссылки.",
            reply_markup=admin_root_inline_kb(),
        )
        return
    pairs: list[tuple[str, str | None]] = []
    for lk in links:
        remark = None
        if "#" in lk:
            import urllib.parse
            remark = urllib.parse.unquote(lk.split("#", 1)[1])
        pairs.append((lk, remark))
    added = await db.add_server_links(pairs)
    total = await db.server_pool_count()
    await _audit(db, message.from_user.id if message.from_user else None, "srv_add", f"+{added}")
    await message.answer(
        f"✅ Добавлено серверов: <b>{added}</b>.\nВсего в пуле: <b>{total}</b>.\n\n"
        "При покупке «💻 ПК» клиент получит подписку со всеми серверами.",
        parse_mode="HTML",
        reply_markup=admin_root_inline_kb(),
    )


@router.callback_query(F.data == "srv_clear")
async def srv_clear(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    deleted = await db.clear_server_pool()
    await _audit(db, cq.from_user.id if cq.from_user else None, "srv_clear", f"-{deleted}")
    if cq.message:
        await cq.message.answer(f"🗑 Пул серверов очищен ({deleted} шт.).", reply_markup=admin_root_inline_kb())
    await cq.answer()


@router.callback_query(F.data == "adm:broadcast")
async def adm_broadcast_open(cq: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    await state.clear()
    if cq.message:
        await _safe_edit_text(
            cq.message,"Выберите аудиторию рассылки:", reply_markup=broadcast_audience_kb())
    await cq.answer()


@router.callback_query(F.data.startswith("bc_aud:"))
async def adm_broadcast_audience(
    cq: CallbackQuery,
    state: FSMContext,
    settings: Settings,
) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    key = cq.data.split(":", 1)[1]
    if key not in {"all", "active", "nosub"}:
        await cq.answer()
        return
    await state.set_state(BroadcastStates.waiting_message)
    await state.update_data(audience=key)
    if cq.message:
        await _safe_edit_text(
            cq.message,
            "Пришлите **одним сообщением** текст рассылки.\nДалее — подтверждение.",
            parse_mode="Markdown",
        )
    await cq.answer()


@router.message(StateFilter(BroadcastStates.waiting_message), F.text)
async def adm_broadcast_draft(message: Message, state: FSMContext, settings: Settings) -> None:
    if not is_admin(message.from_user.id if message.from_user else None, settings):
        await state.clear()
        return
    text = (message.text or "").strip()
    if len(text) < 3:
        await message.answer("Слишком коротко.")
        return
    await state.update_data(draft=text)
    await state.set_state(BroadcastStates.confirm)
    preview = text[:3500] + ("…" if len(text) > 3500 else "")
    await message.answer(
        f"Предпросмотр:\n\n{preview}\n\nОтправить?",
        reply_markup=broadcast_confirm_kb(),
    )


@router.callback_query(StateFilter(BroadcastStates.confirm), F.data == "bc:cancel")
async def adm_broadcast_cancel(cq: CallbackQuery, state: FSMContext, settings: Settings) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    await state.clear()
    if cq.message:
        await _safe_edit_text(
            cq.message,"Рассылка отменена.", reply_markup=admin_kb())
    await cq.answer()


@router.callback_query(StateFilter(BroadcastStates.confirm), F.data == "bc:send")
async def adm_broadcast_send(
    cq: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
    shop_bot: Bot | None,
) -> None:
    if not is_admin(cq.from_user.id if cq.from_user else None, settings):
        await cq.answer("Нет доступа", show_alert=True)
        return
    data = await state.get_data()
    text = str(data.get("draft") or "")
    audience = str(data.get("audience") or "all")
    if not text:
        await cq.answer("Нет текста", show_alert=True)
        return
    if audience == "all":
        ids = await db.list_broadcast_users_all()
    elif audience == "active":
        ids = await db.list_broadcast_users_active_sub()
    else:
        ids = await db.list_broadcast_users_no_sub()
    await state.clear()
    if cq.message:
        await _safe_edit_text(
            cq.message,
            f"Начинаю рассылку: {len(ids)} получателей.",
            reply_markup=admin_kb(),
        )
    await cq.answer()
    bot = _send_bot(shop_bot, cq)
    batch = max(1, settings.broadcast_batch)
    pause = max(0, settings.broadcast_pause_ms) / 1000.0
    ok = 0
    fail = 0
    for i, uid in enumerate(ids):
        try:
            await bot.send_message(uid, text)
            ok += 1
        except Exception:
            fail += 1
        if (i + 1) % batch == 0 and pause > 0:
            await asyncio.sleep(pause)
    admin_id = cq.from_user.id if cq.from_user else None
    if admin_id is not None:
        try:
            await cq.bot.send_message(
                admin_id,
                f"Рассылка завершена. Успешно: {ok}, ошибок: {fail}. (отправитель: бот магазина)",
            )
        except Exception:
            logging.exception("broadcast report")
    await _audit(
        db,
        cq.from_user.id if cq.from_user else None,
        "broadcast",
        f"{audience} ok={ok} fail={fail}",
    )
