from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import aiosqlite

DB_PATH = Path(__file__).resolve().parent / "data" / "bot.db"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    created_at TEXT NOT NULL,
    is_blocked INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    plan_code TEXT NOT NULL,
    price_rub INTEGER NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    paid_at TEXT,
    vpn_payload TEXT,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS subscriptions (
    user_id INTEGER PRIMARY KEY,
    plan_code TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    reminder_3d INTEGER NOT NULL DEFAULT 0,
    reminder_1d INTEGER NOT NULL DEFAULT 0,
    reminder_expired INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);

CREATE TABLE IF NOT EXISTS promos (
    code TEXT PRIMARY KEY COLLATE NOCASE,
    discount_percent INTEGER NOT NULL DEFAULT 0,
    discount_rub INTEGER NOT NULL DEFAULT 0,
    max_uses INTEGER NOT NULL DEFAULT 999999,
    used_count INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tickets_user ON tickets(user_id);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);

CREATE TABLE IF NOT EXISTS admin_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_user_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_admin_logs_created ON admin_logs(created_at DESC);

CREATE TABLE IF NOT EXISTS plan_prices (
    plan_code TEXT PRIMARY KEY,
    price_rub INTEGER NOT NULL,
    stars INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stock (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_code TEXT NOT NULL,
    item TEXT NOT NULL,
    is_used INTEGER NOT NULL DEFAULT 0,
    order_id INTEGER,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_stock_plan ON stock(plan_code, is_used);

CREATE TABLE IF NOT EXISTS server_pool (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vless_link TEXT NOT NULL,
    remark TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
"""

MIGRATIONS = [
    "ALTER TABLE users ADD COLUMN referrer_id INTEGER",
    "ALTER TABLE users ADD COLUMN pending_promo TEXT",
    "ALTER TABLE users ADD COLUMN referral_done INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE users ADD COLUMN language TEXT NOT NULL DEFAULT 'ru'",
    "ALTER TABLE users ADD COLUMN pending_device TEXT",
    "ALTER TABLE stock ADD COLUMN device TEXT NOT NULL DEFAULT 'mobile'",
    "ALTER TABLE orders ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'manual'",
    "ALTER TABLE orders ADD COLUMN promo_code TEXT",
    "ALTER TABLE orders ADD COLUMN discount_rub INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE orders ADD COLUMN crypto_invoice_id TEXT",
    "ALTER TABLE subscriptions ADD COLUMN reminder_3d INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE subscriptions ADD COLUMN reminder_1d INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE subscriptions ADD COLUMN reminder_expired INTEGER NOT NULL DEFAULT 0",
]


PLAN_MONTHS: dict[str, int] = {"1m": 1, "3m": 3, "12m": 12}


class Database:
    def __init__(self, path: Path = DB_PATH) -> None:
        self._path = path
        self._lock = asyncio.Lock()

    async def connect(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self._path)
        self._db.row_factory = aiosqlite.Row
        await self._db.executescript(SCHEMA)
        await self._migrate()
        await self._seed_plan_prices()
        await self._db.commit()

    async def _migrate(self) -> None:
        for stmt in MIGRATIONS:
            try:
                await self._db.execute(stmt)
            except aiosqlite.OperationalError:
                pass

    async def _seed_plan_prices(self) -> None:
        from config import PLANS, PLAN_STARS

        now = _utcnow().isoformat()
        async with self._lock:
            for code, meta in PLANS.items():
                await self._db.execute(
                    """
                    INSERT OR IGNORE INTO plan_prices (plan_code, price_rub, stars, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (code, int(meta["price_rub"]), int(PLAN_STARS[code]), now),
                )
            await self._db.commit()

    async def get_plan_price_rub(self, plan_code: str) -> int:
        from config import PLANS

        if plan_code not in PLANS:
            raise KeyError(plan_code)
        fallback = int(PLANS[plan_code]["price_rub"])
        async with self._lock:
            cur = await self._db.execute(
                "SELECT price_rub FROM plan_prices WHERE plan_code = ?",
                (plan_code,),
            )
            row = await cur.fetchone()
        return int(row["price_rub"]) if row else fallback

    async def get_plan_stars(self, plan_code: str) -> int:
        from config import PLAN_STARS, PLANS

        if plan_code not in PLANS:
            raise KeyError(plan_code)
        fallback = int(PLAN_STARS[plan_code])
        async with self._lock:
            cur = await self._db.execute(
                "SELECT stars FROM plan_prices WHERE plan_code = ?",
                (plan_code,),
            )
            row = await cur.fetchone()
        return int(row["stars"]) if row else fallback

    async def set_plan_price_stars(self, plan_code: str, price_rub: int, stars: int) -> None:
        from config import PLANS

        if plan_code not in PLANS:
            raise ValueError("unknown plan")
        now = _utcnow().isoformat()
        async with self._lock:
            await self._db.execute(
                """
                INSERT INTO plan_prices (plan_code, price_rub, stars, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(plan_code) DO UPDATE SET
                    price_rub = excluded.price_rub,
                    stars = excluded.stars,
                    updated_at = excluded.updated_at
                """,
                (plan_code, price_rub, stars, now),
            )
            await self._db.commit()

    async def list_pending_manual_orders_created_before(self, before_iso: str) -> list[aiosqlite.Row]:
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT * FROM orders
                WHERE status = 'pending'
                  AND COALESCE(payment_method, 'manual') IN ('manual', 'yoomoney')
                  AND created_at < ?
                """,
                (before_iso,),
            )
            return await cur.fetchall()

    async def close(self) -> None:
        await self._db.close()

    async def upsert_user(self, user_id: int, username: str | None, first_name: str | None) -> None:
        now = _utcnow().isoformat()
        async with self._lock:
            await self._db.execute(
                """
                INSERT INTO users (user_id, username, first_name, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    first_name = excluded.first_name
                """,
                (user_id, username, first_name, now),
            )
            await self._db.commit()

    async def try_set_referrer(self, user_id: int, referrer_id: int) -> None:
        if referrer_id == user_id:
            return
        async with self._lock:
            cur = await self._db.execute(
                "SELECT user_id FROM users WHERE user_id = ?",
                (referrer_id,),
            )
            if not await cur.fetchone():
                return
            await self._db.execute(
                """
                UPDATE users SET referrer_id = ?
                WHERE user_id = ? AND (referrer_id IS NULL OR referrer_id = 0)
                """,
                (referrer_id, user_id),
            )
            await self._db.commit()

    async def set_pending_promo(self, user_id: int, code: str | None) -> None:
        async with self._lock:
            await self._db.execute(
                "UPDATE users SET pending_promo = ? WHERE user_id = ?",
                (code, user_id),
            )
            await self._db.commit()

    async def set_pending_device(self, user_id: int, device: str | None) -> None:
        async with self._lock:
            await self._db.execute(
                "UPDATE users SET pending_device = ? WHERE user_id = ?",
                (device, user_id),
            )
            await self._db.commit()

    async def get_pending_device(self, user_id: int) -> str:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT pending_device FROM users WHERE user_id = ?", (user_id,)
            )
            row = await cur.fetchone()
        if not row or not row["pending_device"]:
            return "mobile"
        return str(row["pending_device"])

    async def get_pending_promo_code(self, user_id: int) -> str | None:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT pending_promo FROM users WHERE user_id = ?",
                (user_id,),
            )
            row = await cur.fetchone()
        if not row or row["pending_promo"] is None:
            return None
        return str(row["pending_promo"])

    async def clear_pending_promo(self, user_id: int) -> None:
        await self.set_pending_promo(user_id, None)

    async def is_blocked(self, user_id: int) -> bool:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT is_blocked FROM users WHERE user_id = ?",
                (user_id,),
            )
            row = await cur.fetchone()
        return bool(row and row["is_blocked"])

    async def set_blocked(self, user_id: int, blocked: bool) -> bool:
        now = _utcnow().isoformat()
        async with self._lock:
            await self._db.execute(
                """
                INSERT OR IGNORE INTO users (user_id, username, first_name, created_at, is_blocked)
                VALUES (?, NULL, NULL, ?, 0)
                """,
                (user_id, now),
            )
            await self._db.execute(
                "UPDATE users SET is_blocked = ? WHERE user_id = ?",
                (1 if blocked else 0, user_id),
            )
            await self._db.commit()
        return True

    async def user_count(self) -> int:
        async with self._lock:
            cur = await self._db.execute("SELECT COUNT(*) AS c FROM users")
            row = await cur.fetchone()
        return int(row["c"]) if row else 0

    async def order_stats(self) -> dict[str, int]:
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT status, COUNT(*) AS c
                FROM orders
                GROUP BY status
                """
            )
            rows = await cur.fetchall()
        out: dict[str, int] = {}
        for r in rows:
            out[str(r["status"])] = int(r["c"])
        return out

    async def list_users(self, limit: int = 30, offset: int = 0) -> list[aiosqlite.Row]:
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT user_id, username, first_name, created_at, is_blocked
                FROM users
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            )
            return await cur.fetchall()

    async def get_promo(self, code: str) -> aiosqlite.Row | None:
        if not code:
            return None
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT * FROM promos
                WHERE lower(code) = lower(?) AND active = 1
                """,
                (code.strip(),),
            )
            return await cur.fetchone()

    async def is_promo_valid_now(self, promo: aiosqlite.Row) -> bool:
        if int(promo["active"]) != 1:
            return False
        if int(promo["used_count"]) >= int(promo["max_uses"]):
            return False
        exp = promo["expires_at"]
        if exp:
            try:
                if _utcnow() > datetime.fromisoformat(str(exp)):
                    return False
            except ValueError:
                return False
        return True

    async def add_promo(
        self,
        code: str,
        discount_percent: int,
        discount_rub: int,
        max_uses: int,
        expires_at: str | None,
    ) -> None:
        async with self._lock:
            await self._db.execute(
                """
                INSERT INTO promos (code, discount_percent, discount_rub, max_uses, used_count, expires_at, active)
                VALUES (?, ?, ?, ?, 0, ?, 1)
                ON CONFLICT(code) DO UPDATE SET
                    discount_percent = excluded.discount_percent,
                    discount_rub = excluded.discount_rub,
                    max_uses = excluded.max_uses,
                    expires_at = excluded.expires_at,
                    active = 1
                """,
                (code.strip(), discount_percent, discount_rub, max_uses, expires_at),
            )
            await self._db.commit()

    async def list_promos(self, limit: int = 20) -> list[aiosqlite.Row]:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT * FROM promos ORDER BY code ASC LIMIT ?",
                (limit,),
            )
            return await cur.fetchall()

    async def delete_promo(self, code: str) -> bool:
        c = code.strip()
        if not c:
            return False
        async with self._lock:
            await self._db.execute(
                "UPDATE users SET pending_promo = NULL WHERE lower(pending_promo) = lower(?)",
                (c,),
            )
            cur = await self._db.execute(
                "DELETE FROM promos WHERE lower(code) = lower(?)",
                (c,),
            )
            await self._db.commit()
        return cur.rowcount > 0

    async def resolve_target_user_id(self, raw: str) -> tuple[int | None, str]:
        s = raw.strip()
        if not s:
            return None, "Пустой идентификатор пользователя."
        if s.isdigit():
            uid = int(s)
            row = await self.get_user_row(uid)
            if row:
                return uid, ""
            return None, f"user_id {uid} нет в базе (пользователь не писал боту магазина)."
        name = s.lstrip("@").strip()
        if not name:
            return None, "Некорректный username."
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT user_id FROM users
                WHERE username IS NOT NULL AND lower(username) = lower(?)
                LIMIT 2
                """,
                (name,),
            )
            rows = await cur.fetchall()
        if not rows:
            return None, f"Пользователь @{name} не найден. Нужен хотя бы один /start в боте магазина."
        if len(rows) > 1:
            return None, "Несколько записей с таким username — уточните по user_id."
        return int(rows[0]["user_id"]), ""

    async def admin_clear_subscription(self, user_id: int) -> bool:
        async with self._lock:
            cur = await self._db.execute("DELETE FROM subscriptions WHERE user_id = ?", (user_id,))
            await self._db.commit()
        return cur.rowcount > 0

    async def admin_stack_subscription_plan(self, user_id: int, plan_code: str) -> None:
        from config import PLANS

        if plan_code not in PLANS:
            raise ValueError("unknown plan")
        months = int(PLAN_MONTHS.get(plan_code, 1))
        paid_at = _utcnow().isoformat()
        async with self._lock:
            now_iso = _utcnow().isoformat()
            await self._db.execute(
                """
                INSERT OR IGNORE INTO users (user_id, username, first_name, created_at, is_blocked)
                VALUES (?, NULL, NULL, ?, 0)
                """,
                (user_id, now_iso),
            )
            await self._extend_subscription_months(user_id, plan_code, months, paid_at)
            await self._db.commit()

    async def create_order(
        self,
        user_id: int,
        plan_code: str,
        price_rub: int,
        *,
        payment_method: str = "manual",
        promo_code: str | None = None,
        discount_rub: int = 0,
    ) -> int:
        now = _utcnow().isoformat()
        async with self._lock:
            cur = await self._db.execute(
                """
                INSERT INTO orders (
                    user_id, plan_code, price_rub, status, created_at,
                    payment_method, promo_code, discount_rub
                )
                VALUES (?, ?, ?, 'pending', ?, ?, ?, ?)
                """,
                (user_id, plan_code, price_rub, now, payment_method, promo_code, discount_rub),
            )
            await self._db.commit()
            return int(cur.lastrowid)

    async def get_order(self, order_id: int) -> aiosqlite.Row | None:
        async with self._lock:
            cur = await self._db.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
            return await cur.fetchone()

    async def list_pending_orders(self, limit: int = 20) -> list[aiosqlite.Row]:
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT * FROM orders
                WHERE status = 'pending'
                ORDER BY created_at ASC
                LIMIT ?
                """,
                (limit,),
            )
            return await cur.fetchall()

    async def _extend_subscription_months(
        self,
        user_id: int,
        plan_code: str,
        plan_months: int,
        paid_at_iso: str,
    ) -> None:
        cur_sub = await self._db.execute(
            "SELECT expires_at FROM subscriptions WHERE user_id = ?",
            (user_id,),
        )
        sub_row = await cur_sub.fetchone()
        now = _utcnow()
        if sub_row:
            old_exp = datetime.fromisoformat(str(sub_row["expires_at"]))
            base = old_exp if old_exp > now else now
        else:
            base = now
        expires = base + timedelta(days=30 * plan_months)
        await self._db.execute(
            """
            INSERT INTO subscriptions (
                user_id, plan_code, expires_at, updated_at,
                reminder_3d, reminder_1d, reminder_expired
            )
            VALUES (?, ?, ?, ?, 0, 0, 0)
            ON CONFLICT(user_id) DO UPDATE SET
                plan_code = excluded.plan_code,
                expires_at = excluded.expires_at,
                updated_at = excluded.updated_at,
                reminder_3d = 0,
                reminder_1d = 0,
                reminder_expired = 0
            """,
            (user_id, plan_code, expires.isoformat(), paid_at_iso),
        )

    async def extend_subscription_days(self, user_id: int, extra_days: int) -> None:
        if extra_days <= 0:
            return
        paid_at = _utcnow().isoformat()
        async with self._lock:
            cur = await self._db.execute(
                "SELECT * FROM subscriptions WHERE user_id = ?",
                (user_id,),
            )
            row = await cur.fetchone()
            now = _utcnow()
            if row:
                old_exp = datetime.fromisoformat(str(row["expires_at"]))
                base = old_exp if old_exp > now else now
            else:
                base = now
            new_exp = base + timedelta(days=extra_days)
            await self._db.execute(
                """
                INSERT INTO subscriptions (
                    user_id, plan_code, expires_at, updated_at,
                    reminder_3d, reminder_1d, reminder_expired
                )
                VALUES (?, 'bonus', ?, ?, 0, 0, 0)
                ON CONFLICT(user_id) DO UPDATE SET
                    expires_at = excluded.expires_at,
                    updated_at = excluded.updated_at
                """,
                (user_id, new_exp.isoformat(), paid_at),
            )
            await self._db.commit()

    async def _increment_promo_use(self, promo_code: str | None) -> None:
        if not promo_code:
            return
        await self._db.execute(
            """
            UPDATE promos
            SET used_count = used_count + 1
            WHERE lower(code) = lower(?)
              AND used_count < max_uses
            """,
            (promo_code.strip(),),
        )

    async def _referral_reward_if_eligible(self, buyer_id: int, bonus_days: int) -> None:
        if bonus_days <= 0:
            return
        paid_at = _utcnow().isoformat()
        async with self._lock:
            cur = await self._db.execute(
                "SELECT referrer_id, referral_done FROM users WHERE user_id = ?",
                (buyer_id,),
            )
            row = await cur.fetchone()
            if not row or int(row["referral_done"]):
                return
            ref = row["referrer_id"]
            if ref is None or int(ref) <= 0:
                return
            rid = int(ref)
            await self._db.execute(
                "UPDATE users SET referral_done = 1 WHERE user_id = ?",
                (buyer_id,),
            )
            cur2 = await self._db.execute(
                "SELECT * FROM subscriptions WHERE user_id = ?",
                (rid,),
            )
            srow = await cur2.fetchone()
            now = _utcnow()
            if srow:
                old_exp = datetime.fromisoformat(str(srow["expires_at"]))
                base = old_exp if old_exp > now else now
            else:
                base = now
            new_exp = base + timedelta(days=bonus_days)
            await self._db.execute(
                """
                INSERT INTO subscriptions (
                    user_id, plan_code, expires_at, updated_at,
                    reminder_3d, reminder_1d, reminder_expired
                )
                VALUES (?, 'bonus', ?, ?, 0, 0, 0)
                ON CONFLICT(user_id) DO UPDATE SET
                    expires_at = excluded.expires_at,
                    updated_at = excluded.updated_at
                """,
                (rid, new_exp.isoformat(), paid_at),
            )
            await self._db.commit()

    async def mark_order_paid(
        self,
        order_id: int,
        vpn_payload: str,
        plan_months: int,
        *,
        referral_bonus_days: int = 0,
    ) -> aiosqlite.Row | None:
        paid_at = _utcnow().isoformat()
        async with self._lock:
            cur = await self._db.execute(
                "SELECT * FROM orders WHERE id = ? AND status = 'pending'",
                (order_id,),
            )
            order = await cur.fetchone()
            if not order:
                return None

            await self._db.execute(
                """
                UPDATE orders
                SET status = 'paid', paid_at = ?, vpn_payload = ?
                WHERE id = ?
                """,
                (paid_at, vpn_payload, order_id),
            )

            user_id = int(order["user_id"])
            plan_code = str(order["plan_code"])
            await self._db.execute(
                """
                INSERT OR IGNORE INTO users (user_id, username, first_name, created_at, is_blocked)
                VALUES (?, NULL, NULL, ?, 0)
                """,
                (user_id, paid_at),
            )
            await self._extend_subscription_months(user_id, plan_code, plan_months, paid_at)

            promo_code = order["promo_code"] if "promo_code" in order.keys() else None
            await self._increment_promo_use(str(promo_code) if promo_code else None)

            await self._db.commit()

            cur2 = await self._db.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
            out = await cur2.fetchone()

        await self._referral_reward_if_eligible(user_id, referral_bonus_days)
        return out

    async def insert_paid_stars_order(
        self,
        user_id: int,
        plan_code: str,
        price_rub: int,
        vpn_payload: str,
        *,
        promo_code: str | None,
        discount_rub: int,
        stars_paid: int,
        referral_bonus_days: int,
    ) -> int:
        paid_at = _utcnow().isoformat()
        months = PLAN_MONTHS.get(plan_code, 1)
        note = f"Stars:{stars_paid}\n{vpn_payload}"
        async with self._lock:
            cur = await self._db.execute(
                """
                INSERT INTO orders (
                    user_id, plan_code, price_rub, status, created_at,
                    paid_at, vpn_payload, payment_method, promo_code, discount_rub
                )
                VALUES (?, ?, ?, 'paid', ?, ?, ?, 'stars', ?, ?)
                """,
                (user_id, plan_code, price_rub, paid_at, paid_at, note, promo_code, discount_rub),
            )
            oid = int(cur.lastrowid)
            await self._extend_subscription_months(user_id, plan_code, months, paid_at)
            await self._increment_promo_use(promo_code)
            await self._db.commit()

        await self._referral_reward_if_eligible(user_id, referral_bonus_days)
        return oid

    async def cancel_order(self, order_id: int) -> bool:
        async with self._lock:
            cur = await self._db.execute(
                "UPDATE orders SET status = 'cancelled' WHERE id = ? AND status = 'pending'",
                (order_id,),
            )
            await self._db.commit()
        return cur.rowcount > 0

    async def get_subscription(self, user_id: int) -> aiosqlite.Row | None:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT * FROM subscriptions WHERE user_id = ?",
                (user_id,),
            )
            return await cur.fetchone()

    async def get_latest_paid_access(self, user_id: int) -> aiosqlite.Row | None:
        """Последний оплаченный заказ с данными доступа (vpn_payload)."""
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT * FROM orders
                WHERE user_id = ?
                  AND status = 'paid'
                  AND vpn_payload IS NOT NULL
                  AND trim(vpn_payload) != ''
                ORDER BY COALESCE(paid_at, created_at) DESC, id DESC
                LIMIT 1
                """,
                (user_id,),
            )
            return await cur.fetchone()

    async def user_orders(self, user_id: int, limit: int = 10) -> list[aiosqlite.Row]:
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT * FROM orders
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (user_id, limit),
            )
            return await cur.fetchall()

    async def create_ticket(self, user_id: int, body: str) -> int:
        now = _utcnow().isoformat()
        async with self._lock:
            cur = await self._db.execute(
                """
                INSERT INTO tickets (user_id, body, status, created_at, updated_at)
                VALUES (?, ?, 'open', ?, ?)
                """,
                (user_id, body, now, now),
            )
            await self._db.commit()
            return int(cur.lastrowid)

    async def get_ticket(self, ticket_id: int) -> aiosqlite.Row | None:
        async with self._lock:
            cur = await self._db.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
            return await cur.fetchone()

    async def close_ticket(self, ticket_id: int) -> bool:
        now = _utcnow().isoformat()
        async with self._lock:
            cur = await self._db.execute(
                """
                UPDATE tickets SET status = 'closed', updated_at = ?
                WHERE id = ? AND status = 'open'
                """,
                (now, ticket_id),
            )
            await self._db.commit()
        return cur.rowcount > 0

    async def list_broadcast_users_all(self) -> list[int]:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT user_id FROM users WHERE is_blocked = 0"
            )
            rows = await cur.fetchall()
        return [int(r["user_id"]) for r in rows]

    async def list_broadcast_users_active_sub(self) -> list[int]:
        now = _utcnow().isoformat()
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT s.user_id
                FROM subscriptions s
                JOIN users u ON u.user_id = s.user_id
                WHERE u.is_blocked = 0 AND s.expires_at > ?
                """,
                (now,),
            )
            rows = await cur.fetchall()
        return [int(r["user_id"]) for r in rows]

    async def list_broadcast_users_no_sub(self) -> list[int]:
        now = _utcnow().isoformat()
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT u.user_id
                FROM users u
                LEFT JOIN subscriptions s ON s.user_id = u.user_id
                WHERE u.is_blocked = 0
                  AND (s.user_id IS NULL OR s.expires_at <= ?)
                """,
                (now,),
            )
            rows = await cur.fetchall()
        return [int(r["user_id"]) for r in rows]

    async def list_subscriptions_for_reminders(self) -> list[aiosqlite.Row]:
        async with self._lock:
            cur = await self._db.execute("SELECT * FROM subscriptions")
            return await cur.fetchall()

    async def set_subscription_reminder_flag(self, user_id: int, field: str) -> None:
        if field not in {"reminder_3d", "reminder_1d", "reminder_expired"}:
            raise ValueError("bad field")
        async with self._lock:
            await self._db.execute(
                f"UPDATE subscriptions SET {field} = 1 WHERE user_id = ?",
                (user_id,),
            )
            await self._db.commit()

    async def admin_log(self, admin_user_id: int, action: str, detail: str | None = None) -> None:
        now = _utcnow().isoformat()
        d = (detail or "")[:900]
        async with self._lock:
            await self._db.execute(
                """
                INSERT INTO admin_logs (admin_user_id, action, detail, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (admin_user_id, action[:120], d, now),
            )
            await self._db.commit()

    async def list_admin_logs(self, limit: int = 25) -> list[aiosqlite.Row]:
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT * FROM admin_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            )
            return await cur.fetchall()

    async def get_user_row(self, user_id: int) -> aiosqlite.Row | None:
        async with self._lock:
            cur = await self._db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            return await cur.fetchone()

    async def search_users_by_username(self, fragment: str, limit: int = 12) -> list[aiosqlite.Row]:
        frag = f"%{fragment.strip().lstrip('@')}%"
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT user_id, username, first_name, is_blocked, created_at
                FROM users
                WHERE username IS NOT NULL AND lower(username) LIKE lower(?)
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (frag, limit),
            )
            return await cur.fetchall()

    # ── Stock (auto-delivery) ──────────────────────────────────────────────

    async def add_stock_items(self, plan_code: str, items: list[str], device: str = "mobile") -> int:
        now = _utcnow().isoformat()
        rows = [(plan_code, it.strip(), device, now) for it in items if it.strip()]
        if not rows:
            return 0
        async with self._lock:
            await self._db.executemany(
                "INSERT INTO stock (plan_code, item, is_used, device, created_at) VALUES (?, ?, 0, ?, ?)",
                rows,
            )
            await self._db.commit()
        return len(rows)

    async def pop_stock_item(self, plan_code: str, order_id: int, device: str = "mobile") -> str | None:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT id, item FROM stock WHERE plan_code = ? AND device = ? AND is_used = 0 ORDER BY id ASC LIMIT 1",
                (plan_code, device),
            )
            row = await cur.fetchone()
            if not row:
                return None
            await self._db.execute(
                "UPDATE stock SET is_used = 1, order_id = ? WHERE id = ?",
                (order_id, int(row["id"])),
            )
            await self._db.commit()
        return str(row["item"])

    async def stock_count(self, plan_code: str, device: str = "mobile") -> int:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT COUNT(*) AS c FROM stock WHERE plan_code = ? AND device = ? AND is_used = 0",
                (plan_code, device),
            )
            row = await cur.fetchone()
        return int(row["c"]) if row else 0

    async def stock_counts_all(self) -> dict[str, int]:
        """Сумма свободных товаров по тарифу (для индикатора в списке тарифов)."""
        async with self._lock:
            cur = await self._db.execute(
                "SELECT plan_code, COUNT(*) AS c FROM stock WHERE is_used = 0 GROUP BY plan_code"
            )
            rows = await cur.fetchall()
        return {str(r["plan_code"]): int(r["c"]) for r in rows}

    async def stock_counts_by_device(self) -> dict[tuple[str, str], int]:
        """{(plan_code, device): count} свободных товаров."""
        async with self._lock:
            cur = await self._db.execute(
                "SELECT plan_code, device, COUNT(*) AS c FROM stock WHERE is_used = 0 GROUP BY plan_code, device"
            )
            rows = await cur.fetchall()
        return {(str(r["plan_code"]), str(r["device"])): int(r["c"]) for r in rows}

    async def clear_stock(self, plan_code: str, device: str = "mobile") -> int:
        async with self._lock:
            cur = await self._db.execute(
                "DELETE FROM stock WHERE plan_code = ? AND device = ? AND is_used = 0",
                (plan_code, device),
            )
            await self._db.commit()
        return cur.rowcount

    async def list_stock_preview(self, plan_code: str, device: str = "mobile", limit: int = 5) -> list[str]:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT item FROM stock WHERE plan_code = ? AND device = ? AND is_used = 0 ORDER BY id ASC LIMIT ?",
                (plan_code, device, limit),
            )
            rows = await cur.fetchall()
        return [str(r["item"]) for r in rows]

    # ── Language (i18n) ────────────────────────────────────────────────────

    async def get_user_language(self, user_id: int) -> str:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT language FROM users WHERE user_id = ?", (user_id,)
            )
            row = await cur.fetchone()
        if not row or not row["language"]:
            return "ru"
        return str(row["language"])

    async def set_user_language(self, user_id: int, lang: str) -> None:
        async with self._lock:
            await self._db.execute(
                "UPDATE users SET language = ? WHERE user_id = ?", (lang, user_id)
            )
            await self._db.commit()

    # ── Crypto orders (CryptoPay) ──────────────────────────────────────────

    async def create_crypto_order(
        self,
        user_id: int,
        plan_code: str,
        price_rub: int,
        crypto_invoice_id: str,
        *,
        promo_code: str | None = None,
        discount_rub: int = 0,
    ) -> int:
        now = _utcnow().isoformat()
        async with self._lock:
            cur = await self._db.execute(
                """
                INSERT INTO orders (
                    user_id, plan_code, price_rub, status, created_at,
                    payment_method, promo_code, discount_rub, crypto_invoice_id
                )
                VALUES (?, ?, ?, 'pending', ?, 'crypto', ?, ?, ?)
                """,
                (user_id, plan_code, price_rub, now, promo_code, discount_rub, crypto_invoice_id),
            )
            await self._db.commit()
            return int(cur.lastrowid)

    async def list_pending_crypto_orders(self) -> list[aiosqlite.Row]:
        async with self._lock:
            cur = await self._db.execute(
                """
                SELECT * FROM orders
                WHERE status = 'pending' AND payment_method = 'crypto'
                  AND crypto_invoice_id IS NOT NULL
                ORDER BY created_at ASC
                """
            )
            return await cur.fetchall()

    async def get_order_by_crypto_invoice(self, invoice_id: str) -> aiosqlite.Row | None:
        async with self._lock:
            cur = await self._db.execute(
                "SELECT * FROM orders WHERE crypto_invoice_id = ? AND status = 'pending'",
                (invoice_id,),
            )
            return await cur.fetchone()

    # ── Server pool (VLESS подписка для ПК) ────────────────────────────────

    async def add_server_links(self, links: list[tuple[str, str | None]]) -> int:
        """links: список (vless_link, remark)."""
        now = _utcnow().isoformat()
        rows = [(lk, rm, now) for lk, rm in links if lk.strip()]
        if not rows:
            return 0
        async with self._lock:
            await self._db.executemany(
                "INSERT INTO server_pool (vless_link, remark, active, created_at) VALUES (?, ?, 1, ?)",
                rows,
            )
            await self._db.commit()
        return len(rows)

    async def list_server_links(self, active_only: bool = True) -> list[aiosqlite.Row]:
        q = "SELECT * FROM server_pool"
        if active_only:
            q += " WHERE active = 1"
        q += " ORDER BY id ASC"
        async with self._lock:
            cur = await self._db.execute(q)
            return await cur.fetchall()

    async def server_pool_count(self) -> int:
        async with self._lock:
            cur = await self._db.execute("SELECT COUNT(*) AS c FROM server_pool WHERE active = 1")
            row = await cur.fetchone()
        return int(row["c"]) if row else 0

    async def clear_server_pool(self) -> int:
        async with self._lock:
            cur = await self._db.execute("DELETE FROM server_pool")
            await self._db.commit()
        return cur.rowcount
