"""Оплата через CryptoPay (t.me/CryptoBot). REST API, без вебхука."""
from __future__ import annotations

import asyncio
import json
import logging
import urllib.error
import urllib.request
from typing import Any

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from config import PLANS, Settings
from database import Database
from pricing import apply_promo_rub
from utils.i18n import t

logger = logging.getLogger(__name__)
router = Router(name="payment_crypto")

_CRYPTO_API = "https://pay.crypt.bot/api"

_HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
}


def _api_call(token: str, method: str, params: dict[str, Any]) -> dict[str, Any]:
    url = f"{_CRYPTO_API}/{method}"
    data = json.dumps(params).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={**_HEADERS, "Crypto-Pay-API-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        logger.error("CryptoPay HTTP %s %s: %s", e.code, method, body)
        raise


async def _api_async(token: str, method: str, params: dict[str, Any]) -> dict[str, Any]:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, lambda: _api_call(token, method, params))


async def create_invoice(
    token: str,
    asset: str,
    amount: float,
    description: str,
    payload: str,
) -> dict[str, Any] | None:
    try:
        result = await _api_async(token, "createInvoice", {
            "asset": asset,
            "amount": str(round(amount, 2)),
            "description": description[:1024],
            "payload": payload[:128],
            "expires_in": 3600,
        })
        if result.get("ok"):
            return result["result"]
        logger.error("CryptoPay createInvoice not ok: %s", result)
    except Exception:
        logger.exception("CryptoPay createInvoice failed")
    return None


async def get_invoices(token: str, invoice_ids: list[str]) -> list[dict[str, Any]]:
    if not invoice_ids:
        return []
    try:
        result = await _api_async(token, "getInvoices", {
            "invoice_ids": ",".join(invoice_ids),
        })
        if result.get("ok"):
            return result["result"].get("items", [])
        logger.error("CryptoPay getInvoices not ok: %s", result)
    except Exception:
        logger.exception("CryptoPay getInvoices failed")
    return []


def _rub_to_usd(rub: int, rate: float) -> float:
    return round(rub / rate, 2)


@router.callback_query(F.data.startswith("pay:crypto:"))
async def pay_crypto_start(
    cq: CallbackQuery,
    db: Database,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if cq.from_user is None or cq.message is None:
        await cq.answer()
        return

    if not settings.crypto_bot_token:
        await cq.answer(t("crypto_no_token", lang), show_alert=True)
        return

    plan_code = cq.data.split(":", 2)[2]
    if plan_code not in PLANS:
        await cq.answer("Тариф недоступен", show_alert=True)
        return

    meta = PLANS[plan_code]
    base = await db.get_plan_price_rub(plan_code)

    pend = await db.get_pending_promo_code(cq.from_user.id)
    promo_row = await db.get_promo(pend) if pend else None
    if pend and (not promo_row or not await db.is_promo_valid_now(promo_row)):
        await db.clear_pending_promo(cq.from_user.id)
        promo_row = None
        pend = None

    final_rub, discount = apply_promo_rub(base, promo_row)
    promo_code = str(promo_row["code"]) if promo_row and pend else None

    import os
    rate = float(os.getenv("CRYPTO_RUB_RATE", "90"))
    amount_usd = _rub_to_usd(final_rub, rate)
    if amount_usd < 0.01:
        amount_usd = 0.01

    description = f"VPN {meta['title']}"
    payload = f"crypto|{plan_code}|{cq.from_user.id}"

    await cq.answer("Создаём счёт…")

    invoice = await create_invoice(
        settings.crypto_bot_token,
        settings.crypto_asset,
        amount_usd,
        description,
        payload,
    )
    if not invoice:
        await cq.message.answer(
            "⚠️ Не удалось создать счёт CryptoPay. Попробуйте позже или выберите другой способ оплаты."
        )
        return

    invoice_id = str(invoice["invoice_id"])
    pay_url = str(invoice["pay_url"])

    oid = await db.create_crypto_order(
        cq.from_user.id,
        plan_code,
        final_rub,
        invoice_id,
        promo_code=promo_code,
        discount_rub=discount,
    )
    if promo_code:
        await db.clear_pending_promo(cq.from_user.id)

    text = t(
        "crypto_invoice_sent", lang,
        title=meta["title"],
        amount=amount_usd,
        asset=settings.crypto_asset,
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("crypto_open_btn", lang), url=pay_url)],
        [InlineKeyboardButton(text=t("back_plans", lang), callback_data="shop:plans")],
    ])
    await cq.message.answer(text, parse_mode="HTML", reply_markup=kb)
    logger.info("Crypto order #%s invoice=%s user=%s plan=%s amount=%.2f%s",
                oid, invoice_id, cq.from_user.id, plan_code, amount_usd, settings.crypto_asset)
