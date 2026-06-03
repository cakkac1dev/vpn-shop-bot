import urllib.parse
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from config import PLANS, Settings, yoomoney_fundraise_url
from database import Database
from pricing import stars_invoice_amount_db
from utils.i18n import LANGS, t


def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Купить VPN"), KeyboardButton(text="Моя подписка")],
            [KeyboardButton(text="Мои заказы"), KeyboardButton(text="FAQ")],
            [KeyboardButton(text="Поддержка"), KeyboardButton(text="Промокод")],
            [KeyboardButton(text="Помощь"), KeyboardButton(text="О сервисе")],
        ],
        resize_keyboard=True,
    )


def main_hub_inline_kb(lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t("hub_buy", lang), callback_data="hub:buy"),
                InlineKeyboardButton(text=t("hub_sub", lang), callback_data="hub:sub"),
            ],
            [
                InlineKeyboardButton(text=t("hub_orders", lang), callback_data="hub:orders"),
                InlineKeyboardButton(text=t("hub_faq", lang), callback_data="hub:faq"),
            ],
            [
                InlineKeyboardButton(text="🇷🇺 Белые списки РФ", callback_data="faq:whitelist"),
            ],
            [
                InlineKeyboardButton(text=t("hub_support", lang), callback_data="hub:support"),
                InlineKeyboardButton(text=t("hub_promo", lang), callback_data="hub:promo"),
            ],
            [
                InlineKeyboardButton(text=t("hub_help", lang), callback_data="hub:help"),
                InlineKeyboardButton(text=t("hub_about", lang), callback_data="hub:about"),
            ],
            [
                InlineKeyboardButton(text=t("hub_lang", lang), callback_data="hub:lang"),
            ],
        ]
    )


def device_select_kb(plan_code: str, lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t("device_pc", lang), callback_data=f"device:pc:{plan_code}")],
            [InlineKeyboardButton(text=t("device_mobile", lang), callback_data=f"device:mobile:{plan_code}")],
            [InlineKeyboardButton(text=t("back_plans", lang), callback_data="shop:plans")],
        ]
    )


def lang_select_kb() -> InlineKeyboardMarkup:
    rows = []
    items = list(LANGS.items())
    for i in range(0, len(items), 2):
        row = [InlineKeyboardButton(text=label, callback_data=f"setlang:{code}")
               for code, label in items[i:i+2]]
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def my_key_kb(lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t("my_key_btn", lang), callback_data="mykey:show")],
            [InlineKeyboardButton(text=t("back_menu", lang), callback_data="menu:main")],
        ]
    )


def referral_kb(bot_username: str, user_id: int, bonus_days: int) -> InlineKeyboardMarkup:
    ref_url = f"https://t.me/{bot_username}?start=ref{user_id}"
    share_text = (
        f"Заходи в VPN по моей ссылке — после твоей первой оплаты пригласившему +{bonus_days} дн. к подписке."
    )
    share_url = "https://t.me/share/url?" + urllib.parse.urlencode({"url": ref_url, "text": share_text})
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📩 Поделиться другу", url=share_url)],
            [InlineKeyboardButton(text="🔗 Открыть бота", url=ref_url)],
            [InlineKeyboardButton(text="🏠 Главная", callback_data="menu:main")],
        ]
    )


_PLAN_EMOJI = {"1m": "📅", "3m": "📆", "12m": "🗓"}


async def plans_kb(db: Database) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    stock_counts = await db.stock_counts_all()
    for code, meta in PLANS.items():
        pr = await db.get_plan_price_rub(code)
        st = await db.get_plan_stars(code)
        icon = _PLAN_EMOJI.get(code, "📦")
        cnt = stock_counts.get(code, 0)
        stock_label = f" ✅" if cnt > 0 else " ⏳"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{icon} {meta['title']} — {pr} ₽ / {st}⭐{stock_label}",
                    callback_data=f"plan:{code}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="🏠 Главная", callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def pay_method_kb(
    db: Database,
    plan_code: str,
    promo_row: Any | None = None,
    settings: Settings | None = None,
    lang: str = "ru",
) -> InlineKeyboardMarkup:
    if promo_row is not None and await db.is_promo_valid_now(promo_row):
        st = await stars_invoice_amount_db(db, plan_code, promo_row)
    else:
        st = await db.get_plan_stars(plan_code)
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(text=t("pay_stars", lang, stars=st), callback_data=f"pay:stars:{plan_code}")],
    ]
    if yoomoney_fundraise_url(plan_code):
        rows.append([InlineKeyboardButton(text=t("pay_yoomoney", lang), callback_data=f"pay:yoomoney:{plan_code}")])
    if settings and settings.crypto_bot_token:
        rows.append([InlineKeyboardButton(text=t("pay_crypto", lang), callback_data=f"pay:crypto:{plan_code}")])
    rows.append([InlineKeyboardButton(text=t("pay_manual", lang), callback_data=f"pay:manual:{plan_code}")])
    rows.append([InlineKeyboardButton(text=t("back_plans", lang), callback_data="shop:plans")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def yoomoney_instruction_kb(plan_code: str, pay_url: str, order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Открыть страницу ЮMoney", url=pay_url)],
            [
                InlineKeyboardButton(text="Я оплатил", callback_data=f"paid:{order_id}"),
                InlineKeyboardButton(text="Отменить заявку", callback_data=f"cancel:{order_id}"),
            ],
            [InlineKeyboardButton(text="« К способам оплаты", callback_data=f"plan:{plan_code}")],
            [InlineKeyboardButton(text="« К тарифам", callback_data="shop:plans")],
        ]
    )


def order_kb(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Я оплатил", callback_data=f"paid:{order_id}")],
            [InlineKeyboardButton(text="Отменить заявку", callback_data=f"cancel:{order_id}")],
        ]
    )


def faq_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🇷🇺 Белые списки в России", callback_data="faq:whitelist")],
            [InlineKeyboardButton(text="Что это за VPN", callback_data="faq:what")],
            [InlineKeyboardButton(text="Как подключить (общее)", callback_data="faq:setup")],
            [InlineKeyboardButton(text="Android", callback_data="faq:android")],
            [InlineKeyboardButton(text="iOS / iPhone", callback_data="faq:ios")],
            [InlineKeyboardButton(text="Windows", callback_data="faq:win")],
            [InlineKeyboardButton(text="Возвраты и отмена", callback_data="faq:refund")],
            [InlineKeyboardButton(text="« Закрыть", callback_data="faq:close")],
        ]
    )


def support_entry_kb(support_username: str | None) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if support_username:
        rows.append(
            [
                InlineKeyboardButton(
                    text="Написать в поддержку",
                    url=f"https://t.me/{support_username}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="Создать тикет в боте", callback_data="ticket:new")])
    rows.append([InlineKeyboardButton(text="« Меню", callback_data="menu:main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
