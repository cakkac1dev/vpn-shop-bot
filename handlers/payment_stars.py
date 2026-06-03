"""Оплата Telegram Stars (XTR): инвойс, pre_checkout, successful_payment."""

import re

from aiogram import Bot, F, Router
from aiogram.types import (
    CallbackQuery,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    SuccessfulPayment,
)

from config import PLANS, Settings
from database import Database
from pricing import apply_promo_rub, stars_invoice_amount_db
from utils.notify import buyer_label, notify_admins

router = Router(name="payment_stars")

_PAYLOAD_RE = re.compile(r"^s\|(?P<plan>[0-9a-zA-Z]+)(\|p:(?P<promo>.+))?$")


def _build_payload(plan_code: str, promo_code: str | None) -> str:
    if promo_code:
        safe = promo_code.strip()
        if "|" in safe or len(safe) > 40:
            raise ValueError("bad_promo")
        return f"s|{plan_code}|p:{safe}"
    return f"s|{plan_code}"


def _parse_payload(raw: str) -> tuple[str, str | None]:
    m = _PAYLOAD_RE.match(raw.strip())
    if not m:
        raise ValueError("bad_payload")
    plan = m.group("plan")
    promo = m.group("promo")
    return plan, promo


@router.callback_query(F.data.startswith("pay:stars:"))
async def pay_stars_start(cq: CallbackQuery, db: Database, settings: Settings) -> None:
    if cq.from_user is None or cq.message is None:
        await cq.answer()
        return
    plan_code = cq.data.split(":", 2)[2]
    if plan_code not in PLANS:
        await cq.answer("Тариф недоступен", show_alert=True)
        return

    pending = await db.get_pending_promo_code(cq.from_user.id)
    promo_row = None
    if pending:
        promo_row = await db.get_promo(pending)
        if promo_row and not await db.is_promo_valid_now(promo_row):
            promo_row = None
            pending = None

    try:
        payload = _build_payload(plan_code, pending)
    except ValueError:
        await cq.answer("Промокод не подходит для Stars-оплаты", show_alert=True)
        return

    stars = await stars_invoice_amount_db(db, plan_code, promo_row)
    meta = PLANS[plan_code]
    title = f"VPN — {meta['title']}"
    desc = "Подписка VPN. После оплаты доступ активируется автоматически."
    prices = [LabeledPrice(label=title, amount=stars)]

    await cq.bot.send_invoice(
        chat_id=cq.from_user.id,
        title=title,
        description=desc,
        payload=payload,
        currency="XTR",
        prices=prices,
        provider_token="",
    )
    await cq.answer()
    await cq.message.answer(
        "Счёт в Stars отправлен выше. Если не видите сообщение — прокрутите чат вверх."
    )


@router.pre_checkout_query()
async def stars_pre_checkout(pc: PreCheckoutQuery, db: Database) -> None:
    try:
        plan_code, promo_code = _parse_payload(pc.invoice_payload)
    except ValueError:
        await pc.answer(ok=False, error_message="Некорректный счёт.")
        return
    if plan_code not in PLANS:
        await pc.answer(ok=False, error_message="Тариф недоступен.")
        return

    promo_row = await db.get_promo(promo_code) if promo_code else None
    if promo_code and (not promo_row or not await db.is_promo_valid_now(promo_row)):
        await pc.answer(ok=False, error_message="Промокод недействителен.")
        return

    expected = await stars_invoice_amount_db(db, plan_code, promo_row)
    if int(pc.total_amount) != int(expected):
        await pc.answer(ok=False, error_message="Сумма Stars не совпадает. Создайте новый счёт.")
        return

    await pc.answer(ok=True)


@router.message(F.successful_payment)
async def stars_success(
    message: Message,
    db: Database,
    settings: Settings,
    admin_notify_bot: Bot | None = None,
) -> None:
    if message.from_user is None or message.successful_payment is None:
        return
    sp: SuccessfulPayment = message.successful_payment
    try:
        plan_code, promo_code = _parse_payload(sp.invoice_payload)
    except ValueError:
        await message.answer("Оплата получена, но счёт некорректен. Напишите в поддержку.")
        return
    if plan_code not in PLANS:
        await message.answer("Оплата получена, но тариф не распознан. Напишите в поддержку.")
        return

    promo_row = await db.get_promo(promo_code) if promo_code else None
    if promo_code and (not promo_row or not await db.is_promo_valid_now(promo_row)):
        await message.answer("Оплата получена, но промокод недействителен. Напишите в поддержку.")
        return

    expected = await stars_invoice_amount_db(db, plan_code, promo_row)
    if int(sp.total_amount) != int(expected):
        await message.answer("Оплата получена, но сумма не совпала. Напишите в поддержку.")
        return

    base_rub = await db.get_plan_price_rub(plan_code)
    final_rub, discount_rub = apply_promo_rub(base_rub, promo_row)

    await db.upsert_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.full_name or message.from_user.first_name,
    )
    await db.clear_pending_promo(message.from_user.id)

    lang = await db.get_user_language(message.from_user.id)

    # Временная запись для получения order_id
    placeholder = "__pending_stock__"
    oid = await db.insert_paid_stars_order(
        message.from_user.id,
        plan_code,
        final_rub,
        placeholder,
        promo_code=promo_code,
        discount_rub=discount_rub,
        stars_paid=int(sp.total_amount),
        referral_bonus_days=settings.referral_bonus_days,
    )

    from utils.i18n import t
    from utils.subscription import resolve_access_for_device

    # Выдача зависит от выбранного устройства: ПК → VLESS, мобила → склад
    device = await db.get_pending_device(message.from_user.id)
    access = await resolve_access_for_device(db, message.from_user.id, plan_code, oid, device)

    if access:
        async with db._lock:
            await db._db.execute(
                "UPDATE orders SET vpn_payload = ? WHERE id = ?",
                (f"Stars:{int(sp.total_amount)}\n{access}", oid),
            )
            await db._db.commit()
        plan_title = PLANS[plan_code]["title"]
        sub = await db.get_subscription(message.from_user.id)
        exp = "—"
        if sub:
            try:
                from datetime import datetime
                exp = datetime.fromisoformat(str(sub["expires_at"])).strftime("%d.%m.%Y %H:%M UTC")
            except ValueError:
                exp = str(sub["expires_at"])
        msg = t("access_delivered", lang, title=plan_title, expires=exp, key=access)
        if device == "pc":
            msg += t("pc_hint", lang)
        await message.answer(msg, parse_mode="HTML")
    else:
        note = f"Stars:{int(sp.total_amount)}\nОплата получена. Ключ доступа — напишите в поддержку."
        async with db._lock:
            await db._db.execute(
                "UPDATE orders SET vpn_payload = ? WHERE id = ?", (note, oid),
            )
            await db._db.commit()
        await message.answer(
            t("stars_ok_no_stock", lang, title=PLANS[plan_code]["title"]),
            parse_mode="HTML",
        )

    buyer = buyer_label(message.from_user)
    await notify_admins(
        message.bot,
        settings.admin_ids,
        (
            f"Оплата Stars #{oid}\n"
            f"Покупатель: {buyer}\n"
            f"Тариф: {plan_code}, Stars: {sp.total_amount}, ₽ учёт: {final_rub}\n"
            f"Промо: {promo_code or '—'}"
        ),
        admin_notify_bot=admin_notify_bot,
    )
