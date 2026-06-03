from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup


def admin_main_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="Статистика"),
                KeyboardButton(text="Заявки на оплату"),
            ],
            [
                KeyboardButton(text="Пользователи"),
                KeyboardButton(text="Рассылка"),
            ],
            [
                KeyboardButton(text="Промокоды"),
                KeyboardButton(text="Поиск"),
            ],
            [
                KeyboardButton(text="Журнал"),
                KeyboardButton(text="Помощь"),
            ],
            [KeyboardButton(text="Цены тарифов"), KeyboardButton(text="Подписки и промо")],
            [KeyboardButton(text="🌐 Серверы VLESS"), KeyboardButton(text="✉️ Написать юзеру")],
        ],
        resize_keyboard=True,
    )


def admin_root_inline_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Статистика", callback_data="adm:stats"),
                InlineKeyboardButton(text="Заявки", callback_data="adm:pending"),
            ],
            [
                InlineKeyboardButton(text="Пользователи", callback_data="adm:users"),
                InlineKeyboardButton(text="Рассылка", callback_data="adm:broadcast"),
            ],
            [
                InlineKeyboardButton(text="Промокоды", callback_data="adm:promos"),
                InlineKeyboardButton(text="Поиск", callback_data="adm:search"),
            ],
            [
                InlineKeyboardButton(text="Цены тарифов", callback_data="adm:prices"),
                InlineKeyboardButton(text="Журнал", callback_data="adm:logs"),
            ],
            [
                InlineKeyboardButton(text="Подписки и промо", callback_data="adm:subhelp"),
            ],
            [
                InlineKeyboardButton(text="🌐 Серверы VLESS", callback_data="adm:servers"),
                InlineKeyboardButton(text="✉️ Написать юзеру", callback_data="adm:dm"),
            ],
        ]
    )


def admin_kb() -> InlineKeyboardMarkup:
    return admin_root_inline_kb()


def broadcast_audience_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Всем пользователям", callback_data="bc_aud:all")],
            [InlineKeyboardButton(text="С активной подпиской", callback_data="bc_aud:active")],
            [InlineKeyboardButton(text="Без подписки / истекла", callback_data="bc_aud:nosub")],
            [InlineKeyboardButton(text="« Назад", callback_data="adm:back")],
        ]
    )


def broadcast_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Отправить", callback_data="bc:send"),
                InlineKeyboardButton(text="Отмена", callback_data="bc:cancel"),
            ]
        ]
    )


def admin_order_kb(order_id: int, buyer_user_id: int, auto_available: int = 0) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    # Главное действие — всегда видно: подтвердить оплату → подписка выдаётся сама
    rows.append([
        InlineKeyboardButton(
            text="✅ Подтвердить оплату (автовыдача)",
            callback_data=f"adm_autodeliver:{order_id}",
        )
    ])
    rows.append([
        InlineKeyboardButton(
            text="✍️ Выдать вручную (ключом)",
            callback_data=f"adm_pay:{order_id}",
        )
    ])
    rows.append([
        InlineKeyboardButton(
            text="❌ Отменить заявку",
            callback_data=f"adm_cancel:{order_id}",
        )
    ])
    rows.append([
        InlineKeyboardButton(
            text="📋 Скопировать user_id",
            callback_data=f"adm_copyuid:{order_id}",
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def pending_orders_kb(rows: list) -> InlineKeyboardMarkup:
    lines: list[list[InlineKeyboardButton]] = []
    for r in rows:
        oid = int(r["id"])
        pc = str(r["plan_code"])
        pr = int(r["price_rub"])
        lines.append(
            [
                InlineKeyboardButton(
                    text=f"#{oid} {pc} {pr}₽",
                    callback_data=f"adm_open:{oid}",
                )
            ]
        )
    lines.append([InlineKeyboardButton(text="« В меню", callback_data="adm:back")])
    return InlineKeyboardMarkup(inline_keyboard=lines)


def admin_plan_prices_pick_kb() -> InlineKeyboardMarkup:
    from config import PLANS

    rows: list[list[InlineKeyboardButton]] = []
    for code, meta in PLANS.items():
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{meta['title']} ({code})",
                    callback_data=f"adm_pricepick:{code}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="« В меню", callback_data="adm:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def stock_plan_pick_kb(counts: dict) -> InlineKeyboardMarkup:
    """counts: {(plan_code, device): count}. Кнопка на каждый тариф×устройство."""
    from config import PLANS

    rows: list[list[InlineKeyboardButton]] = []
    for code, meta in PLANS.items():
        pc = counts.get((code, "pc"), 0)
        mob = counts.get((code, "mobile"), 0)
        rows.append([
            InlineKeyboardButton(
                text=f"💻 {meta['title']} — {pc} шт.",
                callback_data=f"stock_upload:{code}:pc",
            ),
            InlineKeyboardButton(
                text=f"📱 {meta['title']} — {mob} шт.",
                callback_data=f"stock_upload:{code}:mobile",
            ),
        ])
    rows.append([InlineKeyboardButton(text="« В меню", callback_data="adm:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def stock_manage_kb(plan_code: str, device: str, count: int) -> InlineKeyboardMarkup:
    dev_label = "ПК" if device == "pc" else "Телефон"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text=f"➕ Добавить ({plan_code}/{dev_label})",
                callback_data=f"stock_upload:{plan_code}:{device}",
            )],
            [InlineKeyboardButton(
                text=f"🗑 Очистить ({count} шт.)",
                callback_data=f"stock_clear:{plan_code}:{device}",
            )],
            [InlineKeyboardButton(text="« Назад к складу", callback_data="adm:stock")],
        ]
    )


def servers_manage_kb(count: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Загрузить конфиги (JSON/vless)", callback_data="srv_upload")],
            [InlineKeyboardButton(text=f"🗑 Очистить пул ({count} шт.)", callback_data="srv_clear")],
            [InlineKeyboardButton(text="« В меню", callback_data="adm:back")],
        ]
    )


def dm_confirm_kb(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="✅ Отправить", callback_data=f"dm_send:{user_id}"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="adm:back"),
        ]]
    )


def dm_user_pick_kb(rows: list) -> InlineKeyboardMarkup:
    lines = []
    for r in rows[:8]:
        uid = int(r["user_id"])
        un = f"@{r['username']}" if r["username"] else str(uid)
        name = r["first_name"] or ""
        lines.append([InlineKeyboardButton(text=f"{un} {name}".strip(), callback_data=f"dm_pick:{uid}")])
    lines.append([InlineKeyboardButton(text="« Отмена", callback_data="adm:back")])
    return InlineKeyboardMarkup(inline_keyboard=lines)


