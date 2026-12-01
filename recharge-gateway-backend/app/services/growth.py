"""Unit economics analytics, AFF referral commissions, and B2B Reseller API."""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AuditLog,
    Order,
    OrderStatus,
    PlatformSetting,
    Product,
    RechargeState,
    RechargeTask,
    utcnow,
)
from app.services import runtime_settings as runtime
from app.services.catalog import money

logger = logging.getLogger(__name__)

PARTNERS_SETTING_KEY = "growth_affiliate_partners_v1"


def _load_partners(db: Session) -> dict[str, dict[str, Any]]:
    row = db.get(PlatformSetting, PARTNERS_SETTING_KEY)
    if not row or not row.value:
        return {}
    try:
        data = json.loads(row.value)
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _save_partners(db: Session, partners: dict[str, dict[str, Any]], actor: str = "system") -> None:
    encoded = json.dumps(partners, ensure_ascii=False)
    row = db.get(PlatformSetting, PARTNERS_SETTING_KEY)
    if row is None:
        row = PlatformSetting(
            key=PARTNERS_SETTING_KEY,
            value=encoded,
            is_secret=False,
            updated_by=actor,
        )
    else:
        row.value = encoded
        row.updated_by = actor
    db.add(row)
    db.commit()


def _hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def list_partners(db: Session) -> list[dict[str, Any]]:
    partners = _load_partners(db)
    items = []
    for code, entry in partners.items():
        items.append(
            {
                "code": code,
                "name": entry.get("name", code),
                "commission_rate": float(entry.get("commission_rate", 0.10)),
                "balance_cny": round(float(entry.get("balance_cny", 0.0)), 2),
                "commission_earned_cny": round(float(entry.get("commission_earned_cny", 0.0)), 2),
                "orders_count": int(entry.get("orders_count", 0)),
                "has_reseller_key": bool(entry.get("api_key_hash")),
                "active": bool(entry.get("active", True)),
                "created_at": entry.get("created_at", ""),
            }
        )
    items.sort(key=lambda x: x["orders_count"], reverse=True)
    return items


def create_partner(
    db: Session,
    *,
    code: str,
    name: str,
    commission_rate: float = 0.15,
    enable_reseller_api: bool = True,
    initial_balance_cny: float = 0.0,
    actor: str = "admin",
) -> dict[str, Any]:
    clean_code = "".join(ch for ch in (code or "").strip().upper() if ch.isalnum() or ch in {"_", "-"})[:24]
    if len(clean_code) < 2:
        raise ValueError("推广码/代理编号至少需要 2 位字母或数字")
    rate = max(0.0, min(0.5, float(commission_rate)))
    partners = _load_partners(db)
    if clean_code in partners:
        raise ValueError(f"合作伙伴 {clean_code} 已存在")

    raw_api_key = f"moli_res_{secrets.token_urlsafe(24)}" if enable_reseller_api else None
    partners[clean_code] = {
        "name": (name or clean_code).strip()[:64],
        "commission_rate": rate,
        "balance_cny": round(max(0.0, float(initial_balance_cny)), 2),
        "commission_earned_cny": 0.0,
        "orders_count": 0,
        "api_key_hash": _hash_api_key(raw_api_key) if raw_api_key else "",
        "active": True,
        "created_at": utcnow().isoformat() + "Z",
    }
    _save_partners(db, partners, actor=actor)
    db.add(
        AuditLog(
            actor=actor,
            action="affiliate.create",
            entity_type="affiliate",
            entity_id=clean_code,
            detail=f"rate={rate:.2f} reseller_api={enable_reseller_api} balance={initial_balance_cny:.2f}",
        )
    )
    db.commit()
    return {
        "code": clean_code,
        "name": partners[clean_code]["name"],
        "commission_rate": rate,
        "balance_cny": partners[clean_code]["balance_cny"],
        "reseller_api_key": raw_api_key,
        "referral_url": f"{settings.public_store_url.rstrip('/')}/?ref={clean_code}",
    }


def topup_partner(db: Session, code: str, amount_cny: float, *, actor: str = "admin") -> dict[str, Any]:
    clean_code = code.strip().upper()
    partners = _load_partners(db)
    entry = partners.get(clean_code)
    if not entry:
        raise ValueError("合作伙伴不存在")
    delta = round(float(amount_cny), 2)
    entry["balance_cny"] = round(max(0.0, float(entry.get("balance_cny", 0.0)) + delta), 2)
    _save_partners(db, partners, actor=actor)
    db.add(
        AuditLog(
            actor=actor,
            action="affiliate.topup",
            entity_type="affiliate",
            entity_id=clean_code,
            detail=f"delta={delta:.2f} balance={entry['balance_cny']:.2f}",
        )
    )
    db.commit()
    return {"code": clean_code, "balance_cny": entry["balance_cny"]}


def find_partner_by_api_key(db: Session, raw_key: str) -> tuple[str, dict[str, Any]] | None:
    if not raw_key or not raw_key.strip():
        return None
    digest = _hash_api_key(raw_key.strip())
    partners = _load_partners(db)
    for code, entry in partners.items():
        if entry.get("active", True) and entry.get("api_key_hash") == digest:
            return code, entry
    return None


def attribute_order_commission(db: Session, order: Order) -> float:
    """Credit AFF referral commission once an order is paid (idempotent via AuditLog)."""
    import re

    already = (
        db.query(AuditLog.id)
        .filter(AuditLog.action == "affiliate.commission", AuditLog.entity_id == order.order_no)
        .first()
    )
    if already is not None:
        return 0.0

    create_log = (
        db.query(AuditLog)
        .filter(AuditLog.action == "order.create", AuditLog.entity_id == order.order_no)
        .first()
    )
    if not create_log or not create_log.detail:
        return 0.0
    match = re.search(r"\bref=([A-Za-z0-9_\-]+)", create_log.detail)
    if not match:
        return 0.0
    ref_code = match.group(1).upper()

    partners = _load_partners(db)
    entry = partners.get(ref_code)
    if not entry or not entry.get("active", True):
        return 0.0

    rate = float(entry.get("commission_rate", 0.10))
    commission = round(float(order.amount) * rate, 2)
    entry["commission_earned_cny"] = round(float(entry.get("commission_earned_cny", 0.0)) + commission, 2)
    entry["orders_count"] = int(entry.get("orders_count", 0)) + 1
    _save_partners(db, partners, actor="system")
    db.add(
        AuditLog(
            actor="system",
            action="affiliate.commission",
            entity_type="order",
            entity_id=order.order_no,
            detail=f"ref={ref_code} rate={rate:.2f} commission={commission:.2f}",
        )
    )
    db.commit()
    return commission


def deduct_reseller_balance(db: Session, code: str, cost_cny: Decimal, order_no: str) -> float:
    partners = _load_partners(db)
    entry = partners.get(code)
    if not entry or not entry.get("active", True):
        raise ValueError("代理账户不可用")
    bal = Decimal(str(entry.get("balance_cny", 0.0)))
    if bal < cost_cny:
        raise ValueError(f"代理预存余额不足（当前 ¥{bal:.2f}，需 ¥{cost_cny:.2f}）")
    new_bal = float((bal - cost_cny).quantize(Decimal("0.01")))
    entry["balance_cny"] = new_bal
    entry["orders_count"] = int(entry.get("orders_count", 0)) + 1
    _save_partners(db, partners, actor=f"reseller:{code}")
    db.add(
        AuditLog(
            actor=f"reseller:{code}",
            action="reseller.debit",
            entity_type="order",
            entity_id=order_no,
            detail=f"debit={cost_cny:.2f} balance={new_bal:.2f}",
        )
    )
    db.commit()
    return new_bal


def compute_unit_economics(db: Session, *, days: int = 30) -> dict[str, Any]:
    """Compute real revenue, estimated cost, gross profit, AOV, and repeat buyer rate."""
    now = utcnow()
    cutoff = now - timedelta(days=max(1, days))
    cny_per_usd = Decimal(str(runtime.get_float("crypto_cny_per_usd", settings.crypto_cny_per_usd) or 7.20))

    paid_orders = (
        db.query(Order)
        .filter(
            Order.paid_at.isnot(None),
            Order.paid_at >= cutoff,
            Order.status.in_([OrderStatus.PAID, OrderStatus.DELIVERED]),
        )
        .all()
    )
    revenue_cny = sum((Decimal(str(o.amount or 0)) for o in paid_orders), Decimal("0"))
    paid_count = len(paid_orders)
    aov_cny = float(revenue_cny / paid_count) if paid_count else 0.0

    # Repeat buyer rate across all time
    buyer_counts = (
        db.query(Order.email, func.count(Order.id))
        .filter(Order.status.in_([OrderStatus.PAID, OrderStatus.DELIVERED]))
        .group_by(Order.email)
        .all()
    )
    total_buyers = len(buyer_counts)
    repeat_buyers = sum(1 for _, cnt in buyer_counts if int(cnt) >= 2)
    repeat_rate = round((repeat_buyers / total_buyers) * 100, 1) if total_buyers else 0.0

    # Estimate fulfillment cost from completed RechargeTasks in the window
    tasks = (
        db.query(RechargeTask)
        .filter(
            RechargeTask.state == RechargeState.SUCCESS,
            RechargeTask.completed_at.isnot(None),
            RechargeTask.completed_at >= cutoff,
        )
        .all()
    )
    channel_counts: dict[str, int] = {"SELF_VCC_PH": 0, "SELF_VCC_US": 0, "UPSTREAM": 0}
    estimated_cost_usd = Decimal("0")
    for t in tasks:
        ch = (t.executed_channel or "UPSTREAM").upper()
        reg = (t.executed_region or "").upper()
        if ch == "SELF_VCC":
            if reg == "PH":
                channel_counts["SELF_VCC_PH"] += 1
                estimated_cost_usd += Decimal(str(runtime.get_float("ph_plus_cost_usd", settings.ph_plus_cost_usd)))
            else:
                channel_counts["SELF_VCC_US"] += 1
                if t.billed_amount is not None and (t.billed_currency or "").upper() == "USD":
                    estimated_cost_usd += Decimal(str(t.billed_amount))
                else:
                    estimated_cost_usd += Decimal(str(runtime.get_float("us_plus_cost_usd", settings.us_plus_cost_usd)))
        else:
            channel_counts["UPSTREAM"] += 1
            estimated_cost_usd += Decimal("18.00")

    estimated_cost_cny = (estimated_cost_usd * cny_per_usd).quantize(Decimal("0.01"))
    # Fallback conservative 65% COGS estimate for non-task orders (direct accounts / CCE / codes not yet redeemed)
    if estimated_cost_cny == Decimal("0") and revenue_cny > Decimal("0"):
        estimated_cost_cny = (revenue_cny * Decimal("0.65")).quantize(Decimal("0.01"))

    estimated_profit_cny = max(Decimal("0"), revenue_cny - estimated_cost_cny)
    gross_margin = round(float(estimated_profit_cny / revenue_cny) * 100, 1) if revenue_cny > 0 else 0.0

    partners = _load_partners(db)
    total_aff_commission = round(sum(float(p.get("commission_earned_cny", 0.0)) for p in partners.values()), 2)

    return {
        "window_days": days,
        "paid_orders_period": paid_count,
        "revenue_period_cny": money(revenue_cny),
        "estimated_cost_cny": money(estimated_cost_cny),
        "estimated_profit_cny": money(estimated_profit_cny),
        "gross_margin_percent": gross_margin,
        "avg_order_value_cny": round(aov_cny, 2),
        "repeat_buyer_rate_percent": repeat_rate,
        "channel_breakdown": channel_counts,
        "affiliate_partners": len(partners),
        "affiliate_commission_cny": total_aff_commission,
    }
