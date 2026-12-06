"""One-click CCE → `moliply.com` (`owner-subscriptions`) sync bridge.

Pushes a ready Claude / ChatGPT / Gemini subscription account from CCE into the
standalone `moliply-relay` pool *together with* its pinned residential proxy,
enforcing the anti-ban triad:
  1. Egress IP parity: Relay requests and token refreshes exit through the
     exact residential proxy that registered and warmed up the account.
  2. Datacenter guard: refuses to push accounts whose proxy resolved to a
     datacenter/cloud ASN unless explicitly overridden.
  3. Bus-sharing guard: defaults to `max_concurrency=1` and 30-minute sticky
     sessions (`sticky_ttl_seconds=1800`).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from typing import Any

import httpx

from core.crypto import decrypt_blob
from core.providers import RELAY_PROVIDER_KEY, normalize_provider
from core.providers.claude import extract_claude_oauth_from_archive
from core.proxy_inspector import is_datacenter_or_dirty_isp
from db.database import Database


class RelayBridgeError(RuntimeError):
    pass


def relay_bridge_config() -> tuple[str, str]:
    base = (
        os.environ.get("CCE_RELAY_BASE_URL")
        or os.environ.get("RELAY_BASE_URL")
        or "https://moliply.com"
    ).strip().rstrip("/")
    secret = (os.environ.get("RELAY_INTERNAL_SECRET") or "").strip()
    return base, secret


def extract_profile_oauth_payload(profile: dict[str, Any], *, email: str = "") -> dict[str, Any]:
    """Unseal normalized OAuth tokens from `oauth_tokens_enc` or `.claude` archive."""
    profile_id = str(profile["profile_id"])
    provider = normalize_provider(profile.get("provider") or "claude")

    oauth_blob = profile.get("oauth_tokens_enc")
    if oauth_blob and len(oauth_blob) > 1:
        raw = decrypt_blob(oauth_blob, associated=profile_id.encode())
        data = json.loads(raw.decode("utf-8"))
        if isinstance(data, dict) and (data.get("refresh_token") or data.get("access_token")):
            expires_in = int(data.get("expires_in") or 3600)
            exp_ms = data.get("expires_at_ms")
            if isinstance(exp_ms, (int, float)) and exp_ms > 0:
                rem = int((exp_ms / 1000.0) - datetime.now(timezone.utc).timestamp())
                expires_in = max(300, rem)
            return {
                "provider": RELAY_PROVIDER_KEY[provider],
                "profile_id": profile_id,
                "email": email or str(data.get("email") or ""),
                "access_token": str(data.get("access_token") or ""),
                "refresh_token": str(data.get("refresh_token") or ""),
                "expires_in": expires_in,
                "scope": str(data.get("scope") or ""),
                "project": str(data.get("project") or ""),
            }

    claude_blob = profile.get("claude_credentials_enc")
    if provider == "claude" and claude_blob and len(claude_blob) > 1:
        extracted = extract_claude_oauth_from_archive(claude_blob, profile_id=profile_id)
        if extracted is not None:
            expires_in = 3600
            exp_ms = extracted.get("expires_at_ms")
            if isinstance(exp_ms, (int, float)) and exp_ms > 0:
                rem = int((exp_ms / 1000.0) - datetime.now(timezone.utc).timestamp())
                expires_in = max(300, rem)
            return {
                "provider": "anthropic",
                "profile_id": profile_id,
                "email": email,
                "access_token": str(extracted.get("access_token") or ""),
                "refresh_token": str(extracted.get("refresh_token") or ""),
                "expires_in": expires_in,
                "scope": str(extracted.get("scope") or ""),
                "project": "",
            }

    raise RelayBridgeError(f"账号 {profile_id} ({provider}) 尚未提取可用的 OAuth 凭证，请先执行「同步凭证」")


async def push_profile_to_relay(
    db: Database,
    profile_id: str,
    *,
    group_slug: str = "owner-subscriptions",
    activate: bool = True,
    allow_datacenter_proxy: bool = False,
    max_concurrency: int = 1,
    sticky_ttl_seconds: int = 1800,
) -> dict[str, Any]:
    """Push one CCE profile + its pinned residential proxy to `moliply.com`."""
    base_url, secret = relay_bridge_config()
    if not secret:
        raise RelayBridgeError("未配置 RELAY_INTERNAL_SECRET，无法向 moliply.com 安全推送账号")

    profile = await db.get_profile(profile_id)
    if profile is None:
        raise RelayBridgeError(f"profile 不存在：{profile_id}")

    proxy_url = str(profile.get("upstream_proxy_url") or "").strip()
    if not proxy_url:
        raise RelayBridgeError(f"防封拦截：{profile_id} 未绑定静态住宅代理，禁止裸连推入中转站")

    if not allow_datacenter_proxy:
        geo = await db.get_profile_geo(profile_id)
        dirty, reason = is_datacenter_or_dirty_isp(geo)
        if dirty:
            raise RelayBridgeError(f"防封拦截：{reason}，请先更换为纯净住宅代理再推入 moliply.com")

    job = await db.fetch_one("SELECT email FROM account_jobs WHERE profile_id = ?", (profile_id,))
    email = str(job["email"]) if job and job.get("email") else ""

    oauth_data = extract_profile_oauth_payload(profile, email=email)
    body = {
        **oauth_data,
        "proxy_url": proxy_url,
        "group_slug": group_slug,
        "activate": activate,
        "max_concurrency": max(1, int(max_concurrency)),
        "sticky_ttl_seconds": max(60, int(sticky_ttl_seconds)),
    }

    try:
        async with httpx.AsyncClient(timeout=15.0, trust_env=False) as client:
            resp = await client.post(
                f"{base_url}/internal/cce/sync-subscription",
                json=body,
                headers={"X-Relay-Internal-Secret": secret, "Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        raise RelayBridgeError(f"连接 moliply.com 失败：{exc}") from exc

    if not resp.is_success:
        detail = resp.text[:240]
        try:
            detail = str(resp.json().get("detail") or detail)
        except ValueError:
            pass
        raise RelayBridgeError(f"moliply.com 拒绝入池 (HTTP {resp.status_code})：{detail}")

    result = resp.json()
    channel_id = result.get("channel_id")
    if isinstance(channel_id, int):
        await db.mark_relay_synced(profile_id, channel_id)
    return result


async def push_all_ready_to_relay(
    db: Database,
    *,
    provider: str | None = None,
    group_slug: str = "owner-subscriptions",
    activate: bool = True,
) -> dict[str, Any]:
    """Batch-push all IDLE profiles with credentials that haven't been synced yet."""
    norm_prov = normalize_provider(provider) if provider else None
    rows = await db.list_profiles(status="IDLE", provider=norm_prov)
    pushed: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for row in rows:
        pid = str(row["profile_id"])
        has_cred = bool(
            (row.get("oauth_tokens_enc") and len(row["oauth_tokens_enc"]) > 1)
            or (row.get("claude_credentials_enc") and len(row["claude_credentials_enc"]) > 1)
        )
        if not has_cred:
            continue
        try:
            res = await push_profile_to_relay(
                db,
                pid,
                group_slug=group_slug,
                activate=activate,
            )
            pushed.append({"profile_id": pid, "channel_id": res.get("channel_id"), "provider": row.get("provider", "claude")})
        except RelayBridgeError as exc:
            skipped.append({"profile_id": pid, "reason": str(exc)})
    return {"pushed_count": len(pushed), "pushed": pushed, "skipped": skipped}
