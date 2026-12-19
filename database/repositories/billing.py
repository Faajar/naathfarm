"""Billing plans and QRIS/gateway order persistence with atomic activation."""

from __future__ import annotations

import random
import re
import secrets
import time
from typing import Any

from database.connection import get_conn

OPEN_ORDER_STATUSES = ("pending", "awaiting_confirm")


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (name or "plan").lower()).strip("-")[:32] or "plan"
    return f"{base}-{secrets.token_hex(2)}"


def _serialize_plan(row: Any) -> dict[str, Any]:
    price = int(row["price_idr"])
    promo = int(row["promo_price_idr"] or 0)
    eff = promo if 0 < promo < price else price
    return {
        "id": int(row["id"]),
        "slug": row["slug"],
        "name": row["name"],
        "tabs": int(row["tabs"]),
        "duration_days": int(row["duration_days"]),
        "price_idr": price,
        "promo_price_idr": promo,
        "effective_price_idr": eff,
        "has_promo": 0 < promo < price,
        "badge": row["badge"] or "",
        "description": row["description"] or "",
        "sort_order": int(row["sort_order"] or 10),
        "enabled": bool(row["enabled"]),
        "created_at": float(row["created_at"]),
        "updated_at": float(row["updated_at"]),
    }


def _serialize_order(row: Any) -> dict[str, Any]:
    keys = row.keys()
    return {
        "id": int(row["id"]),
        "order_code": row["order_code"],
        "user_id": int(row["user_id"]),
        "username": row["username"] if "username" in keys else "",
        "user_email": row["user_email"] if "user_email" in keys else "",
        "plan_id": int(row["plan_id"]) if row["plan_id"] is not None else None,
        "order_kind": (row["order_kind"] if "order_kind" in keys else "plan") or "plan",
        "plan_name": row["plan_name"],
        "tabs": int(row["tabs"]),
        "duration_days": int(row["duration_days"]),
        "apply_mode": row["apply_mode"] or "auto",
        "base_amount": int(row["base_amount"]),
        "unique_code": int(row["unique_code"] or 0),
        "total_amount": int(row["total_amount"]),
        "provider": row["provider"] or "qris_manual",
        "status": row["status"],
        "qris_payload": row["qris_payload"] or "",
        "payer_name": row["payer_name"] or "",
        "payer_note": row["payer_note"] or "",
        "external_ref": row["external_ref"] or "",
        "paid_via": row["paid_via"] or "",
        "verified_note": row["verified_note"] or "",
        "expires_at": float(row["expires_at"]),
        "paid_at": float(row["paid_at"]) if row["paid_at"] is not None else None,
        "created_at": float(row["created_at"]),
        "updated_at": float(row["updated_at"]),
    }


def list_billing_plans(*, include_disabled: bool = False) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if include_disabled:
            rows = conn.execute(
                "SELECT * FROM billing_plans ORDER BY sort_order ASC, id ASC"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM billing_plans WHERE enabled = 1 ORDER BY sort_order ASC, id ASC"
            ).fetchall()
    return [_serialize_plan(r) for r in rows]


def get_billing_plan(plan_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM billing_plans WHERE id = ?", (int(plan_id),)).fetchone()
    return _serialize_plan(row) if row else None


def save_billing_plan(
    *,
    plan_id: int | None = None,
    name: str,
    tabs: int,
    duration_days: int,
    price_idr: int,
    promo_price_idr: int = 0,
    badge: str = "",
    description: str = "",
    sort_order: int = 10,
    enabled: bool = True,
) -> dict[str, Any]:
    now = time.time()
    clean_name = name.strip()
    clean_badge = badge.strip()[:24]
    clean_desc = description.strip()[:240]
    with get_conn() as conn:
        if plan_id is not None:
            cur = conn.execute(
                """
                UPDATE billing_plans
                SET name = ?, tabs = ?, duration_days = ?, price_idr = ?, promo_price_idr = ?,
                    badge = ?, description = ?, sort_order = ?, enabled = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    clean_name,
                    int(tabs),
                    int(duration_days),
                    int(price_idr),
                    int(promo_price_idr),
                    clean_badge,
                    clean_desc,
                    int(sort_order),
                    1 if enabled else 0,
                    now,
                    int(plan_id),
                ),
            )
            if cur.rowcount == 0:
                raise ValueError("Paket tidak ditemukan.")
            pid = int(plan_id)
        else:
            slug = _slugify(clean_name)
            cur = conn.execute(
                """
                INSERT INTO billing_plans (
                    slug, name, tabs, duration_days, price_idr, promo_price_idr,
                    badge, description, sort_order, enabled, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    slug,
                    clean_name,
                    int(tabs),
                    int(duration_days),
                    int(price_idr),
                    int(promo_price_idr),
                    clean_badge,
                    clean_desc,
                    int(sort_order),
                    1 if enabled else 0,
                    now,
                    now,
                ),
            )
            pid = int(cur.lastrowid)
        row = conn.execute("SELECT * FROM billing_plans WHERE id = ?", (pid,)).fetchone()
    return _serialize_plan(row)


def delete_billing_plan(plan_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM billing_plans WHERE id = ?", (int(plan_id),))
        return cur.rowcount > 0


def expire_stale_orders(now: float | None = None) -> int:
    ts = float(now if now is not None else time.time())
    with get_conn() as conn:
        cur = conn.execute(
            """
            UPDATE billing_orders
            SET status = 'expired', updated_at = ?
            WHERE status IN ('pending', 'awaiting_confirm') AND expires_at < ?
            """,
            (ts, ts),
        )
        return int(cur.rowcount or 0)


def create_billing_order(
    *,
    user_id: int,
    plan_id: int | None,
    plan_name: str,
    tabs: int,
    duration_days: int,
    apply_mode: str,
    base_amount: int,
    use_unique_code: bool,
    expiry_minutes: int,
    qris_builder: Any = None,
    provider: str = "qris_manual",
    order_kind: str = "plan",
) -> dict[str, Any]:
    """Create a pending order with a collision-free unique 3-digit suffix across all open orders."""
    now = time.time()
    exp_at = now + max(5, min(1440, int(expiry_minutes))) * 60.0
    date_tag = time.strftime("%y%m%d", time.localtime(now))
    order_code = f"NF-{date_tag}-{secrets.token_hex(2).upper()}"
    base_int = max(1000, int(base_amount))

    with get_conn() as conn:
        # Expire stale orders inside the same transaction to free up unique amounts
        conn.execute(
            """
            UPDATE billing_orders
            SET status = 'expired', updated_at = ?
            WHERE status IN ('pending', 'awaiting_confirm') AND expires_at < ?
            """,
            (now, now),
        )
        active_totals = {
            int(r["total_amount"])
            for r in conn.execute(
                "SELECT total_amount FROM billing_orders WHERE status IN ('pending', 'awaiting_confirm')"
            ).fetchall()
        }

        unique_code = 0
        if use_unique_code:
            candidates = list(range(101, 1000))
            random.shuffle(candidates)
            for code in candidates:
                if (base_int + code) not in active_totals:
                    unique_code = code
                    break
            else:
                # Extremely unlikely (>899 simultaneous pending orders with exact same base price)
                unique_code = 1001
                while (base_int + unique_code) in active_totals:
                    unique_code += 1

        total_amount = base_int + unique_code
        qris_payload = ""
        if callable(qris_builder):
            qris_payload = str(qris_builder(total_amount) or "")

        cur = conn.execute(
            """
            INSERT INTO billing_orders (
                order_code, user_id, plan_id, order_kind, plan_name, tabs, duration_days, apply_mode,
                base_amount, unique_code, total_amount, provider, status, qris_payload,
                expires_at, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)
            """,
            (
                order_code,
                int(user_id),
                int(plan_id) if plan_id is not None else None,
                "topup" if order_kind == "topup" else "plan",
                plan_name.strip()[:80],
                int(tabs),
                int(duration_days),
                apply_mode if apply_mode in ("auto", "extend", "add_tabs") else "auto",
                base_int,
                int(unique_code),
                int(total_amount),
                provider,
                qris_payload,
                exp_at,
                now,
                now,
            ),
        )
        oid = int(cur.lastrowid)
        row = conn.execute(
            """
            SELECT o.*, u.username, u.email AS user_email
            FROM billing_orders o
            LEFT JOIN users u ON u.id = o.user_id
            WHERE o.id = ?
            """,
            (oid,),
        ).fetchone()
    return _serialize_order(row)


def get_billing_order(order_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT o.*, u.username, u.email AS user_email
            FROM billing_orders o
            LEFT JOIN users u ON u.id = o.user_id
            WHERE o.id = ?
            """,
            (int(order_id),),
        ).fetchone()
    return _serialize_order(row) if row else None


def list_billing_orders(
    *,
    user_id: int | None = None,
    status: str | None = None,
    limit: int = 80,
) -> list[dict[str, Any]]:
    expire_stale_orders()
    clauses: list[str] = []
    params: list[Any] = []
    if user_id is not None:
        clauses.append("o.user_id = ?")
        params.append(int(user_id))
    if status and status != "all":
        clauses.append("o.status = ?")
        params.append(status)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(300, int(limit))))
    with get_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT o.*, u.username, u.email AS user_email
            FROM billing_orders o
            LEFT JOIN users u ON u.id = o.user_id
            {where}
            ORDER BY o.id DESC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()
    return [_serialize_order(r) for r in rows]


def count_pending_orders() -> int:
    now = time.time()
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) FROM billing_orders
            WHERE status IN ('pending', 'awaiting_confirm') AND expires_at >= ?
            """,
            (now,),
        ).fetchone()
        return int(row[0] or 0) if row else 0


def mark_order_awaiting_confirm(
    order_id: int,
    user_id: int,
    *,
    payer_name: str = "",
    payer_note: str = "",
) -> dict[str, Any]:
    now = time.time()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM billing_orders WHERE id = ? AND user_id = ?",
            (int(order_id), int(user_id)),
        ).fetchone()
        if not row:
            raise ValueError("Order tidak ditemukan.")
        if row["status"] == "paid":
            raise ValueError("Order ini sudah lunas & aktif.")
        if row["status"] not in OPEN_ORDER_STATUSES or float(row["expires_at"]) < now:
            raise ValueError("Order sudah kadaluarsa atau dibatalkan. Silakan buat order baru.")
        conn.execute(
            """
            UPDATE billing_orders
            SET status = 'awaiting_confirm', payer_name = ?, payer_note = ?, updated_at = ?
            WHERE id = ? AND user_id = ? AND status IN ('pending', 'awaiting_confirm')
            """,
            (payer_name.strip()[:80], payer_note.strip()[:240], now, int(order_id), int(user_id)),
        )
        updated = conn.execute(
            """
            SELECT o.*, u.username, u.email AS user_email
            FROM billing_orders o
            LEFT JOIN users u ON u.id = o.user_id
            WHERE o.id = ?
            """,
            (int(order_id),),
        ).fetchone()
    return _serialize_order(updated)


def cancel_or_reject_order(
    order_id: int,
    *,
    new_status: str,
    user_id: int | None = None,
    note: str = "",
) -> dict[str, Any]:
    now = time.time()
    if new_status not in ("cancelled", "rejected"):
        raise ValueError("Status batal tidak valid.")
    with get_conn() as conn:
        if user_id is not None:
            row = conn.execute(
                "SELECT * FROM billing_orders WHERE id = ? AND user_id = ?",
                (int(order_id), int(user_id)),
            ).fetchone()
        else:
            row = conn.execute("SELECT * FROM billing_orders WHERE id = ?", (int(order_id),)).fetchone()
        if not row:
            raise ValueError("Order tidak ditemukan.")
        if row["status"] == "paid":
            raise ValueError("Order yang sudah lunas tidak bisa dibatalkan.")
        if row["status"] not in OPEN_ORDER_STATUSES:
            raise ValueError(f"Order tidak dapat diubah (status: {row['status']}).")
        conn.execute(
            """
            UPDATE billing_orders
            SET status = ?, verified_note = ?, updated_at = ?
            WHERE id = ? AND status IN ('pending', 'awaiting_confirm')
            """,
            (new_status, note.strip()[:240], now, int(order_id)),
        )
        updated = conn.execute(
            """
            SELECT o.*, u.username, u.email AS user_email
            FROM billing_orders o
            LEFT JOIN users u ON u.id = o.user_id
            WHERE o.id = ?
            """,
            (int(order_id),),
        ).fetchone()
    return _serialize_order(updated)


def compute_upgraded_quota(
    *,
    current_tabs: int,
    current_expires_at: float | None,
    order_tabs: int,
    order_days: int,
    apply_mode: str,
    now: float,
) -> tuple[int, float]:
    """Compute (new_max_tabs, new_expires_at) transparently and fairly."""
    cur_exp = float(current_expires_at or 0.0)
    cur_tabs = max(0, int(current_tabs or 0))
    add_sec = max(1, int(order_days)) * 86400.0
    o_tabs = max(1, int(order_tabs))

    if cur_exp <= now or cur_tabs <= 0:
        return o_tabs, now + add_sec

    if apply_mode == "add_tabs":
        return cur_tabs + o_tabs, max(cur_exp, now + add_sec)
    if apply_mode == "extend":
        return max(cur_tabs, o_tabs), cur_exp + add_sec

    # 'auto': extend duration when renewing same/smaller tier; stack tabs when adding slots
    if o_tabs <= cur_tabs:
        return cur_tabs, cur_exp + add_sec
    return o_tabs, cur_exp + add_sec


def activate_paid_order(
    order_id: int,
    *,
    paid_via: str,
    verified_note: str = "",
    external_ref: str = "",
    allow_expired_manual: bool = False,
) -> tuple[dict[str, Any], dict[str, Any], bool]:
    """Atomically mark an order paid and credit user's max_tabs + expires_at.

    Returns `(order, quota_result, newly_activated)`.
    Idempotent: calling twice on an already-paid order NEVER double-credits.
    """
    now = time.time()
    allowed = ("pending", "awaiting_confirm", "expired") if allow_expired_manual else OPEN_ORDER_STATUSES
    placeholders = ",".join("?" for _ in allowed)

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM billing_orders WHERE id = ?", (int(order_id),)).fetchone()
        if not row:
            raise ValueError("Order tidak ditemukan.")
        if row["status"] == "paid":
            full = conn.execute(
                """
                SELECT o.*, u.username, u.email AS user_email
                FROM billing_orders o
                LEFT JOIN users u ON u.id = o.user_id
                WHERE o.id = ?
                """,
                (int(order_id),),
            ).fetchone()
            urow = conn.execute(
                "SELECT max_tabs, expires_at, balance_idr FROM users WHERE id = ?",
                (int(row["user_id"]),),
            ).fetchone()
            return (
                _serialize_order(full),
                {
                    "user_id": int(row["user_id"]),
                    "max_tabs": int(urow["max_tabs"]) if urow else 0,
                    "expires_at": float(urow["expires_at"]) if (urow and urow["expires_at"]) else None,
                    "balance_idr": int(urow["balance_idr"] or 0) if urow else 0,
                    "added_balance_idr": 0,
                },
                False,
            )

        if not allow_expired_manual and float(row["expires_at"]) < now:
            conn.execute(
                "UPDATE billing_orders SET status = 'expired', updated_at = ? WHERE id = ? AND status IN ('pending', 'awaiting_confirm')",
                (now, int(order_id)),
            )
            raise ValueError("Order sudah kadaluarsa. Owner dapat approve manual jika dana benar-benar masuk.")

        cur = conn.execute(
            f"""
            UPDATE billing_orders
            SET status = 'paid', paid_via = ?, verified_note = ?, external_ref = ?,
                paid_at = ?, updated_at = ?
            WHERE id = ? AND status IN ({placeholders})
            """,
            (
                paid_via[:32],
                verified_note.strip()[:240],
                external_ref.strip()[:120],
                now,
                now,
                int(order_id),
                *allowed,
            ),
        )
        if cur.rowcount != 1:
            raise ValueError("Order sudah diproses oleh request lain.")

        uid = int(row["user_id"])
        urow = conn.execute("SELECT max_tabs, expires_at, balance_idr FROM users WHERE id = ?", (uid,)).fetchone()
        if not urow:
            raise ValueError("Akun user pemilik order tidak ditemukan.")

        order_kind = str(row["order_kind"] or "plan")
        cur_tabs = int(urow["max_tabs"] or 0)
        cur_exp = float(urow["expires_at"]) if urow["expires_at"] is not None else None
        cur_bal = int(urow["balance_idr"] or 0)

        if order_kind == "topup":
            credit_amt = max(0, int(row["base_amount"]))
            new_bal = cur_bal + credit_amt
            conn.execute("UPDATE users SET balance_idr = ? WHERE id = ?", (new_bal, uid))
            conn.execute(
                """
                INSERT INTO balance_ledger (user_id, delta_idr, balance_after, kind, ref_code, note, created_at)
                VALUES (?, ?, ?, 'topup_qris', ?, ?, ?)
                """,
                (uid, credit_amt, new_bal, row["order_code"], f"Top-Up Saldo via {paid_via}", now),
            )
            new_tabs, new_exp, added_bal = cur_tabs, cur_exp, credit_amt
        else:
            new_tabs, new_exp = compute_upgraded_quota(
                current_tabs=cur_tabs,
                current_expires_at=cur_exp,
                order_tabs=int(row["tabs"]),
                order_days=int(row["duration_days"]),
                apply_mode=str(row["apply_mode"] or "auto"),
                now=now,
            )
            conn.execute(
                "UPDATE users SET max_tabs = ?, expires_at = ? WHERE id = ?",
                (new_tabs, new_exp, uid),
            )
            new_bal, added_bal = cur_bal, 0

        full = conn.execute(
            """
            SELECT o.*, u.username, u.email AS user_email
            FROM billing_orders o
            LEFT JOIN users u ON u.id = o.user_id
            WHERE o.id = ?
            """,
            (int(order_id),),
        ).fetchone()
        return (
            _serialize_order(full),
            {
                "user_id": uid,
                "max_tabs": new_tabs,
                "expires_at": new_exp,
                "balance_idr": new_bal,
                "added_balance_idr": added_bal,
            },
            True,
        )


def pay_order_with_balance(
    *,
    user_id: int,
    plan_id: int | None,
    plan_name: str,
    tabs: int,
    duration_days: int,
    apply_mode: str,
    amount_idr: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Atomically debit user balance, record paid order + ledger row, and activate tab quota."""
    now = time.time()
    cost = max(1000, int(amount_idr))
    date_tag = time.strftime("%y%m%d", time.localtime(now))
    order_code = f"NF-{date_tag}-{secrets.token_hex(2).upper()}"
    safe_mode = apply_mode if apply_mode in ("auto", "extend", "add_tabs") else "auto"

    with get_conn() as conn:
        urow = conn.execute(
            "SELECT max_tabs, expires_at, balance_idr FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
        if not urow:
            raise ValueError("Akun user tidak ditemukan.")
        cur_bal = int(urow["balance_idr"] or 0)
        if cur_bal < cost:
            raise ValueError(
                f"Saldo tidak cukup (Saldo: Rp {cur_bal:,}, Harga: Rp {cost:,}). Silakan Top-Up Saldo dulu."
            )

        # Atomic conditional debit prevents race-condition negative balance
        cur = conn.execute(
            "UPDATE users SET balance_idr = balance_idr - ? WHERE id = ? AND balance_idr >= ?",
            (cost, int(user_id), cost),
        )
        if cur.rowcount != 1:
            raise ValueError("Saldo tidak cukup saat memproses transaksi.")

        new_bal_row = conn.execute(
            "SELECT max_tabs, expires_at, balance_idr FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
        new_bal = int(new_bal_row["balance_idr"] or 0)
        new_tabs, new_exp = compute_upgraded_quota(
            current_tabs=int(new_bal_row["max_tabs"] or 0),
            current_expires_at=new_bal_row["expires_at"],
            order_tabs=int(tabs),
            order_days=int(duration_days),
            apply_mode=safe_mode,
            now=now,
        )
        conn.execute(
            "UPDATE users SET max_tabs = ?, expires_at = ? WHERE id = ?",
            (new_tabs, new_exp, int(user_id)),
        )
        ocur = conn.execute(
            """
            INSERT INTO billing_orders (
                order_code, user_id, plan_id, order_kind, plan_name, tabs, duration_days, apply_mode,
                base_amount, unique_code, total_amount, provider, status, qris_payload,
                paid_via, verified_note, expires_at, paid_at, created_at, updated_at
            )
            VALUES (?, ?, ?, 'plan', ?, ?, ?, ?, ?, 0, ?, 'balance', 'paid', '', 'balance', 'Bayar instan via Saldo', ?, ?, ?, ?)
            """,
            (
                order_code,
                int(user_id),
                int(plan_id) if plan_id is not None else None,
                plan_name.strip()[:80],
                int(tabs),
                int(duration_days),
                safe_mode,
                cost,
                cost,
                now,
                now,
                now,
                now,
            ),
        )
        oid = int(ocur.lastrowid)
        conn.execute(
            """
            INSERT INTO balance_ledger (user_id, delta_idr, balance_after, kind, ref_code, note, created_at)
            VALUES (?, ?, ?, 'purchase_plan', ?, ?, ?)
            """,
            (int(user_id), -cost, new_bal, order_code, f"Beli {plan_name.strip()[:60]}", now),
        )
        full = conn.execute(
            """
            SELECT o.*, u.username, u.email AS user_email
            FROM billing_orders o
            LEFT JOIN users u ON u.id = o.user_id
            WHERE o.id = ?
            """,
            (oid,),
        ).fetchone()
    return (
        _serialize_order(full),
        {
            "user_id": int(user_id),
            "max_tabs": new_tabs,
            "expires_at": new_exp,
            "balance_idr": new_bal,
        },
    )


def adjust_user_balance(user_id: int, delta_idr: int, note: str = "") -> dict[str, Any]:
    """Owner-only atomic balance adjustment (+credit / -debit) with audit ledger entry."""
    delta = int(delta_idr)
    if delta == 0:
        raise ValueError("Nominal perubahan saldo tidak boleh 0.")
    now = time.time()
    with get_conn() as conn:
        urow = conn.execute("SELECT id, username, balance_idr FROM users WHERE id = ?", (int(user_id),)).fetchone()
        if not urow:
            raise ValueError("User tidak ditemukan.")
        cur_bal = int(urow["balance_idr"] or 0)
        new_bal = cur_bal + delta
        if new_bal < 0:
            raise ValueError(f"Saldo tidak boleh minus (saldo saat ini Rp {cur_bal:,}).")
        conn.execute("UPDATE users SET balance_idr = ? WHERE id = ?", (new_bal, int(user_id)))
        conn.execute(
            """
            INSERT INTO balance_ledger (user_id, delta_idr, balance_after, kind, ref_code, note, created_at)
            VALUES (?, ?, ?, 'owner_adjust', 'OWNER', ?, ?)
            """,
            (int(user_id), delta, new_bal, (note or "Penyesuaian saldo oleh Owner").strip()[:200], now),
        )
    return {"user_id": int(user_id), "username": urow["username"], "delta_idr": delta, "balance_idr": new_bal}


def list_balance_ledger(*, user_id: int | None = None, limit: int = 50) -> list[dict[str, Any]]:
    lim = max(1, min(200, int(limit)))
    with get_conn() as conn:
        if user_id is not None:
            rows = conn.execute(
                """
                SELECT l.*, u.username
                FROM balance_ledger l
                LEFT JOIN users u ON u.id = l.user_id
                WHERE l.user_id = ?
                ORDER BY l.id DESC
                LIMIT ?
                """,
                (int(user_id), lim),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT l.*, u.username
                FROM balance_ledger l
                LEFT JOIN users u ON u.id = l.user_id
                ORDER BY l.id DESC
                LIMIT ?
                """,
                (lim,),
            ).fetchall()
    return [
        {
            "id": int(r["id"]),
            "user_id": int(r["user_id"]),
            "username": r["username"] or "",
            "delta_idr": int(r["delta_idr"]),
            "balance_after": int(r["balance_after"]),
            "kind": r["kind"],
            "ref_code": r["ref_code"] or "",
            "note": r["note"] or "",
            "created_at": float(r["created_at"]),
        }
        for r in rows
    ]


def find_open_orders_by_amount(amount_idr: int) -> list[dict[str, Any]]:
    now = time.time()
    expire_stale_orders(now)
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT o.*, u.username, u.email AS user_email
            FROM billing_orders o
            LEFT JOIN users u ON u.id = o.user_id
            WHERE o.status IN ('pending', 'awaiting_confirm')
              AND o.expires_at >= ?
              AND o.total_amount = ?
            ORDER BY o.id ASC
            """,
            (now, int(amount_idr)),
        ).fetchall()
    return [_serialize_order(r) for r in rows]


def get_billing_revenue_summary() -> dict[str, Any]:
    now = time.time()
    day_ago = now - 86400.0
    week_ago = now - 7 * 86400.0
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(CASE WHEN status = 'paid' AND provider != 'balance' THEN 1 END) AS paid_count,
                COALESCE(SUM(CASE WHEN status = 'paid' AND provider != 'balance' THEN total_amount ELSE 0 END), 0) AS total_revenue,
                COALESCE(SUM(CASE WHEN status = 'paid' AND provider != 'balance' AND paid_at >= ? THEN total_amount ELSE 0 END), 0) AS rev_24h,
                COALESCE(SUM(CASE WHEN status = 'paid' AND provider != 'balance' AND paid_at >= ? THEN total_amount ELSE 0 END), 0) AS rev_7d,
                COALESCE(SUM(CASE WHEN status = 'paid' AND provider = 'balance' THEN total_amount ELSE 0 END), 0) AS balance_spent,
                COUNT(CASE WHEN status IN ('pending', 'awaiting_confirm') AND expires_at >= ? THEN 1 END) AS pending_count,
                COUNT(CASE WHEN status = 'awaiting_confirm' AND expires_at >= ? THEN 1 END) AS awaiting_count
            FROM billing_orders
            """,
            (day_ago, week_ago, now, now),
        ).fetchone()
        bal_row = conn.execute("SELECT COALESCE(SUM(balance_idr), 0) AS total_bal FROM users WHERE role != 'owner'").fetchone()
    return {
        "paid_count": int(row["paid_count"] or 0),
        "total_revenue_idr": int(row["total_revenue"] or 0),
        "revenue_24h_idr": int(row["rev_24h"] or 0),
        "revenue_7d_idr": int(row["rev_7d"] or 0),
        "balance_spent_idr": int(row["balance_spent"] or 0),
        "total_user_balance_idr": int(bal_row["total_bal"] or 0) if bal_row else 0,
        "pending_count": int(row["pending_count"] or 0),
        "awaiting_confirm_count": int(row["awaiting_count"] or 0),
    }
