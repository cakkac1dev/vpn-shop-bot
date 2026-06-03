# 🛡️ VPN Shop Bot

A Telegram store bot that sells VPN subscriptions end-to-end: catalog, payments
(manual SBP + crypto), automatic VLESS config / subscription delivery, a referral
program, reminders, and a separate **admin bot** for managing orders and broadcasts.

> Personal project built with **aiogram 3**. Demonstrates a full async bot:
> FSM flows, SQLite persistence, payment integrations and an admin panel.

## ✨ Features

- 🛒 **Storefront** — tariff catalog with dynamic pricing
- 💳 **Payments** — manual (SBP / card) confirmation flow **+ crypto** via CryptoPay (`@CryptoBot`)
- 🔑 **Auto-delivery** — generates `vless://` links and subscription URLs from Xray configs
- 🎁 **Referral program** — bonus days for invited users
- ⏰ **Reminders & timeouts** — order expiry, subscription renewal nudges
- 🌐 **i18n** — multi-language strings
- 🛠️ **Admin bot** (separate process) — orders, manual confirmations, broadcasts
- 💾 **SQLite** via `aiosqlite` (fully async)

## 🧱 Tech stack

| Area | Tech |
|------|------|
| Framework | [aiogram 3](https://docs.aiogram.dev/) (async) |
| Storage | SQLite (`aiosqlite`) |
| Payments | CryptoPay API + manual flow |
| Config | `.env` via `python-dotenv` |
| HTTP | `aiohttp` |

## 🚀 Getting started

```bash
# 1. install dependencies
pip install -r requirements.txt

# 2. configure
cp .env.example .env
# then fill in your tokens (see below)

# 3. run BOTH bots (shop + admin) together
python run_all.py

# ...or run them separately
python bot.py          # customer-facing shop bot
python admin_bot.py    # admin bot
```

### Configuration (`.env`)

| Variable | What it is |
|----------|-----------|
| `BOT_TOKEN` | Shop bot token from [@BotFather](https://t.me/BotFather) |
| `ADMIN_BOT_TOKEN` | Admin bot token from @BotFather |
| `ADMIN_IDS` | Comma-separated Telegram IDs with admin rights |
| `PAYMENT_DETAILS` | Manual payment info shown to buyers |
| `SUPPORT_USERNAME` | Support contact |
| `CRYPTO_BOT_TOKEN` | CryptoPay app token (`@CryptoBot` → `/pay` → Create App) |
| `CRYPTO_ASSET` / `CRYPTO_RUB_RATE` | Crypto asset and RUB conversion rate |
| `REFERRAL_BONUS_DAYS` | Bonus days per referral |

All values are placeholders in `.env.example` — **never commit your real `.env`**.

## 📁 Project layout

```
vpn-shop-bot/
├── run_all.py          # launches shop + admin bots together
├── bot.py              # customer-facing shop bot entrypoint
├── admin_bot.py        # admin bot entrypoint
├── config.py           # loads settings from .env
├── database.py         # async SQLite layer
├── pricing.py          # tariff pricing
├── crypto_checker.py   # CryptoPay polling/verification
├── order_timeouts.py   # order expiry handling
├── reminders.py        # renewal reminders
├── handlers/           # user flows (payments, support, faq)
├── admin_app/          # admin bot routers, states, keyboards
└── utils/              # vless_tools, subscription, i18n, notify, branding
```

## ⚖️ Disclaimer

Educational / personal project. Provided as-is; comply with the laws and the
Telegram / payment-provider terms in your jurisdiction.
