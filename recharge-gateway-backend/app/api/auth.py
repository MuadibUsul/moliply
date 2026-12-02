from decimal import Decimal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.api.deps import require_user
from app.models import RelayApiKey, RelayUsageLog, User
from app.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    UserLoginRequest,
)
from app.security import create_user_token, limiter
from app.services import accounts, oauth

router = APIRouter(prefix="/api/v1/auth", tags=["customer-auth"])


@router.get("/providers")
def auth_providers() -> dict:
    """Report which customer login providers (Google / GitHub / Email) are enabled."""
    return oauth.provider_status()


@router.post("/register", status_code=201)
@limiter.limit(settings.login_rate_limit)
def register(payload: UserLoginRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    try:
        user = accounts.register_user(db, str(payload.email), payload.password)
    except accounts.AccountError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    token, ttl = create_user_token(user)
    return {
        "token": token,
        "expires_in": ttl,
        "email": user.email,
    }


@router.get("/oauth/{provider}/start")
def oauth_start(
    provider: str,
    request: Request,
    next: str = Query(default="/orders"),
) -> RedirectResponse:
    base_url = settings.public_store_url.rstrip("/") or str(request.base_url).rstrip("/")
    try:
        url = oauth.build_authorize_url(provider, next_path=next, base_url=base_url)
    except oauth.OAuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return RedirectResponse(url=url, status_code=302)


@router.get("/oauth/{provider}/callback")
def oauth_callback(
    provider: str,
    request: Request,
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    base_url = settings.public_store_url.rstrip("/") or str(request.base_url).rstrip("/")
    if error:
        return RedirectResponse(
            url=f"{base_url}/orders#oauth_error={quote(f'{provider} 登录已取消或被拒绝 ({error})')}",
            status_code=302,
        )
    try:
        st = oauth.verify_state(state, provider.strip().lower())
        email = oauth.exchange_code_for_email(provider, code, base_url=base_url)
        client_ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (
            request.client.host if request.client else ""
        )
        user, _created = oauth.login_or_register_oauth_user(
            db,
            provider=provider.strip().lower(),
            email=email,
            client_ip=client_ip,
        )
        token, _ttl = create_user_token(user)
        next_path = st["next"]
        frag = f"oauth_token={quote(token)}&oauth_email={quote(user.email)}&oauth_provider={quote(provider)}"
        return RedirectResponse(url=f"{base_url}{next_path}#{frag}", status_code=302)
    except oauth.OAuthError as exc:
        return RedirectResponse(
            url=f"{base_url}/orders#oauth_error={quote(exc.message)}",
            status_code=302,
        )


@router.post("/sso-gateway")
def sso_gateway(
    payload: dict | None = None,
    user: User = Depends(require_user),
) -> dict:
    """Mint a signed one-click SSO jump URL into https://moliply.com/workspace for the logged-in .shop user."""
    import os
    import httpx

    body = payload or {}
    next_path = str(body.get("next_path") or "/workspace").strip()
    if not next_path.startswith("/"):
        next_path = "/workspace"

    remote_base = (os.environ.get("RELAY_BASE_URL") or "").strip().rstrip("/")
    remote_secret = (os.environ.get("RELAY_INTERNAL_SECRET") or "").strip()
    public_relay = (os.environ.get("PUBLIC_RELAY_URL") or "https://moliply.com").strip().rstrip("/")

    if remote_base and remote_secret:
        try:
            resp = httpx.post(
                f"{remote_base}/internal/sso/mint-ticket",
                headers={"X-Relay-Internal-Secret": remote_secret},
                json={"email": user.email, "next_path": next_path},
                timeout=8.0,
            )
            if resp.status_code < 300:
                data = resp.json()
                url = str(data.get("url") or "")
                if url:
                    return {"url": url, "sso": True, "email": user.email}
        except Exception:  # noqa: BLE001
            pass

    return {"url": f"{public_relay}{next_path}", "sso": False, "email": user.email}


@router.get("/my-relay-keys")
def my_relay_keys(user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    """List the logged-in user's moliply.com Relay API Keys and recent zero-content usage."""
    import os
    import httpx

    remote_base = (os.environ.get("RELAY_BASE_URL") or "").strip().rstrip("/")
    remote_secret = (os.environ.get("RELAY_INTERNAL_SECRET") or "").strip()
    if remote_base and remote_secret:
        try:
            resp = httpx.get(
                f"{remote_base}/internal/keys/by-email",
                params={"email": user.email},
                headers={"X-Relay-Internal-Secret": remote_secret},
                timeout=6.0,
            )
            if resp.status_code < 300:
                return resp.json()
        except Exception:  # noqa: BLE001
            pass

    keys = (
        db.query(RelayApiKey)
        .filter(RelayApiKey.owner_email == user.email)
        .order_by(RelayApiKey.id.desc())
        .all()
    )
    key_ids = [k.id for k in keys]
    recent_logs = []
    if key_ids:
        rows = (
            db.query(RelayUsageLog)
            .filter(RelayUsageLog.api_key_id.in_(key_ids))
            .order_by(RelayUsageLog.id.desc())
            .limit(20)
            .all()
        )
        recent_logs = [
            {
                "id": r.id,
                "model": r.model,
                "protocol": r.protocol,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "cache_read_tokens": r.cache_read_tokens,
                "cost_usd": float(r.cost_usd),
                "ttft_ms": r.ttft_ms,
                "status_code": r.status_code,
                "created_at": r.created_at.isoformat() + "Z",
            }
            for r in rows
        ]
    return {
        "api_base": "https://api.moliply.com",
        "keys": [
            {
                "id": k.id,
                "key_prefix": k.key_prefix,
                "label": k.label,
                "order_no": k.order_no,
                "credit_limit_usd": float(k.credit_limit_usd),
                "used_usd": float(k.used_usd),
                "remaining_usd": float(max(Decimal("0"), Decimal(k.credit_limit_usd) - Decimal(k.used_usd))),
                "rpm_limit": k.rpm_limit,
                "status": k.status,
                "expires_at": k.expires_at.isoformat() + "Z" if k.expires_at else None,
                "created_at": k.created_at.isoformat() + "Z",
            }
            for k in keys
        ],
        "recent_logs": recent_logs,
    }


@router.post("/my-relay-keys/split", status_code=201)
def split_my_relay_key(
    payload: dict,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict:
    """Allow a logged-in customer to allocate a dedicated sub-key from an existing active key's balance."""
    from app.relay import accounting

    source_id = int(payload.get("source_key_id") or 0)
    amount = Decimal(str(payload.get("amount_usd") or "0")).quantize(Decimal("0.000001"))
    label = str(payload.get("label") or "子项目 Key").strip()[:120]
    if amount < Decimal("0.50"):
        raise HTTPException(status_code=400, detail="子 Key 分配额度最低为 $0.50")

    src = (
        db.query(RelayApiKey)
        .filter(RelayApiKey.id == source_id, RelayApiKey.owner_email == user.email, RelayApiKey.status == "ACTIVE")
        .with_for_update()
        .first()
    )
    if src is None:
        raise HTTPException(status_code=404, detail="未找到可用的来源 Key")
    available = Decimal(src.credit_limit_usd) - Decimal(src.used_usd) - Decimal(src.reserved_usd)
    if available < amount:
        raise HTTPException(status_code=400, detail=f"来源 Key 可用余额不足（当前剩余 ${available:.2f}）")

    src.credit_limit_usd = Decimal(src.credit_limit_usd) - amount
    db.add(src)
    new_row, plaintext = accounting.issue_relay_key(
        db,
        credit_limit_usd=amount,
        label=label,
        owner_email=user.email,
        order_no=src.order_no,
        rpm_limit=src.rpm_limit,
    )
    db.commit()
    db.refresh(new_row)
    return {
        "key_id": new_row.id,
        "key_prefix": new_row.key_prefix,
        "plaintext_key": plaintext,
        "credit_limit_usd": float(new_row.credit_limit_usd),
    }


@router.post("/my-relay-keys/{key_id}/revoke")
def revoke_my_relay_key(
    key_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict:
    """Allow a logged-in customer to immediately revoke one of their own leaked API keys."""
    from app.relay import accounting

    row = (
        db.query(RelayApiKey)
        .filter(RelayApiKey.id == key_id, RelayApiKey.owner_email == user.email)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="未找到该 API Key")
    accounting.revoke_key(db, row.id)
    return {"revoked": row.id}


@router.post("/login")
@limiter.limit(settings.login_rate_limit)
def login(payload: UserLoginRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    try:
        user = accounts.authenticate_user(db, str(payload.email), payload.password)
    except accounts.AccountError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    token, ttl = create_user_token(user)
    return {
        "token": token,
        "expires_in": ttl,
        "email": user.email,
    }


@router.get("/me")
def me(user: User = Depends(require_user)) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "created_at": user.created_at.isoformat() + "Z",
        "last_login_at": user.last_login_at.isoformat() + "Z" if user.last_login_at else None,
    }


@router.post("/change-password")
@limiter.limit(settings.login_rate_limit)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        user = accounts.change_password(db, user, payload.old_password, payload.new_password)
    except accounts.AccountError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    token, ttl = create_user_token(user)
    return {"ok": True, "token": token, "expires_in": ttl}


@router.post("/forgot-password")
@limiter.limit(settings.login_rate_limit)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    try:
        accounts.request_password_reset(db, str(payload.email))
    except accounts.AccountError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return {
        "ok": True,
        "message": "如该邮箱已注册，6 位验证码已发送至您的邮箱（10 分钟内有效）",
    }


@router.post("/reset-password")
@limiter.limit(settings.login_rate_limit)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    try:
        user = accounts.reset_password_with_code(
            db, str(payload.email), payload.code, payload.new_password
        )
    except accounts.AccountError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    token, ttl = create_user_token(user)
    return {
        "ok": True,
        "token": token,
        "expires_in": ttl,
        "email": user.email,
    }
