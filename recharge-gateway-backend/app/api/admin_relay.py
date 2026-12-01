"""Admin control plane API for `api.moliply.shop` AI Relay Gateway."""

from __future__ import annotations

import json
import time
from datetime import timedelta
from decimal import Decimal
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, RelayApiKey, RelayChannel, RelayUsageLog, utcnow
from app.relay import accounting, adapters, credentials, router as ch_router
from app.security import require_admin
from app.services.crypto import encrypt_text

router = APIRouter(
    prefix="/api/v1/admin/relay",
    tags=["admin-relay"],
    dependencies=[Depends(require_admin)],
)


class ChannelCreate(BaseModel):
    name: str = Field(min_length=2, max_length=96)
    protocol: str = Field(pattern=r"^(anthropic|openai|gemini)$")
    auth_type: str = Field(default="api_key", pattern=r"^(api_key|oauth_token|cce_pool)$")
    base_url: str = Field(min_length=8, max_length=256)
    api_key: str = Field(default="")
    credentials: dict[str, Any] = Field(default_factory=dict)
    proxy_url: str = Field(default="")
    models: list[str] = Field(default_factory=lambda: ["*"])
    model_map: dict[str, str] = Field(default_factory=dict)
    weight: int = Field(default=10, ge=1, le=1000)
    priority: int = Field(default=10, ge=1, le=100)
    max_concurrency: int = Field(default=10, ge=1, le=500)
    rpm_limit: int = Field(default=120, ge=0, le=10000)
    sticky_ttl_seconds: int = Field(default=300, ge=0, le=3600)
    cost_multiplier: float = Field(default=1.0, ge=0.0, le=10.0)


class ChannelPatch(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    credentials: dict[str, Any] | None = None
    proxy_url: str | None = None
    models: list[str] | None = None
    model_map: dict[str, str] | None = None
    weight: int | None = Field(default=None, ge=1, le=1000)
    priority: int | None = Field(default=None, ge=1, le=100)
    max_concurrency: int | None = Field(default=None, ge=1, le=500)
    rpm_limit: int | None = Field(default=None, ge=0, le=10000)
    sticky_ttl_seconds: int | None = Field(default=None, ge=0, le=3600)
    cost_multiplier: float | None = Field(default=None, ge=0.0, le=10.0)
    status: str | None = Field(default=None, pattern=r"^(ACTIVE|DISABLED|CIRCUIT_OPEN|AUTH_EXPIRED)$")


class KeyCreate(BaseModel):
    label: str = Field(default="", max_length=120)
    owner_email: str = Field(default="", max_length=160)
    credit_limit_usd: float = Field(gt=0.0, le=100000.0)
    rpm_limit: int = Field(default=60, ge=1, le=10000)
    valid_days: int | None = Field(default=None, ge=1, le=3650)
    allowed_protocols: list[str] = Field(default_factory=lambda: ["anthropic", "openai", "gemini"])


class KeyTopup(BaseModel):
    add_usd: float = Field(gt=0.0, le=100000.0)


def _serialize_channel(ch: RelayChannel) -> dict[str, Any]:
    return {
        "id": ch.id,
        "name": ch.name,
        "protocol": ch.protocol,
        "auth_type": ch.auth_type,
        "base_url": ch.base_url,
        "has_api_key": bool(ch.api_key_enc),
        "has_credentials": bool(ch.credentials_enc),
        "has_proxy": bool(ch.proxy_url_enc),
        "models": ch.models_json or [],
        "model_map": ch.model_map_json or {},
        "weight": ch.weight,
        "priority": ch.priority,
        "max_concurrency": ch.max_concurrency,
        "inflight": ch_router.channel_inflight_count(ch.id),
        "rpm_limit": ch.rpm_limit,
        "sticky_ttl_seconds": ch.sticky_ttl_seconds,
        "cost_multiplier": float(ch.cost_multiplier),
        "status": ch.status,
        "consecutive_failures": ch.consecutive_failures,
        "cooldown_until": ch.cooldown_until.isoformat() if ch.cooldown_until else None,
        "token_expires_at": ch.token_expires_at.isoformat() if ch.token_expires_at else None,
        "last_error": ch.last_error,
        "created_at": ch.created_at.isoformat(),
    }


def _serialize_key(k: RelayApiKey) -> dict[str, Any]:
    remaining = max(Decimal("0"), Decimal(k.credit_limit_usd) - Decimal(k.used_usd))
    return {
        "id": k.id,
        "key_prefix": k.key_prefix,
        "label": k.label,
        "owner_email": k.owner_email,
        "order_no": k.order_no,
        "credit_limit_usd": float(k.credit_limit_usd),
        "used_usd": float(k.used_usd),
        "reserved_usd": float(k.reserved_usd),
        "remaining_usd": float(remaining),
        "rpm_limit": k.rpm_limit,
        "allowed_protocols": k.allowed_protocols or [],
        "status": k.status,
        "expires_at": k.expires_at.isoformat() if k.expires_at else None,
        "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
        "created_at": k.created_at.isoformat(),
    }


@router.get("/overview")
def relay_overview(db: Session = Depends(get_db)) -> dict[str, Any]:
    since_24h = utcnow() - timedelta(hours=24)
    channels = db.query(RelayChannel).all()
    active_keys = db.query(func.count(RelayApiKey.id)).filter(RelayApiKey.status == "ACTIVE").scalar() or 0
    total_keys = db.query(func.count(RelayApiKey.id)).scalar() or 0

    agg_24h = (
        db.query(
            func.count(RelayUsageLog.id),
            func.coalesce(func.sum(RelayUsageLog.cost_usd), 0),
            func.coalesce(func.sum(RelayUsageLog.upstream_cost_usd), 0),
            func.coalesce(func.avg(RelayUsageLog.ttft_ms), 0),
            func.coalesce(func.sum(RelayUsageLog.cache_read_tokens), 0),
        )
        .filter(RelayUsageLog.created_at >= since_24h)
        .first()
    )
    rev_24h = float(agg_24h[1] or 0) if agg_24h else 0.0
    cost_24h = float(agg_24h[2] or 0) if agg_24h else 0.0

    return {
        "channels_total": len(channels),
        "channels_active": sum(1 for c in channels if c.status == "ACTIVE"),
        "channels_circuit_open": sum(1 for c in channels if c.status == "CIRCUIT_OPEN"),
        "channels_auth_expired": sum(1 for c in channels if c.status == "AUTH_EXPIRED"),
        "channels_subscription": sum(1 for c in channels if c.auth_type in {"oauth_token", "cce_pool"}),
        "keys_total": int(total_keys),
        "keys_active": int(active_keys),
        "requests_24h": int(agg_24h[0] or 0) if agg_24h else 0,
        "revenue_usd_24h": round(rev_24h, 4),
        "upstream_cost_usd_24h": round(cost_24h, 4),
        "gross_profit_usd_24h": round(rev_24h - cost_24h, 4),
        "avg_ttft_ms_24h": int(agg_24h[3] or 0) if agg_24h else 0,
        "cache_read_tokens_24h": int(agg_24h[4] or 0) if agg_24h else 0,
    }


@router.get("/channels")
def list_channels(db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(RelayChannel).order_by(RelayChannel.priority.asc(), RelayChannel.id.asc()).all()
    return {"channels": [_serialize_channel(r) for r in rows]}


@router.post("/channels", status_code=201)
def create_channel(
    body: ChannelCreate,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict[str, Any]:
    if db.query(RelayChannel).filter(RelayChannel.name == body.name.strip()).first():
        raise HTTPException(status_code=409, detail="渠道名称已存在")
    ch = RelayChannel(
        name=body.name.strip(),
        protocol=body.protocol,
        auth_type=body.auth_type,
        base_url=body.base_url.strip().rstrip("/"),
        api_key_enc=encrypt_text(body.api_key.strip()) if body.api_key.strip() else "",
        credentials_enc=encrypt_text(json.dumps(body.credentials)) if body.credentials else "",
        proxy_url_enc=encrypt_text(body.proxy_url.strip()) if body.proxy_url.strip() else "",
        models_json=body.models or ["*"],
        model_map_json=body.model_map or {},
        weight=body.weight,
        priority=body.priority,
        max_concurrency=body.max_concurrency,
        rpm_limit=body.rpm_limit,
        sticky_ttl_seconds=body.sticky_ttl_seconds,
        cost_multiplier=Decimal(str(body.cost_multiplier)).quantize(Decimal("0.0001")),
        status="ACTIVE",
    )
    db.add(ch)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="relay.channel_create",
            entity_type="relay_channel",
            entity_id=body.name.strip(),
            detail=f"protocol={body.protocol} auth_type={body.auth_type} priority={body.priority}",
        )
    )
    db.commit()
    db.refresh(ch)
    return {"channel": _serialize_channel(ch)}


@router.patch("/channels/{channel_id}")
def patch_channel(channel_id: int, body: ChannelPatch, db: Session = Depends(get_db)) -> dict[str, Any]:
    ch = db.get(RelayChannel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="渠道不存在")
    if body.base_url is not None:
        ch.base_url = body.base_url.strip().rstrip("/")
    if body.api_key is not None:
        ch.api_key_enc = encrypt_text(body.api_key.strip()) if body.api_key.strip() else ""
    if body.credentials is not None:
        ch.credentials_enc = encrypt_text(json.dumps(body.credentials)) if body.credentials else ""
    if body.proxy_url is not None:
        ch.proxy_url_enc = encrypt_text(body.proxy_url.strip()) if body.proxy_url.strip() else ""
    if body.models is not None:
        ch.models_json = body.models
    if body.model_map is not None:
        ch.model_map_json = body.model_map
    if body.weight is not None:
        ch.weight = body.weight
    if body.priority is not None:
        ch.priority = body.priority
    if body.max_concurrency is not None:
        ch.max_concurrency = body.max_concurrency
    if body.rpm_limit is not None:
        ch.rpm_limit = body.rpm_limit
    if body.sticky_ttl_seconds is not None:
        ch.sticky_ttl_seconds = body.sticky_ttl_seconds
    if body.cost_multiplier is not None:
        ch.cost_multiplier = Decimal(str(body.cost_multiplier)).quantize(Decimal("0.0001"))
    if body.status is not None:
        ch.status = body.status
        if body.status == "ACTIVE":
            ch.consecutive_failures = 0
            ch.cooldown_until = None
            ch.last_error = ""
    db.add(ch)
    db.commit()
    db.refresh(ch)
    return {"channel": _serialize_channel(ch)}


@router.post("/channels/{channel_id}/reset-circuit")
def reset_channel_circuit(channel_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    ch = db.get(RelayChannel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="渠道不存在")
    ch.status = "ACTIVE"
    ch.consecutive_failures = 0
    ch.cooldown_until = None
    ch.last_error = ""
    db.add(ch)
    db.commit()
    return {"ok": True, "channel": _serialize_channel(ch)}


@router.post("/channels/{channel_id}/test")
async def test_channel(channel_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    ch = db.get(RelayChannel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="渠道不存在")
    started = time.monotonic()
    try:
        cred = await credentials.resolve_channel_credential(db, ch)
    except credentials.CredentialError as exc:
        return {"ok": False, "latency_ms": 0, "detail": str(exc)}

    probe_path = "/v1/models" if ch.protocol in {"openai", "anthropic"} else "/v1beta/models"
    url = ch.base_url.rstrip("/") + (probe_path[3:] if ch.base_url.rstrip("/").endswith("/v1") and probe_path.startswith("/v1/") else probe_path)
    headers = adapters.build_upstream_headers({"Accept": "application/json"}, cred)
    if ch.protocol == "anthropic":
        headers.setdefault("anthropic-version", "2023-06-01")
    try:
        async with httpx.AsyncClient(proxy=cred.proxy_url, timeout=12.0) as client:
            resp = await client.get(url, headers=headers)
        latency_ms = int((time.monotonic() - started) * 1000)
        ok = resp.status_code < 400
        return {"ok": ok, "status_code": resp.status_code, "latency_ms": latency_ms}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "latency_ms": int((time.monotonic() - started) * 1000), "detail": str(exc)[:160]}


@router.delete("/channels/{channel_id}")
def delete_channel(channel_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    ch = db.get(RelayChannel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="渠道不存在")
    db.delete(ch)
    db.commit()
    return {"deleted": channel_id}


@router.get("/keys")
def list_keys(db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(RelayApiKey).order_by(RelayApiKey.id.desc()).limit(200).all()
    return {"keys": [_serialize_key(k) for k in rows]}


@router.post("/keys", status_code=201)
def create_key(
    body: KeyCreate,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict[str, Any]:
    row, plaintext = accounting.issue_relay_key(
        db,
        credit_limit_usd=body.credit_limit_usd,
        label=body.label,
        owner_email=body.owner_email,
        rpm_limit=body.rpm_limit,
        valid_days=body.valid_days,
        allowed_protocols=body.allowed_protocols,
    )
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="relay.key_issue",
            entity_type="relay_api_key",
            entity_id=str(row.id),
            detail=f"prefix={row.key_prefix} credit_usd={body.credit_limit_usd}",
        )
    )
    db.commit()
    db.refresh(row)
    return {
        "key": _serialize_key(row),
        "plaintext_key": plaintext,
        "delivery_text": accounting.format_delivery_payload(plaintext, credit_usd=row.credit_limit_usd),
    }


@router.post("/keys/{key_id}/topup")
def topup_relay_key(key_id: int, body: KeyTopup, db: Session = Depends(get_db)) -> dict[str, Any]:
    row = accounting.topup_key(db, key_id, body.add_usd)
    if row is None:
        raise HTTPException(status_code=404, detail="API Key 不存在")
    return {"key": _serialize_key(row)}


@router.post("/keys/{key_id}/revoke")
def revoke_relay_key(key_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not accounting.revoke_key(db, key_id):
        raise HTTPException(status_code=404, detail="API Key 不存在")
    return {"revoked": key_id}


@router.get("/logs")
def list_usage_logs(limit: int = 50, db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = (
        db.query(RelayUsageLog)
        .order_by(RelayUsageLog.id.desc())
        .limit(max(1, min(limit, 200)))
        .all()
    )
    return {
        "logs": [
            {
                "id": r.id,
                "api_key_id": r.api_key_id,
                "channel_id": r.channel_id,
                "protocol": r.protocol,
                "model": r.model,
                "is_stream": r.is_stream,
                "status_code": r.status_code,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "cache_creation_tokens": r.cache_creation_tokens,
                "cache_read_tokens": r.cache_read_tokens,
                "cost_usd": float(r.cost_usd),
                "upstream_cost_usd": float(r.upstream_cost_usd),
                "ttft_ms": r.ttft_ms,
                "total_ms": r.total_ms,
                "error_code": r.error_code,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
