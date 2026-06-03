"""Простая система переводов. t(key, lang, **kwargs) → строка."""
from __future__ import annotations

LANGS: dict[str, str] = {
    "ru": "🇷🇺 Русский",
    "en": "🇬🇧 English",
    "uk": "🇺🇦 Українська",
    "be": "🇧🇾 Беларуская",
    "ce": "🏔 Нохчийн",
}

TRANSLATIONS: dict[str, dict[str, str]] = {
    "ru": {
        "welcome": (
            "<b>Личный кабинет VPN</b>\n\n"
            "Оформите подписку: Stars, крипта, ЮMoney или переводом — доступ пришлём после оплаты.\n\n"
            "📶 <b>Сеть:</b> стабильное соединение, понятное подключение.\n"
            "🇷🇺 <b>Белые списки РФ</b> включены в любой тариф.\n"
            "💳 <b>Оплата:</b> Telegram Stars, крипта, ЮMoney или реквизиты.\n"
            "🎁 <b>Друзьям:</b> до +{bonus} дн. за первую оплату приглашённого — в «Моя подписка».\n\n"
            "<blockquote>Ключи и инструкции после оплаты; помощь — «Поддержка».</blockquote>\n\n"
            "<i>Действия — кнопками ниже 👇</i>"
        ),
        "choose_lang": "Выберите язык / Choose language:",
        "lang_set": "Язык изменён.",
        "sub_active": (
            "🔐 <b>Ваша подписка</b>\n\n"
            "{access_block}"
            "📦 <b>Тариф:</b> {title}\n"
            "<blockquote>⌛ Действует до:\n{expires}</blockquote>\n"
            "{lost_hint}"
        ),
        "sub_none": (
            "🔐 <b>Подписка</b>\n\n"
            "<blockquote>Активного тарифа пока нет.\nОформите в разделе «Купить VPN».</blockquote>"
        ),
        "my_key_none": "Данных доступа пока нет. Они придут после подтверждения оплаты.",
        "my_key_label": "🔑 <b>Ваш ключ доступа:</b>\n\n<code>{key}</code>",
        "reminder_3d": (
            "⏰ <b>VPN истекает через ~3 дня</b>\n\nПродлите заранее, чтобы не потерять доступ 👇"
        ),
        "reminder_1d": (
            "🔴 <b>VPN истекает в течение суток!</b>\n\nПродлите прямо сейчас 👇"
        ),
        "reminder_expired": (
            "❌ <b>Подписка VPN истекла.</b>\n\nОформите новую в разделе «Купить VPN» 👇"
        ),
        "buy_btn": "🛒 Купить VPN",
        "pay_stars": "⭐ Оплатить Stars ({stars}⭐) — авто",
        "pay_yoomoney": "💳 Оплатить в ЮMoney",
        "pay_manual": "🏦 Перевод по реквизитам (₽)",
        "pay_crypto": "💎 Крипта (USDT/TON/ETH)",
        "back_plans": "« К тарифам",
        "back_menu": "🏠 Главная",
        "crypto_invoice_sent": (
            "💎 <b>Счёт на оплату криптой создан</b>\n\n"
            "📦 Тариф: <b>{title}</b>\n💰 Сумма: <b>{amount} {asset}</b>\n\n"
            "<blockquote>Нажмите кнопку ниже для оплаты. Счёт действует <b>1 час</b>.\n"
            "После оплаты доступ активируется автоматически.</blockquote>"
        ),
        "crypto_open_btn": "💳 Открыть счёт и оплатить",
        "crypto_no_token": "Оплата криптой временно недоступна.",
        "access_delivered": (
            "✅ <b>Оплата подтверждена!</b>\n\n"
            "📦 <b>Тариф:</b> {title}\n"
            "<blockquote>⌛ Действует до: {expires}</blockquote>\n\n"
            "🔑 <b>Ваши данные доступа:</b>\n<blockquote>{key}</blockquote>\n\n"
            "<i>Сохраните ключ. Посмотреть позже — «Моя подписка».</i>"
        ),
        "stars_ok_no_stock": (
            "✅ Оплата Stars прошла успешно.\n📦 Тариф: <b>{title}</b>. Подписка активна.\n\n"
            "<i>Ключ доступа будет выдан в ближайшее время. Напишите в поддержку если не получили.</i>"
        ),
        "lost_key_hint": "Данные доступа вы получали после оплаты. Если потеряли — напишите в поддержку.\n",
        "hub_buy": "🛒 Купить VPN", "hub_sub": "🔐 Моя подписка", "hub_orders": "📋 Мои заказы",
        "hub_faq": "❓ FAQ", "hub_support": "💬 Поддержка", "hub_promo": "🎟 Промокод",
        "hub_help": "💡 Помощь", "hub_about": "ℹ️ О сервисе", "hub_lang": "🌐 Язык / Language",
        "share_friend": "📩 Поделиться другу", "open_bot": "🔗 Открыть бота", "my_key_btn": "🔑 Мой ключ",
        "device_choose": (
            "📦 <b>{title}</b>\n\n"
            "Выберите устройство, на котором будете пользоваться VPN:\n\n"
            "💻 <b>ПК</b> — выдаётся VLESS-подписка (Windows/macOS).\n"
            "📱 <b>Телефон</b> — выдаётся ключ для мобильного приложения."
        ),
        "device_pc": "💻 ПК / Компьютер",
        "device_mobile": "📱 Телефон",
        "pc_hint": (
            "\n\n💻 <b>Как подключить на ПК:</b>\n"
            "1. Установите <b>Happ</b> (или v2rayN / Hiddify / Nekoray)\n"
            "2. Скопируйте ссылку выше\n"
            "3. В приложении: <b>Добавить подписку</b> → вставьте ссылку\n"
            "4. Обновите и подключитесь"
        ),
    },
    "en": {
        "welcome": (
            "<b>VPN Personal Account</b>\n\n"
            "Subscribe via Stars, crypto, YooMoney or bank transfer — access sent after payment.\n\n"
            "📶 <b>Network:</b> stable connection, easy setup.\n"
            "🇷🇺 <b>Russia whitelists</b> included in every plan.\n"
            "💳 <b>Payment:</b> Telegram Stars, crypto, YooMoney or bank transfer.\n"
            "🎁 <b>Referral:</b> earn +{bonus} days for each friend's first payment — in «My Subscription».\n\n"
            "<blockquote>Keys and instructions after payment; help — «Support».</blockquote>\n\n"
            "<i>Use buttons below 👇</i>"
        ),
        "choose_lang": "Choose language:",
        "lang_set": "Language updated.",
        "sub_active": (
            "🔐 <b>Your Subscription</b>\n\n{access_block}📦 <b>Plan:</b> {title}\n"
            "<blockquote>⌛ Valid until:\n{expires}</blockquote>\n{lost_hint}"
        ),
        "sub_none": (
            "🔐 <b>Subscription</b>\n\n<blockquote>No active plan yet.\nSubscribe in «Buy VPN».</blockquote>"
        ),
        "my_key_none": "No access key yet. It will arrive after payment confirmation.",
        "my_key_label": "🔑 <b>Your access key:</b>\n\n<code>{key}</code>",
        "reminder_3d": "⏰ <b>VPN expires in ~3 days</b>\n\nRenew now to keep your access 👇",
        "reminder_1d": "🔴 <b>VPN expires within 24 hours!</b>\n\nRenew right now 👇",
        "reminder_expired": "❌ <b>VPN subscription expired.</b>\n\nSubscribe again in «Buy VPN» 👇",
        "buy_btn": "🛒 Buy VPN",
        "pay_stars": "⭐ Pay with Stars ({stars}⭐) — instant",
        "pay_yoomoney": "💳 Pay via YooMoney",
        "pay_manual": "🏦 Bank transfer (₽)",
        "pay_crypto": "💎 Crypto (USDT/TON/ETH)",
        "back_plans": "« Back to plans", "back_menu": "🏠 Main menu",
        "crypto_invoice_sent": (
            "💎 <b>Crypto invoice created</b>\n\n📦 Plan: <b>{title}</b>\n💰 Amount: <b>{amount} {asset}</b>\n\n"
            "<blockquote>Tap the button below to pay. Invoice valid for <b>1 hour</b>.\n"
            "Access activates automatically after payment.</blockquote>"
        ),
        "crypto_open_btn": "💳 Open invoice & pay",
        "crypto_no_token": "Crypto payment is temporarily unavailable.",
        "access_delivered": (
            "✅ <b>Payment confirmed!</b>\n\n📦 <b>Plan:</b> {title}\n"
            "<blockquote>⌛ Valid until: {expires}</blockquote>\n\n"
            "🔑 <b>Your access key:</b>\n<blockquote>{key}</blockquote>\n\n"
            "<i>Save your key. View later in «My Subscription».</i>"
        ),
        "stars_ok_no_stock": (
            "✅ Stars payment successful.\n📦 Plan: <b>{title}</b>. Subscription active.\n\n"
            "<i>Access key will be issued shortly. Contact support if you haven't received it.</i>"
        ),
        "lost_key_hint": "Your access key was sent after payment. Lost it? Contact support.\n",
        "hub_buy": "🛒 Buy VPN", "hub_sub": "🔐 My Subscription", "hub_orders": "📋 My Orders",
        "hub_faq": "❓ FAQ", "hub_support": "💬 Support", "hub_promo": "🎟 Promo Code",
        "hub_help": "💡 Help", "hub_about": "ℹ️ About", "hub_lang": "🌐 Language",
        "share_friend": "📩 Share with friend", "open_bot": "🔗 Open bot", "my_key_btn": "🔑 My Key",
    },
    "uk": {
        "welcome": (
            "<b>Особистий кабінет VPN</b>\n\n"
            "Оформіть підписку: Stars, крипта, ЮMoney або переказом — доступ надішлемо після оплати.\n\n"
            "📶 <b>Мережа:</b> стабільне з'єднання.\n"
            "🇷🇺 <b>Білі списки РФ</b> включені в будь-який тариф.\n"
            "💳 <b>Оплата:</b> Telegram Stars, крипта, ЮMoney або реквізити.\n"
            "🎁 <b>Друзям:</b> до +{bonus} дн. за першу оплату запрошеного — у «Моя підписка».\n\n"
            "<blockquote>Ключі та інструкції після оплати; допомога — «Підтримка».</blockquote>\n\n"
            "<i>Дії — кнопками нижче 👇</i>"
        ),
        "choose_lang": "Виберіть мову:", "lang_set": "Мову змінено.",
        "sub_active": (
            "🔐 <b>Ваша підписка</b>\n\n{access_block}📦 <b>Тариф:</b> {title}\n"
            "<blockquote>⌛ Діє до:\n{expires}</blockquote>\n{lost_hint}"
        ),
        "sub_none": (
            "🔐 <b>Підписка</b>\n\n<blockquote>Активного тарифу поки немає.\nОформіть у «Купити VPN».</blockquote>"
        ),
        "my_key_none": "Даних доступу ще немає. Вони надійдуть після підтвердження оплати.",
        "my_key_label": "🔑 <b>Ваш ключ доступу:</b>\n\n<code>{key}</code>",
        "reminder_3d": "⏰ <b>VPN закінчується через ~3 дні</b>\n\nПродовжіть заздалегідь 👇",
        "reminder_1d": "🔴 <b>VPN закінчується протягом доби!</b>\n\nПродовжіть зараз 👇",
        "reminder_expired": "❌ <b>Підписка VPN закінчилася.</b>\n\nОформіть нову у «Купити VPN» 👇",
        "buy_btn": "🛒 Купити VPN",
        "pay_stars": "⭐ Оплатити Stars ({stars}⭐) — авто",
        "pay_yoomoney": "💳 Оплатити через ЮMoney",
        "pay_manual": "🏦 Переказ за реквізитами (₽)",
        "pay_crypto": "💎 Крипта (USDT/TON/ETH)",
        "back_plans": "« До тарифів", "back_menu": "🏠 Головна",
        "crypto_invoice_sent": (
            "💎 <b>Рахунок на оплату криптою створено</b>\n\n📦 Тариф: <b>{title}</b>\n💰 Сума: <b>{amount} {asset}</b>\n\n"
            "<blockquote>Натисніть кнопку нижче. Рахунок дійсний <b>1 годину</b>.\n"
            "Після оплати доступ активується автоматично.</blockquote>"
        ),
        "crypto_open_btn": "💳 Відкрити рахунок і оплатити",
        "crypto_no_token": "Оплата криптою тимчасово недоступна.",
        "access_delivered": (
            "✅ <b>Оплату підтверджено!</b>\n\n📦 <b>Тариф:</b> {title}\n"
            "<blockquote>⌛ Діє до: {expires}</blockquote>\n\n"
            "🔑 <b>Ваші дані доступу:</b>\n<blockquote>{key}</blockquote>\n\n"
            "<i>Збережіть ключ. Переглянути пізніше — «Моя підписка».</i>"
        ),
        "stars_ok_no_stock": (
            "✅ Оплата Stars пройшла успішно.\n📦 Тариф: <b>{title}</b>. Підписка активна.\n\n"
            "<i>Ключ доступу буде видано найближчим часом. Напишіть у підтримку.</i>"
        ),
        "lost_key_hint": "Дані доступу ви отримували після оплати. Якщо загубили — напишіть у підтримку.\n",
        "hub_buy": "🛒 Купити VPN", "hub_sub": "🔐 Моя підписка", "hub_orders": "📋 Мої замовлення",
        "hub_faq": "❓ FAQ", "hub_support": "💬 Підтримка", "hub_promo": "🎟 Промокод",
        "hub_help": "💡 Допомога", "hub_about": "ℹ️ Про сервіс", "hub_lang": "🌐 Мова / Language",
        "share_friend": "📩 Поділитися з другом", "open_bot": "🔗 Відкрити бота", "my_key_btn": "🔑 Мій ключ",
    },
    "be": {
        "welcome": (
            "<b>Асабісты кабінет VPN</b>\n\n"
            "Афарміце падпіску: Stars, крыпта, ЮMoney або пераказам — доступ вышлем пасля аплаты.\n\n"
            "📶 <b>Сетка:</b> стабільнае злучэнне.\n"
            "🇷🇺 <b>Белыя спісы РФ</b> уключаны ў любы тарыф.\n"
            "💳 <b>Аплата:</b> Telegram Stars, крыпта, ЮMoney або рэквізіты.\n"
            "🎁 <b>Сябрам:</b> да +{bonus} дн. за першую аплату запрошанага — у «Мая падпіска».\n\n"
            "<blockquote>Ключы і інструкцыі пасля аплаты; дапамога — «Падтрымка».</blockquote>\n\n"
            "<i>Дзеянні — кнопкамі ніжэй 👇</i>"
        ),
        "choose_lang": "Выберыце мову:", "lang_set": "Мова зменена.",
        "sub_active": (
            "🔐 <b>Ваша падпіска</b>\n\n{access_block}📦 <b>Тарыф:</b> {title}\n"
            "<blockquote>⌛ Дзейнічае да:\n{expires}</blockquote>\n{lost_hint}"
        ),
        "sub_none": (
            "🔐 <b>Падпіска</b>\n\n<blockquote>Актыўнага тарыфу пакуль няма.\nАфарміце ў «Купіць VPN».</blockquote>"
        ),
        "my_key_none": "Даных доступу пакуль няма. Яны прыйдуць пасля пацверджання аплаты.",
        "my_key_label": "🔑 <b>Ваш ключ доступу:</b>\n\n<code>{key}</code>",
        "reminder_3d": "⏰ <b>VPN заканчваецца праз ~3 дні</b>\n\nПадоўжыце загадзя 👇",
        "reminder_1d": "🔴 <b>VPN заканчваецца на працягу сутак!</b>\n\nПадоўжыце зараз 👇",
        "reminder_expired": "❌ <b>Падпіска VPN скончылася.</b>\n\nАфарміце новую ў «Купіць VPN» 👇",
        "buy_btn": "🛒 Купіць VPN",
        "pay_stars": "⭐ Аплаціць Stars ({stars}⭐) — аўта",
        "pay_yoomoney": "💳 Аплаціць праз ЮMoney",
        "pay_manual": "🏦 Пераказ па рэквізітах (₽)",
        "pay_crypto": "💎 Крыпта (USDT/TON/ETH)",
        "back_plans": "« Да тарыфаў", "back_menu": "🏠 Галоўная",
        "crypto_invoice_sent": (
            "💎 <b>Рахунак на аплату крыптай створаны</b>\n\n📦 Тарыф: <b>{title}</b>\n💰 Сума: <b>{amount} {asset}</b>\n\n"
            "<blockquote>Націсніце кнопку ніжэй. Рахунак дзейнічае <b>1 гадзіну</b>.\n"
            "Пасля аплаты доступ актывуецца аўтаматычна.</blockquote>"
        ),
        "crypto_open_btn": "💳 Адкрыць рахунак і аплаціць",
        "crypto_no_token": "Аплата крыптай часова недаступная.",
        "access_delivered": (
            "✅ <b>Аплата пацверджана!</b>\n\n📦 <b>Тарыф:</b> {title}\n"
            "<blockquote>⌛ Дзейнічае да: {expires}</blockquote>\n\n"
            "🔑 <b>Вашы даныя доступу:</b>\n<blockquote>{key}</blockquote>\n\n"
            "<i>Захавайце ключ. Паглядзець пазней — «Мая падпіска».</i>"
        ),
        "stars_ok_no_stock": (
            "✅ Аплата Stars прайшла паспяхова.\n📦 Тарыф: <b>{title}</b>. Падпіска актыўная.\n\n"
            "<i>Ключ доступу будзе выданы ў бліжэйшы час. Напішыце ў падтрымку.</i>"
        ),
        "lost_key_hint": "Даныя доступу вы атрымлівалі пасля аплаты. Калі страцілі — напішыце ў падтрымку.\n",
        "hub_buy": "🛒 Купіць VPN", "hub_sub": "🔐 Мая падпіска", "hub_orders": "📋 Мае заказы",
        "hub_faq": "❓ FAQ", "hub_support": "💬 Падтрымка", "hub_promo": "🎟 Прамакод",
        "hub_help": "💡 Дапамога", "hub_about": "ℹ️ Пра сэрвіс", "hub_lang": "🌐 Мова / Language",
        "share_friend": "📩 Падзяліцца з сябрам", "open_bot": "🔗 Адкрыць бота", "my_key_btn": "🔑 Мой ключ",
    },
    "ce": {
        "welcome": (
            "<b>VPN кабинет</b>\n\n"
            "Подписка яккха: Stars, крипта, ЮMoney е ахча баккхар — чекхдаьлча кlохье йоху.\n\n"
            "📶 <b>Shet:</b> Tesdina юкъаметтигаш.\n"
            "🇷🇺 <b>Билый спискаш РФ</b> массо тарифехь ю.\n"
            "💳 <b>Ахча дала:</b> Telegram Stars, крипта, ЮMoney е банк.\n"
            "🎁 <b>Доттагlийн:</b> +{bonus} де хlума — «Сан подписка» чохь.\n\n"
            "<blockquote>Ключаш ахча баккхарх тlаьхьа. ГIо — «Поддержка».</blockquote>\n\n"
            "<i>Кнопкаш тIаде 👇</i>"
        ),
        "choose_lang": "Мотт харжа / Выберите язык:", "lang_set": "Мотт хийцина.",
        "sub_active": (
            "🔐 <b>Хьан подписка</b>\n\n{access_block}📦 <b>Тариф:</b> {title}\n"
            "<blockquote>⌛ Чекхдала хан:\n{expires}</blockquote>\n{lost_hint}"
        ),
        "sub_none": (
            "🔐 <b>Подписка</b>\n\n<blockquote>Тlехьа подписка яц.\n«VPN эца» чохь яккха.</blockquote>"
        ),
        "my_key_none": "Ключ доступа хlанз яц. Ахча баккхарх тlаьхьа схьадала.",
        "my_key_label": "🔑 <b>Хьан ключ доступа:</b>\n\n<code>{key}</code>",
        "reminder_3d": "⏰ <b>VPN ~3 де тlехьа чекхдала</b>\n\nХlинца карлаяккха 👇",
        "reminder_1d": "🔴 <b>VPN сарахь чекхдала!</b>\n\nХlинца карлаяккха 👇",
        "reminder_expired": "❌ <b>VPN подписка чекхделла.</b>\n\n«VPN эца» чохь кхин яккха 👇",
        "buy_btn": "🛒 VPN эца",
        "pay_stars": "⭐ Stars ({stars}⭐) — автомат",
        "pay_yoomoney": "💳 ЮMoney",
        "pay_manual": "🏦 Банк пераказ (₽)",
        "pay_crypto": "💎 Крипта (USDT/TON/ETH)",
        "back_plans": "« Тарифашка", "back_menu": "🏠 Коьрта",
        "crypto_invoice_sent": (
            "💎 <b>Крипта схьаяккха счёт хlоттийна</b>\n\n📦 Тариф: <b>{title}</b>\n💰 Ахча: <b>{amount} {asset}</b>\n\n"
            "<blockquote>Лаха йолу кнопка тlаде. Счёт <b>1 сахьт</b> берам ду.\n"
            "Ахча баккхарх тlаьхьа автомат кlохьа хуьлу.</blockquote>"
        ),
        "crypto_open_btn": "💳 Счёт схьаяха а, ахча дала а",
        "crypto_no_token": "Крипта ахча дала хlинца хила мегар дац.",
        "access_delivered": (
            "✅ <b>Ахча дала нийсделла!</b>\n\n📦 <b>Тариф:</b> {title}\n"
            "<blockquote>⌛ Чекхдала хан: {expires}</blockquote>\n\n"
            "🔑 <b>Хьан ключ доступа:</b>\n<blockquote>{key}</blockquote>\n\n"
            "<i>Ключ ларде. Тlаьхьа хьажа — «Сан подписка».</i>"
        ),
        "stars_ok_no_stock": (
            "✅ Stars ахча дала нийсделла.\n📦 Тариф: <b>{title}</b>. Подписка дIадолло.\n\n"
            "<i>Ключ доступа хlинца схьадала. Цахиллахь поддержкана йазде.</i>"
        ),
        "lost_key_hint": "Ключ доступа ахча баккхарх тlаьхьа схьадийлира. Юхаийцахь — поддержкана язде.\n",
        "hub_buy": "🛒 VPN эца", "hub_sub": "🔐 Сан подписка", "hub_orders": "📋 Сан заказаш",
        "hub_faq": "❓ FAQ", "hub_support": "💬 Поддержка", "hub_promo": "🎟 Промокод",
        "hub_help": "💡 ГIо", "hub_about": "ℹ️ Дуьйцур", "hub_lang": "🌐 Мотт / Язык",
        "share_friend": "📩 Доттагlчуьнга язде", "open_bot": "🔗 Бот схьаяха", "my_key_btn": "🔑 Сан ключ",
    },
}


def t(_key: str, _lang: str = "ru", **kwargs: object) -> str:
    # Параметры названы с подчёркиванием, чтобы шаблоны могли использовать
    # любые имена плейсхолдеров (включая {key}, {lang}) без коллизии.
    pool = TRANSLATIONS.get(_lang) or {}
    text = pool.get(_key) or TRANSLATIONS["ru"].get(_key, _key)
    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, ValueError):
            pass
    return text
