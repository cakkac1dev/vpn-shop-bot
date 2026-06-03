import html
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import FSInputFile, CallbackQuery, Message

from config import PLANS, Settings, yoomoney_fundraise_url
from database import Database
from keyboards import (
    device_select_kb,
    faq_menu_kb,
    lang_select_kb,
    main_hub_inline_kb,
    main_menu_kb,
    my_key_kb,
    order_kb,
    pay_method_kb,
    plans_kb,
    referral_kb,
    support_entry_kb,
    yoomoney_instruction_kb,
)
from pricing import apply_promo_rub, stars_invoice_amount_db
from states import PromoStates
from utils.branding import (
    about_caption_html,
    pay_manual_caption_html,
    plans_intro_html,
    promo_saved_caption_html,
    referral_block_html,
    subscription_caption_html,
    subscription_no_sub_caption_html,
    welcome_caption_html,
    yoomoney_instruction_caption_html,
)
from utils.i18n import LANGS, t
from utils.notify import buyer_label, notify_admins

router = Router(name="user")


def _status_ru(status: str) -> str:
    return {
        "pending": "ожидает оплаты",
        "paid": "оплачен",
        "cancelled": "отменён",
    }.get(status, status)


def _fmt_order_line(o) -> str:
    code = str(o["plan_code"])
    title = PLANS.get(code, {}).get("title", code)
    st = _status_ru(str(o["status"]))
    try:
        dt = datetime.fromisoformat(str(o["created_at"]))
        when = dt.strftime("%d.%m.%Y %H:%M")
    except ValueError:
        when = "—"
    return f"• {title} — {st} — {o['price_rub']} ₽ — {when}"


async def _answer_main_hub(message: Message, settings: Settings, lang: str = "ru") -> None:
    hub = main_hub_inline_kb(lang)
    cap = t("welcome", lang, bonus=settings.referral_bonus_days)
    path = settings.welcome_banner_path
    if path and path.is_file():
        await message.answer_photo(FSInputFile(path), caption=cap, parse_mode="HTML", reply_markup=hub)
    else:
        await message.answer(cap, parse_mode="HTML", reply_markup=hub)


async def _send_reply_menu(message: Message) -> None:
    await message.answer("Выберите раздел кнопками ниже 👇", reply_markup=main_menu_kb())


async def _send_welcome_bundle(message: Message, settings: Settings, lang: str = "ru") -> None:
    await _answer_main_hub(message, settings, lang)
    await _send_reply_menu(message)


def _parse_start_ref(args: str | None) -> int | None:
    if not args:
        return None
    a = args.strip()
    if a.startswith("ref") and a[3:].isdigit():
        return int(a[3:])
    return None


def _parse_dt(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def _expires_human(iso: str) -> str:
    try:
        return _parse_dt(iso).strftime("%d.%m.%Y %H:%M UTC")
    except ValueError:
        return iso


_PLACEHOLDER_MARKERS = (
    "Оплата Telegram Stars получена",
    "Подписка продлена",
    "напишите в поддержку",
    "Напишите в поддержку",
    "Crypto (",
    "Ключ будет выдан",
    "__pending_stock__",
)


def _extract_real_key(raw: str) -> str | None:
    """Реальный ключ/ссылка из vpn_payload. None если заглушка."""
    text = raw.strip()
    if text.startswith("Stars:"):
        parts = text.split("\n", 1)
        text = parts[1].strip() if len(parts) > 1 else ""
    if not text or any(m in text for m in _PLACEHOLDER_MARKERS):
        return None
    return text


def _display_access_payload(raw: str) -> str:
    return _extract_real_key(raw) or ""


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, db: Database, settings: Settings, lang: str = "ru") -> None:
    if message.from_user is None:
        return
    u = message.from_user
    ref = _parse_start_ref(command.args)
    if ref is not None:
        await db.try_set_referrer(u.id, ref)
    await db.upsert_user(u.id, u.username, u.full_name or u.first_name)
    await _send_welcome_bundle(message, settings, lang)


@router.message(Command("help"))
@router.message(F.text == "Помощь")
async def cmd_help(message: Message) -> None:
    await message.answer(
        "Как пользоваться ботом:\n\n"
        "• Купить VPN — тарифы, оплата Stars, ЮMoney или по реквизитам.\n"
        "• Моя подписка — срок, реферальная ссылка (+дней за друга).\n"
        "• Мои заказы — последние заявки и статусы.\n"
        "• Промокод — введите код до оплаты.\n"
        "• Поддержка — тикет или контакт.\n\n"
        "Команда /start — обновить меню. Вопросы по оплате — после «Я оплатил» ждите ответа."
    )


async def deliver_my_orders(message: Message, db: Database) -> None:
    if message.from_user is None:
        return
    rows = await db.user_orders(message.from_user.id, 12)
    if not rows:
        await message.answer("Заказов пока нет. Оформите покупку в «Купить VPN».")
        return
    lines = "\n".join(_fmt_order_line(r) for r in rows)
    await message.answer(
        f"<b>Ваши последние заказы</b>\n\n{lines}\n\n<i>Номера заказов скрыты.</i>",
        parse_mode="HTML",
    )


@router.message(F.text == "Мои заказы")
async def my_orders(message: Message, db: Database) -> None:
    await deliver_my_orders(message, db)


@router.message(F.text == "Купить VPN")
async def buy_vpn(message: Message, db: Database) -> None:
    await message.answer(
        plans_intro_html(),
        parse_mode="HTML",
        reply_markup=await plans_kb(db),
    )


@router.callback_query(F.data == "shop:plans")
async def shop_plans(cq: CallbackQuery, db: Database) -> None:
    if cq.message:
        await cq.message.edit_text(
            plans_intro_html(),
            parse_mode="HTML",
            reply_markup=await plans_kb(db),
        )
    await cq.answer()


async def deliver_my_sub(message: Message, db: Database, settings: Settings, lang: str = "ru") -> None:
    if message.from_user is None:
        return
    me = await message.bot.get_me()
    uname = me.username
    bonus = settings.referral_bonus_days
    ref_html = referral_block_html(bonus) if uname else ""
    sub = await db.get_subscription(message.from_user.id)
    path = settings.welcome_banner_path

    async def send_cap(cap: str, rkb=None) -> None:
        if path and path.is_file():
            await message.answer_photo(FSInputFile(path), caption=cap, parse_mode="HTML", reply_markup=rkb)
        else:
            await message.answer(cap, parse_mode="HTML", reply_markup=rkb)

    if not sub:
        cap = t("sub_none", lang) + (ref_html if uname else "")
        kb = referral_kb(uname, message.from_user.id, bonus) if uname else None
        await send_cap(cap, kb)
        return

    code = str(sub["plan_code"])
    plan_title = PLANS.get(code, {}).get("title", code)
    exp_human = _expires_human(str(sub["expires_at"]))
    paid = await db.get_latest_paid_access(message.from_user.id)
    access_payload: str | None = None
    if paid and str(paid["vpn_payload"] or "").strip():
        rk = _extract_real_key(str(paid["vpn_payload"]))
        if rk:
            access_payload = rk
            pc = str(paid["plan_code"])
            plan_title = PLANS.get(pc, {}).get("title", plan_title)

    access_block = ""
    lost_hint = ""
    if access_payload:
        body = html.escape(access_payload.strip())
        access_block = f"🔑 <b>Данные доступа:</b>\n<blockquote>{body}</blockquote>\n\n"
    else:
        lost_hint = t("lost_key_hint", lang)

    cap = t("sub_active", lang, access_block=access_block, title=html.escape(plan_title),
            expires=html.escape(exp_human), lost_hint=lost_hint) + (ref_html if uname else "")

    if uname:
        import urllib.parse as _up
        from aiogram.types import InlineKeyboardButton as IKB, InlineKeyboardMarkup as IKM
        ref_url = f"https://t.me/{uname}?start=ref{message.from_user.id}"
        share_text = f"VPN по моей ссылке — после твоей первой оплаты мне +{bonus} дн."
        share_url = "https://t.me/share/url?" + _up.urlencode({"url": ref_url, "text": share_text})
        kb = IKM(inline_keyboard=[
            [IKB(text=t("my_key_btn", lang), callback_data="mykey:show")],
            [IKB(text=t("share_friend", lang), url=share_url)],
            [IKB(text=t("open_bot", lang), url=ref_url)],
            [IKB(text=t("back_menu", lang), callback_data="menu:main")],
        ])
    else:
        kb = my_key_kb(lang)
    await send_cap(cap, kb)


@router.message(F.text == "Моя подписка")
async def my_sub(message: Message, db: Database, settings: Settings, lang: str = "ru") -> None:
    await deliver_my_sub(message, db, settings, lang)


@router.message(F.text == "Поддержка")
async def support(message: Message, settings: Settings) -> None:
    await message.answer(
        "Выберите способ связи:",
        reply_markup=support_entry_kb(settings.support_username or None),
    )


@router.message(F.text == "О сервисе")
async def about(message: Message) -> None:
    await message.answer(about_caption_html(), parse_mode="HTML")


@router.message(F.text == "Промокод")
async def promo_start(message: Message, state: FSMContext) -> None:
    await state.set_state(PromoStates.waiting_code)
    await message.answer("Пришлите код промокода одним сообщением (латиница/цифры).")


@router.message(PromoStates.waiting_code, F.text)
async def promo_apply(message: Message, state: FSMContext, db: Database) -> None:
    if message.from_user is None:
        return
    code = (message.text or "").strip()
    if len(code) < 2:
        await message.answer("Слишком короткий код.")
        return
    row = await db.get_promo(code)
    if not row or not await db.is_promo_valid_now(row):
        await state.clear()
        await message.answer("Промокод не найден или недействителен.")
        return
    await db.set_pending_promo(message.from_user.id, str(row["code"]))
    await state.clear()
    await message.answer(
        promo_saved_caption_html(
            str(row["code"]),
            int(row["discount_percent"] or 0),
            int(row["discount_rub"] or 0),
        ),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "menu:main")
async def back_main(cq: CallbackQuery, settings: Settings, lang: str = "ru") -> None:
    if cq.message:
        await cq.message.edit_reply_markup(reply_markup=None)
        await _answer_main_hub(cq.message, settings, lang)
        await _send_reply_menu(cq.message)
    await cq.answer()


@router.callback_query(F.data.startswith("plan:"))
async def pick_plan(cq: CallbackQuery, db: Database, settings: Settings, lang: str = "ru") -> None:
    if cq.from_user is None or cq.message is None:
        await cq.answer()
        return
    code = cq.data.split(":", 1)[1]
    if code not in PLANS:
        await cq.answer("Тариф недоступен", show_alert=True)
        return
    meta = PLANS[code]
    # Сначала выбор устройства, потом способ оплаты
    await cq.message.edit_text(
        t("device_choose", lang, title=meta["title"]),
        parse_mode="HTML",
        reply_markup=device_select_kb(code, lang),
    )
    await cq.answer()


@router.callback_query(F.data.startswith("device:"))
async def pick_device(cq: CallbackQuery, db: Database, settings: Settings, lang: str = "ru") -> None:
    if cq.from_user is None or cq.message is None:
        await cq.answer()
        return
    _, device, code = cq.data.split(":", 2)
    if device not in ("pc", "mobile") or code not in PLANS:
        await cq.answer("Недоступно", show_alert=True)
        return
    await db.set_pending_device(cq.from_user.id, device)
    meta = PLANS[code]
    prub = await db.get_plan_price_rub(code)
    stars_n = await db.get_plan_stars(code)
    pend = await db.get_pending_promo_code(cq.from_user.id)
    extra = ""
    promo_row = None
    if pend:
        promo_row = await db.get_promo(pend)
        if promo_row and await db.is_promo_valid_now(promo_row):
            extra = f"\n\n💳 Промокод: <code>{html.escape(pend)}</code>"
        else:
            promo_row = None

    if promo_row:
        final_rub, disc_rub = apply_promo_rub(prub, promo_row)
        final_stars = await stars_invoice_amount_db(db, code, promo_row)
        price_line = (
            f"💰 К оплате: <b>{final_rub} ₽</b> <i>(без промо: {prub} ₽)</i>\n"
            f"⭐ Stars: <b>{final_stars}⭐</b> <i>(без промо: {stars_n}⭐)</i>\n"
        )
        if disc_rub > 0:
            price_line += f"🎟 Скидка: <b>−{disc_rub} ₽</b>\n"
    else:
        price_line = f"💰 <b>{prub} ₽</b> или <b>{stars_n}⭐</b>\n"

    await cq.message.edit_text(
        f"{plans_intro_html().rstrip()}\n\n"
        f"📦 <b>{meta['title']}</b>\n"
        f"{price_line}"
        f"Выберите способ оплаты:{extra}",
        parse_mode="HTML",
        reply_markup=await pay_method_kb(db, code, promo_row, settings=settings, lang=lang),
    )
    await cq.answer()


@router.callback_query(F.data.startswith("pay:yoomoney:"))
async def pay_yoomoney(
    cq: CallbackQuery,
    db: Database,
    settings: Settings,
    admin_notify_bot: Bot | None = None,
) -> None:
    if cq.from_user is None or cq.message is None:
        await cq.answer()
        return
    code = cq.data.split(":", 2)[2]
    if code not in PLANS:
        await cq.answer("Тариф недоступен", show_alert=True)
        return
    url = yoomoney_fundraise_url(code)
    if not url:
        await cq.answer("ЮMoney для этого тарифа не настроен", show_alert=True)
        return
    meta = PLANS[code]
    base = await db.get_plan_price_rub(code)
    pend = await db.get_pending_promo_code(cq.from_user.id)
    promo_row = await db.get_promo(pend) if pend else None
    if pend and (not promo_row or not await db.is_promo_valid_now(promo_row)):
        await db.clear_pending_promo(cq.from_user.id)
        promo_row = None
        pend = None

    final_rub, discount = apply_promo_rub(base, promo_row)
    promo_code = str(promo_row["code"]) if promo_row and pend else None

    oid = await db.create_order(
        cq.from_user.id,
        code,
        final_rub,
        payment_method="yoomoney",
        promo_code=promo_code,
        discount_rub=discount,
    )
    if promo_code:
        await db.clear_pending_promo(cq.from_user.id)

    cap = yoomoney_instruction_caption_html(
        meta["title"],
        final_rub,
        discount,
        timeout_hours=settings.manual_order_timeout_hours,
    )
    await cq.message.edit_text(
        cap,
        parse_mode="HTML",
        reply_markup=yoomoney_instruction_kb(code, url, oid),
    )
    await cq.answer()

    if settings.admin_ids:
        buyer = buyer_label(cq.from_user)
        await notify_admins(
            cq.bot,
            settings.admin_ids,
            (
                f"Новая заявка ЮMoney #{oid}\n"
                f"Покупатель: {buyer}\n"
                f"Тариф: {meta['title']} ({code}), сумма: {final_rub} ₽"
                + (f", промо: {promo_code}" if promo_code else "")
            ),
            admin_notify_bot=admin_notify_bot,
        )


@router.callback_query(F.data.startswith("pay:manual:"))
async def pay_manual(
    cq: CallbackQuery,
    db: Database,
    settings: Settings,
    admin_notify_bot: Bot | None = None,
) -> None:
    if cq.from_user is None or cq.message is None:
        await cq.answer()
        return
    code = cq.data.split(":", 2)[2]
    if code not in PLANS:
        await cq.answer("Тариф недоступен", show_alert=True)
        return
    meta = PLANS[code]
    base = await db.get_plan_price_rub(code)
    pend = await db.get_pending_promo_code(cq.from_user.id)
    promo_row = await db.get_promo(pend) if pend else None
    if pend and (not promo_row or not await db.is_promo_valid_now(promo_row)):
        await db.clear_pending_promo(cq.from_user.id)
        promo_row = None
        pend = None

    final_rub, discount = apply_promo_rub(base, promo_row)
    promo_code = str(promo_row["code"]) if promo_row and pend else None

    oid = await db.create_order(
        cq.from_user.id,
        code,
        final_rub,
        payment_method="manual",
        promo_code=promo_code,
        discount_rub=discount,
    )
    if promo_code:
        await db.clear_pending_promo(cq.from_user.id)

    cap = pay_manual_caption_html(
        meta["title"],
        final_rub,
        discount,
        settings.payment_details,
        settings.manual_order_timeout_hours,
    )
    await cq.message.edit_text(cap, parse_mode="HTML", reply_markup=order_kb(oid))
    await cq.answer()

    if settings.admin_ids:
        buyer = buyer_label(cq.from_user)
        await notify_admins(
            cq.bot,
            settings.admin_ids,
            (
                f"Новая заявка на покупку #{oid}\n"
                f"Покупатель: {buyer}\n"
                f"Тариф: {meta['title']} ({code}), сумма: {final_rub} ₽"
                + (f", промо: {promo_code}" if promo_code else "")
            ),
            admin_notify_bot=admin_notify_bot,
        )


@router.callback_query(F.data.startswith("paid:"))
async def user_paid(
    cq: CallbackQuery,
    db: Database,
    settings: Settings,
    admin_notify_bot: Bot | None = None,
) -> None:
    if cq.from_user is None or cq.message is None:
        await cq.answer()
        return
    oid = int(cq.data.split(":", 1)[1])
    order = await db.get_order(oid)
    if not order or int(order["user_id"]) != cq.from_user.id:
        await cq.answer("Заявка не найдена", show_alert=True)
        return
    if str(order["status"]) != "pending":
        await cq.answer("Эта заявка уже обработана", show_alert=True)
        return

    buyer = buyer_label(cq.from_user)
    await notify_admins(
        cq.bot,
        settings.admin_ids,
        (
            f"Отметка оплаты по заявке #{oid}\n"
            f"Покупатель: {buyer}\n"
            f"Тариф: {order['plan_code']}, сумма: {order['price_rub']} ₽"
        ),
        admin_notify_bot=admin_notify_bot,
    )
    await cq.answer("Спасибо. Ожидайте проверки.")
    await cq.message.answer("Мы уведомили администратора. После проверки вам пришлют данные доступа.")


@router.callback_query(F.data.startswith("cancel:"))
async def user_cancel(cq: CallbackQuery, db: Database) -> None:
    if cq.from_user is None or cq.message is None:
        await cq.answer()
        return
    oid = int(cq.data.split(":", 1)[1])
    order = await db.get_order(oid)
    if not order or int(order["user_id"]) != cq.from_user.id:
        await cq.answer("Заявка не найдена", show_alert=True)
        return
    ok = await db.cancel_order(oid)
    if not ok:
        await cq.answer("Нельзя отменить", show_alert=True)
        return
    await cq.message.edit_text("Заявка отменена.", parse_mode="HTML")
    await cq.answer()


@router.callback_query(F.data == "hub:buy")
async def hub_buy(cq: CallbackQuery, db: Database) -> None:
    if cq.message:
        await cq.message.answer(
            plans_intro_html(),
            parse_mode="HTML",
            reply_markup=await plans_kb(db),
        )
    await cq.answer()


@router.callback_query(F.data == "hub:sub")
async def hub_sub(cq: CallbackQuery, db: Database, settings: Settings, lang: str = "ru") -> None:
    if cq.message:
        await deliver_my_sub(cq.message, db, settings, lang)
    await cq.answer()


@router.callback_query(F.data == "hub:orders")
async def hub_orders(cq: CallbackQuery, db: Database) -> None:
    if cq.message:
        await deliver_my_orders(cq.message, db)
    await cq.answer()


@router.callback_query(F.data == "hub:support")
async def hub_support(cq: CallbackQuery, settings: Settings) -> None:
    if cq.message:
        await cq.message.answer(
            "Выберите способ связи:",
            reply_markup=support_entry_kb(settings.support_username or None),
        )
    await cq.answer()


@router.callback_query(F.data == "hub:faq")
async def hub_faq(cq: CallbackQuery) -> None:
    if cq.message:
        await cq.message.answer("Выберите раздел:", reply_markup=faq_menu_kb())
    await cq.answer()


@router.callback_query(F.data == "hub:promo")
async def hub_promo(cq: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(PromoStates.waiting_code)
    if cq.message:
        await cq.message.answer("Пришлите код промокода одним сообщением (латиница/цифры).")
    await cq.answer()


@router.callback_query(F.data == "hub:help")
async def hub_help(cq: CallbackQuery) -> None:
    if cq.message:
        await cq.message.answer(
            "Как пользоваться ботом:\n\n"
            "• Купить VPN — тарифы, оплата Stars, ЮMoney или по реквизитам.\n"
            "• Моя подписка — срок, реферальная ссылка (+дней за друга).\n"
            "• Мои заказы — последние заявки и статусы.\n"
            "• Промокод — введите код до оплаты.\n"
            "• Поддержка — тикет или контакт.\n\n"
            "Команда /start — обновить меню. Вопросы по оплате — после «Я оплатил» ждите ответа."
        )
    await cq.answer()


@router.callback_query(F.data == "hub:about")
async def hub_about(cq: CallbackQuery) -> None:
    if cq.message:
        await cq.message.answer(about_caption_html(), parse_mode="HTML")
    await cq.answer()


# ── Язык / Language ────────────────────────────────────────────────────────

@router.callback_query(F.data == "hub:lang")
async def hub_lang(cq: CallbackQuery, lang: str = "ru") -> None:
    if cq.message:
        await cq.message.answer(t("choose_lang", lang), reply_markup=lang_select_kb())
    await cq.answer()


@router.callback_query(F.data.startswith("setlang:"))
async def set_lang(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if cq.from_user is None:
        await cq.answer()
        return
    code = cq.data.split(":", 1)[1]
    if code not in LANGS:
        await cq.answer("Unknown language", show_alert=True)
        return
    await db.set_user_language(cq.from_user.id, code)
    if cq.message:
        try:
            await cq.message.edit_text(t("lang_set", code) + f" {LANGS[code]}")
        except Exception:
            pass
        await _answer_main_hub(cq.message, settings, code)
    await cq.answer()


# ── Мой ключ ───────────────────────────────────────────────────────────────

@router.callback_query(F.data == "mykey:show")
async def mykey_show(cq: CallbackQuery, db: Database, lang: str = "ru") -> None:
    if cq.from_user is None or cq.message is None:
        await cq.answer()
        return
    paid = await db.get_latest_paid_access(cq.from_user.id)
    real_key = _extract_real_key(str(paid["vpn_payload"] or "")) if paid else None
    if not real_key:
        await cq.answer(t("my_key_none", lang), show_alert=True)
        return
    await cq.message.answer(t("my_key_label", lang, key=html.escape(real_key)), parse_mode="HTML")
    await cq.answer()


# ── Fallback (последними) ──────────────────────────────────────────────────

@router.callback_query()
async def fallback_callback(cq: CallbackQuery) -> None:
    await cq.answer()


@router.message()
async def fallback_message(message: Message, state: FSMContext) -> None:
    if await state.get_state() is not None:
        return
    if message.content_type != "text":
        await message.answer("Используйте кнопки меню. Для начала — /start.", reply_markup=main_menu_kb())
        return
    await message.answer("Не понял команду. Воспользуйтесь кнопками 👇", reply_markup=main_menu_kb())
