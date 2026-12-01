"""Google & GitHub OAuth2 customer login service.

Security invariants:
- Signed HMAC-SHA256 `state` parameter with 10-minute TTL prevents CSRF.
- Open-redirect protection: `next` path must be a single-slash relative path.
- Strict verified-email requirement: unverified Google/GitHub emails are rejected.
- Final redirect delivers JWT via URL fragment (`#oauth_token=...`) so tokens
  never appear in server access logs or HTTP `Referer` headers.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AuditLog, User, utcnow
from app.services import accounts, runtime_settings as runtime

SUPPORTED_PROVIDERS = ("google", "github")
_STATE_TTL_SECONDS = 600


class OAuthError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _state_secret() -> bytes:
    seed = settings.secret_key or settings.admin_jwt_secret or "moliply-oauth-dev-state-key"
    return hashlib.sha256(f"moliply-oauth-state:{seed}".encode("utf-8")).digest()


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def _get_oauth_creds(provider: str) -> tuple[str, str]:
    p = provider.strip().lower()
    if p == "google":
        cid = str(runtime.get("google_oauth_client_id", "") or os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "")).strip()
        sec = str(runtime.get("google_oauth_client_secret", "") or os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "")).strip()
        return cid, sec
    if p == "github":
        cid = str(runtime.get("github_oauth_client_id", "") or os.environ.get("GITHUB_OAUTH_CLIENT_ID", "")).strip()
        sec = str(runtime.get("github_oauth_client_secret", "") or os.environ.get("GITHUB_OAUTH_CLIENT_SECRET", "")).strip()
        return cid, sec
    raise OAuthError("UNSUPPORTED_PROVIDER", f"不支持的登录方式: {provider}", 404)


def provider_status() -> dict[str, bool]:
    g_id, g_sec = _get_oauth_creds("google")
    gh_id, gh_sec = _get_oauth_creds("github")
    return {
        "google": bool(g_id and g_sec),
        "github": bool(gh_id and gh_sec),
        "email_register": True,
    }


def sanitize_next_path(next_path: str | None) -> str:
    cleaned = (next_path or "").strip()
    if not cleaned or not cleaned.startswith("/") or cleaned.startswith("//") or "\\" in cleaned:
        return "/orders"
    return cleaned[:200]


def create_state(provider: str, next_path: str) -> str:
    payload = {
        "p": provider,
        "n": sanitize_next_path(next_path),
        "nonce": secrets.token_urlsafe(12),
        "exp": int(time.time()) + _STATE_TTL_SECONDS,
    }
    body = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_state_secret(), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64url_encode(sig)}"


def verify_state(state_token: str, expected_provider: str) -> dict[str, Any]:
    raw = (state_token or "").strip()
    if "." not in raw:
        raise OAuthError("INVALID_STATE", "登录状态校验失败，请重新发起登录", 400)
    body, _, sig_b64 = raw.partition(".")
    expected_sig = hmac.new(_state_secret(), body.encode("ascii"), hashlib.sha256).digest()
    try:
        given_sig = _b64url_decode(sig_b64)
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise OAuthError("INVALID_STATE", "登录状态参数损坏", 400) from exc
    if not hmac.compare_digest(expected_sig, given_sig):
        raise OAuthError("INVALID_STATE", "登录状态签名无效", 400)
    if payload.get("p") != expected_provider:
        raise OAuthError("STATE_PROVIDER_MISMATCH", "登录渠道不匹配", 400)
    if int(payload.get("exp") or 0) <= int(time.time()):
        raise OAuthError("STATE_EXPIRED", "登录授权已超时，请重试", 400)
    return {"provider": expected_provider, "next": sanitize_next_path(payload.get("n"))}


def callback_url(provider: str, base_url: str | None = None) -> str:
    base = (base_url or settings.public_store_url or "http://localhost:8000").rstrip("/")
    return f"{base}/api/v1/auth/oauth/{provider}/callback"


def build_authorize_url(provider: str, *, next_path: str = "/orders", base_url: str | None = None) -> str:
    p = provider.strip().lower()
    client_id, client_secret = _get_oauth_creds(p)
    if not client_id or not client_secret:
        raise OAuthError("OAUTH_NOT_CONFIGURED", f"{p.title()} 登录尚未在后台配置 Client ID / Secret", 503)

    state = create_state(p, next_path)
    redir = callback_url(p, base_url=base_url)

    if p == "google":
        params = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": redir,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "prompt": "select_account",
            }
        )
        return f"https://accounts.google.com/o/oauth2/v2/auth?{params}"

    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redir,
            "scope": "read:user user:email",
            "state": state,
        }
    )
    return f"https://github.com/login/oauth/authorize?{params}"


def exchange_code_for_email(provider: str, code: str, *, base_url: str | None = None) -> str:
    """Exchange OAuth authorization code for a verified user email address."""
    p = provider.strip().lower()
    client_id, client_secret = _get_oauth_creds(p)
    if not client_id or not client_secret:
        raise OAuthError("OAUTH_NOT_CONFIGURED", f"{p.title()} OAuth 未配置", 503)
    if not (code or "").strip():
        raise OAuthError("MISSING_CODE", "缺少授权码 code", 400)

    redir = callback_url(p, base_url=base_url)

    with httpx.Client(timeout=12.0) as client:
        if p == "google":
            tok_resp = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": redir,
                },
            )
            if tok_resp.status_code >= 400:
                raise OAuthError("TOKEN_EXCHANGE_FAILED", "Google 授权换取令牌失败", 400)
            access_token = str(tok_resp.json().get("access_token") or "").strip()
            if not access_token:
                raise OAuthError("TOKEN_MISSING", "Google 未返回访问令牌", 400)
            info_resp = client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if info_resp.status_code >= 400:
                raise OAuthError("USERINFO_FAILED", "获取 Google 用户信息失败", 400)
            info = info_resp.json()
            email = accounts.normalize_email(str(info.get("email") or ""))
            if not email or not info.get("email_verified"):
                raise OAuthError("EMAIL_UNVERIFIED", "您的 Google 账号未验证邮箱，无法登录", 403)
            return email

        # GitHub
        tok_resp = client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code,
                "redirect_uri": redir,
            },
        )
        if tok_resp.status_code >= 400:
            raise OAuthError("TOKEN_EXCHANGE_FAILED", "GitHub 授权换取令牌失败", 400)
        access_token = str(tok_resp.json().get("access_token") or "").strip()
        if not access_token:
            raise OAuthError("TOKEN_MISSING", "GitHub 授权码无效或已过期", 400)

        emails_resp = client.get(
            "https://api.github.com/user/emails",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            },
        )
        if emails_resp.status_code >= 400:
            raise OAuthError("USERINFO_FAILED", "获取 GitHub 邮箱失败", 400)
        emails = emails_resp.json()
        if not isinstance(emails, list):
            raise OAuthError("USERINFO_FAILED", "GitHub 邮箱响应异常", 400)

        verified = [e for e in emails if isinstance(e, dict) and e.get("verified") and e.get("email")]
        primary = [e for e in verified if e.get("primary")]
        chosen = (primary or verified or [None])[0]
        if not chosen:
            raise OAuthError("EMAIL_UNVERIFIED", "您的 GitHub 账号没有已验证的邮箱", 403)
        return accounts.normalize_email(str(chosen["email"]))


def login_or_register_oauth_user(
    db: Session,
    *,
    provider: str,
    email: str,
    client_ip: str = "",
) -> tuple[User, bool]:
    """Find or create a MOLIPLY User by verified OAuth email."""
    normalized = accounts.normalize_email(email)
    now = utcnow()
    user = accounts.find_user(db, normalized)
    created = False
    if user is None:
        user = User(
            email=normalized,
            password_hash=accounts.hash_password(secrets.token_urlsafe(24)),
            token_version=0,
            last_login_at=now,
        )
        db.add(user)
        db.flush()
        created = True
    else:
        user.last_login_at = now
        db.add(user)

    db.add(
        AuditLog(
            actor=normalized[:64],
            action=f"auth.oauth_{provider}",
            entity_type="user",
            entity_id=str(user.id),
            detail=f"provider={provider} created={created}",
            ip=client_ip[:45],
        )
    )
    db.commit()
    db.refresh(user)
    return user, created
