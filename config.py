import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

_ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(_ENV_PATH)


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _welcome_banner_path() -> Path | None:
    raw = os.getenv("WELCOME_BANNER_PATH", "").strip()
    if not raw:
        return None
    return Path(raw).expanduser()


@dataclass(frozen=True)
class Settings:
    """Общие настройки для бота магазина и админ-бота (один .env)."""

    bot_token: str
    admin_bot_token: str | None
    admin_bot_username: str | None
    admin_ids: frozenset[int]
    payment_details: str
    support_username: str
    referral_bonus_days: int
    manual_order_timeout_hours: int
    broadcast_batch: int
    broadcast_pause_ms: int
    welcome_banner_path: Path | None
    crypto_bot_token: str | None
    crypto_asset: str


def load_settings() -> Settings:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Укажите BOT_TOKEN в файле .env")

    admin_tok = os.getenv("ADMIN_BOT_TOKEN", "").strip() or None
    admin_bot_username = os.getenv("ADMIN_BOT_USERNAME", "").strip().lstrip("@") or None

    raw_admins = os.getenv("ADMIN_IDS", "")
    admin_ids: set[int] = set()
    for part in raw_admins.replace(" ", "").split(","):
        if part.isdigit():
            admin_ids.add(int(part))

    payment = os.getenv("PAYMENT_DETAILS", "Оплата: свяжитесь с администратором.").strip()
    support = os.getenv("SUPPORT_USERNAME", "").strip().lstrip("@")

    return Settings(
        bot_token=token,
        admin_bot_token=admin_tok,
        admin_bot_username=admin_bot_username,
        admin_ids=frozenset(admin_ids),
        payment_details=payment,
        support_username=support,
        referral_bonus_days=_int("REFERRAL_BONUS_DAYS", 7),
        manual_order_timeout_hours=_int("MANUAL_ORDER_TIMEOUT_HOURS", 48),
        broadcast_batch=_int("BROADCAST_BATCH", 25),
        broadcast_pause_ms=_int("BROADCAST_PAUSE_MS", 60),
        welcome_banner_path=_welcome_banner_path(),
        crypto_bot_token=os.getenv("CRYPTO_BOT_TOKEN", "").strip() or None,
        crypto_asset=os.getenv("CRYPTO_ASSET", "USDT").strip() or "USDT",
    )


def load_admin_bot_settings() -> Settings:
    """Настройки для процесса админ-бота: токен из ADMIN_BOT_TOKEN."""
    admin_tok = os.getenv("ADMIN_BOT_TOKEN", "").strip()
    if not admin_tok:
        raise RuntimeError("Для админ-бота укажите ADMIN_BOT_TOKEN в .env")

    admin_bot_username = os.getenv("ADMIN_BOT_USERNAME", "").strip().lstrip("@") or None

    raw_admins = os.getenv("ADMIN_IDS", "")
    admin_ids: set[int] = set()
    for part in raw_admins.replace(" ", "").split(","):
        if part.isdigit():
            admin_ids.add(int(part))
    if not admin_ids:
        raise RuntimeError("Укажите ADMIN_IDS в .env")

    payment = os.getenv("PAYMENT_DETAILS", "Оплата: свяжитесь с администратором.").strip()
    support = os.getenv("SUPPORT_USERNAME", "").strip().lstrip("@")

    return Settings(
        bot_token=admin_tok,
        admin_bot_token=admin_tok,
        admin_bot_username=admin_bot_username,
        admin_ids=frozenset(admin_ids),
        payment_details=payment,
        support_username=support,
        referral_bonus_days=_int("REFERRAL_BONUS_DAYS", 7),
        manual_order_timeout_hours=_int("MANUAL_ORDER_TIMEOUT_HOURS", 48),
        broadcast_batch=_int("BROADCAST_BATCH", 25),
        broadcast_pause_ms=_int("BROADCAST_PAUSE_MS", 60),
        welcome_banner_path=_welcome_banner_path(),
        crypto_bot_token=os.getenv("CRYPTO_BOT_TOKEN", "").strip() or None,
        crypto_asset=os.getenv("CRYPTO_ASSET", "USDT").strip() or "USDT",
    )


PLANS = {
    "1m": {"title": "1 месяц", "price_rub": 199},
    "3m": {"title": "3 месяца", "price_rub": 499},
    "12m": {"title": "12 месяцев", "price_rub": 1499},
}

PLAN_STARS = {
    "1m": 150,
    "3m": 400,
    "12m": 1200,
}

# Сборы ЮMoney по тарифу (страница оплаты на yoomoney.ru).
YOOMONEY_FUNDRAISE_URLS: dict[str, str] = {
    "1m": "https://yoomoney.ru/fundraise/1HNMN664PVB.260513",
    "3m": "https://yoomoney.ru/fundraise/1HNMPDT64UU.260513",
    "12m": "https://yoomoney.ru/fundraise/1HNMQ0EM0QJ.260513",
}


def yoomoney_fundraise_url(plan_code: str) -> str | None:
    return YOOMONEY_FUNDRAISE_URLS.get(plan_code)
