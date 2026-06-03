"""Тексты и разметка в стиле «красивых» ботов (HTML caption, блоки)."""

from __future__ import annotations

from html import escape

from config import Settings


def welcome_caption_html(settings: Settings) -> str:
    b = settings.referral_bonus_days
    return (
        "<b>Личный кабинет VPN</b>\n\n"
        "Оформите подписку: Stars, ЮMoney (ссылка в тарифе) или переводом — доступ пришлём после проверки.\n\n"
        "📶 <b>Сеть:</b> стабильное соединение, понятное подключение.\n"
        "💳 <b>Оплата:</b> Telegram Stars, ЮMoney или реквизиты в ₽.\n"
        f"🎁 <b>Друзьям:</b> до +{b} дн. к подписке за первую оплату приглашённого — в «Моя подписка».\n\n"
        "<blockquote>Ключи и инструкции после оплаты; помощь — «Поддержка».</blockquote>\n\n"
        "<i>Действия — кнопками ниже 👇</i>"
    )


def referral_block_html(bonus_days: int) -> str:
    return (
        "\n\n🎁 <b>Пригласить друга</b>\n"
        f"После первой оплаты приглашённого вам начислят +{bonus_days} дн. к подписке.\n"
        "<i>Поделиться — выбор чата в Telegram; вторая кнопка — сразу в бота.</i>"
    )


def subscription_no_sub_caption_html(ref_html: str) -> str:
    return (
        "🔐 <b>Подписка</b>\n\n"
        "<blockquote>Активного тарифа пока нет.\nОформите в разделе «Купить VPN».</blockquote>"
        f"{ref_html}"
    )


def subscription_caption_html(
    plan_title: str,
    expires_human: str,
    ref_block_html: str,
    access_payload: str | None = None,
) -> str:
    pt = escape(str(plan_title))
    ex = escape(str(expires_human))
    access_block = ""
    if access_payload and access_payload.strip():
        body = escape(access_payload.strip())
        access_block = f"🔑 <b>Данные доступа:</b>\n<blockquote>{body}</blockquote>\n\n"
    lost_hint = (
        ""
        if access_payload and access_payload.strip()
        else "Данные доступа вы получали после оплаты. Если потеряли — напишите в поддержку.\n"
    )
    return (
        "🔐 <b>Ваша подписка</b>\n\n"
        f"{access_block}"
        f"📦 <b>Тариф:</b> {pt}\n"
        f"<blockquote>⌛ Действует до:\n{ex}</blockquote>\n"
        f"{lost_hint}"
        f"{ref_block_html}"
    )


def access_delivered_message_html(
    plan_title: str,
    expires_human: str,
    payload: str,
) -> str:
    pt = escape(str(plan_title))
    ex = escape(str(expires_human))
    body = escape(str(payload).strip())
    return (
        "✅ <b>Оплата подтверждена!</b>\n\n"
        f"📦 <b>Тариф:</b> {pt}\n"
        f"<blockquote>⌛ Действует до: {ex}</blockquote>\n\n"
        "🔑 <b>Ваши данные доступа:</b>\n"
        f"<blockquote>{body}</blockquote>\n\n"
        "<i>Сохраните этот ключ. Посмотреть позже — «Моя подписка».</i>"
    )


def promo_saved_caption_html(code: str, pct: int, rub: int) -> str:
    c = escape(str(code))
    lines = [f"Промокод <b>{c}</b> сохранён и применится при оплате тарифа.\n", "<b>Скидка:</b>"]
    if pct > 0:
        lines.append(f"• {pct}% от цены выбранного тарифа — <i>сумма в ₽ считается автоматически при оплате</i>.")
    if rub > 0:
        lines.append(f"• дополнительно −{rub} ₽ к цене (после процента).")
    if pct <= 0 and rub <= 0:
        lines.append("• без скидки по цене (проверьте настройки промокода).")
    lines.append("\n<i>Правила акции — у поддержки или в описании промо.</i>")
    return "\n".join(lines)


def about_caption_html() -> str:
    return (
        "💬 <b>О сервисе</b>\n\n"
        "Безопасный VPN для обхода блокировок и защиты трафика.\n"
        "Оплата: <b>Telegram Stars</b> (автоматически), <b>ЮMoney</b> (страница сбора по ссылке в тарифе) "
        "или <b>перевод по реквизитам</b> (проверка вручную)."
    )


def plans_intro_html() -> str:
    return (
        "🛒 <b>Тарифы VPN</b>\n\n"
        "✅ — товар есть на складе, выдача <b>мгновенная</b>\n"
        "⏳ — ключ выдаётся вручную администратором\n\n"
        "<blockquote>Выберите срок подписки ниже 👇</blockquote>"
    )


def yoomoney_instruction_caption_html(
    plan_title: str,
    amount_rub: int,
    discount_rub: int = 0,
    *,
    timeout_hours: int = 0,
) -> str:
    pt = escape(str(plan_title))
    amt = escape(str(amount_rub))
    disc = ""
    if discount_rub > 0:
        disc = f"\n🎟 Скидка по промокоду: <b>−{discount_rub} ₽</b>"
    timeout = ""
    if timeout_hours > 0:
        timeout = (
            f"\n⏱ Неоплаченная заявка отменится через <b>{timeout_hours}</b> ч.\n"
        )
    return (
        "💳 <b>Оплата через ЮMoney</b>\n\n"
        f"📦 Тариф: <b>{pt}</b>\n"
        f"💰 Сумма к оплате: <b>{amt} ₽</b>{disc}\n"
        f"{timeout}\n"
        "<b>Как оплатить</b>\n"
        "1. Нажмите кнопку ниже и <b>откройте ссылку</b> на страницу сбора.\n"
        '2. На странице нажмите <b>«Перевести»</b>.\n'
        "3. <b>Оплатите</b> удобным способом.\n\n"
        "<blockquote>После оплаты нажмите <b>«Я оплатил»</b> — администратор проверит платёж и пришлёт доступ.</blockquote>"
    )


def pay_manual_caption_html(
    plan_title: str,
    final_rub: int,
    discount_rub: int,
    payment_details: str,
    timeout_hours: int,
) -> str:
    pt = escape(str(plan_title))
    pd = escape(str(payment_details))
    disc = ""
    if discount_rub > 0:
        disc = f"\n🎟 Скидка по промокоду: <b>−{discount_rub} ₽</b>\n"
    timeout = ""
    if timeout_hours > 0:
        timeout = (
            f"\n⏱ Неоплаченный перевод отменится через <b>{timeout_hours}</b> ч.\n"
        )
    return (
        "💳 <b>Оплата по реквизитам</b>\n\n"
        f"📦 Тариф: <b>{pt}</b>\n"
        f"💰 К оплате: <b>{final_rub} ₽</b>{disc}\n"
        f"<blockquote>Реквизиты:\n{pd}</blockquote>"
        f"{timeout}\n"
        "После перевода нажмите <b>«Я оплатил»</b> — администратор проверит и пришлёт доступ."
    )
