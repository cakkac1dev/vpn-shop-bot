from __future__ import annotations

import math
from typing import Any

from config import PLANS, PLAN_STARS


def plan_price_rub(plan_code: str) -> int:
    """Синхронный fallback из config (предпочтительно get_plan_price_rub в БД)."""
    return int(PLANS[plan_code]["price_rub"])


def plan_stars_base(plan_code: str) -> int:
    """Синхронный fallback из config (предпочтительно get_plan_stars в БД)."""
    return int(PLAN_STARS[plan_code])


async def stars_invoice_amount_db(db: Any, plan_code: str, promo: Any | None) -> int:
    base = await db.get_plan_stars(plan_code)
    return apply_promo_stars(base, promo)


def apply_promo_rub(base_rub: int, promo: Any | None) -> tuple[int, int]:
    """Возвращает (итоговая_цена_руб, скидка_руб)."""
    if not promo:
        return base_rub, 0
    d_rub = int(promo["discount_rub"] or 0)
    d_pct = int(promo["discount_percent"] or 0)
    off = d_rub
    if d_pct > 0:
        off += int(math.floor(base_rub * d_pct / 100))
    off = min(off, base_rub)
    return max(0, base_rub - off), off


def apply_promo_stars(base_stars: int, promo: Any | None) -> int:
    if not promo:
        return base_stars
    d_pct = int(promo["discount_percent"] or 0)
    d_flat = int(promo["discount_rub"] or 0)
    off = 0
    if d_pct > 0:
        off += int(math.floor(base_stars * d_pct / 100))
    if d_flat > 0:
        off += d_flat
    off = min(off, base_stars - 1)
    return max(1, base_stars - off)


def stars_invoice_amount(plan_code: str, promo: Any | None) -> int:
    base = plan_stars_base(plan_code)
    return apply_promo_stars(base, promo)
