"""Unified Ops Alert Dispatcher (Telegram Bot + Generic Webhook).

Features:
- Zero-dependency HTTP delivery via httpx (sync, short timeout, never blocks callers).
- Cooldown deduplication (`dedup_key`) so flapping proxies or bursts never spam.
- Reads credentials from runtime settings (DB-backed) with env-var fallback:
    * `alert_telegram_bot_token` / `ALERT_TELEGRAM_BOT_TOKEN`
    * `alert_telegram_chat_id`   / `ALERT_TELEGRAM_CHAT_ID`
    * `alert_webhook_url`        / `ALERT_WEBHOOK_URL`
"""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_DEDUP_LOCK = threading.Lock()
_DEDUP_UNTIL: dict[str, float] = {}


def _get_setting(key: str, env_name: str) -> str:
    try:
        from app.services.runtime_settings import get_runtime_setting

        val = get_runtime_setting(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    except Exception:  # noqa: BLE001
        pass
    return (os.environ.get(env_name) or "").strip()


def reset_dedup_cache() -> None:
    """Clear cooldown deduplication state (for unit tests)."""
    with _DEDUP_LOCK:
        _DEDUP_UNTIL.clear()


def _should_suppress(dedup_key: str | None, cooldown_seconds: int) -> bool:
    if not dedup_key or cooldown_seconds <= 0:
        return False
    now = time.monotonic()
    with _DEDUP_LOCK:
        until = _DEDUP_UNTIL.get(dedup_key, 0.0)
        if until > now:
            return True
        _DEDUP_UNTIL[dedup_key] = now + cooldown_seconds
        return False


def alert_channels_status() -> dict[str, Any]:
    tg_token = _get_setting("alert_telegram_bot_token", "ALERT_TELEGRAM_BOT_TOKEN")
    tg_chat = _get_setting("alert_telegram_chat_id", "ALERT_TELEGRAM_CHAT_ID")
    webhook = _get_setting("alert_webhook_url", "ALERT_WEBHOOK_URL")
    return {
        "telegram_configured": bool(tg_token and tg_chat),
        "webhook_configured": bool(webhook),
        "any_configured": bool((tg_token and tg_chat) or webhook),
    }


def send_ops_alert(
    title: str,
    message: str,
    *,
    severity: str = "info",
    dedup_key: str | None = None,
    cooldown_seconds: int = 300,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Send an ops alert to all configured channels (Telegram + generic Webhook).

    Never raises on network errors; returns a structured delivery report.
    """
    if _should_suppress(dedup_key, cooldown_seconds):
        return {"sent": False, "suppressed": True, "channels": {}}

    tg_token = _get_setting("alert_telegram_bot_token", "ALERT_TELEGRAM_BOT_TOKEN")
    tg_chat = _get_setting("alert_telegram_chat_id", "ALERT_TELEGRAM_CHAT_ID")
    webhook_url = _get_setting("alert_webhook_url", "ALERT_WEBHOOK_URL")

    if not ((tg_token and tg_chat) or webhook_url):
        return {"sent": False, "suppressed": False, "reason": "no_channels_configured", "channels": {}}

    badge = {"critical": "🚨", "warning": "⚠️", "info": "ℹ️"}.get(severity.lower(), "🔔")
    text_lines = [f"{badge} [MOLIPLY] {title}", message]
    if metadata:
        meta_str = " · ".join(f"{k}={v}" for k, v in metadata.items() if v is not None and str(v) != "")
        if meta_str:
            text_lines.append(meta_str)
    formatted_text = "\n".join(text_lines)

    results: dict[str, Any] = {}
    any_ok = False

    if tg_token and tg_chat:
        try:
            url = f"https://api.telegram.org/bot{tg_token}/sendMessage"
            resp = httpx.post(
                url,
                json={"chat_id": tg_chat, "text": formatted_text, "disable_web_page_preview": True},
                timeout=6.0,
            )
            ok = 200 <= resp.status_code < 300
            results["telegram"] = {"ok": ok, "status_code": resp.status_code}
            any_ok = any_ok or ok
        except Exception as exc:  # noqa: BLE001
            logger.warning("Telegram ops alert failed: %s", exc)
            results["telegram"] = {"ok": False, "error": str(exc)[:120]}

    if webhook_url:
        try:
            payload = {
                "service": "moliply",
                "severity": severity,
                "title": title,
                "message": message,
                "text": formatted_text,
                "metadata": metadata or {},
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            resp = httpx.post(webhook_url, json=payload, timeout=6.0)
            ok = 200 <= resp.status_code < 300
            results["webhook"] = {"ok": ok, "status_code": resp.status_code}
            any_ok = any_ok or ok
        except Exception as exc:  # noqa: BLE001
            logger.warning("Webhook ops alert failed: %s", exc)
            results["webhook"] = {"ok": False, "error": str(exc)[:120]}

    return {"sent": any_ok, "suppressed": False, "channels": results}
