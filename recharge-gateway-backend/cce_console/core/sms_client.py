"""Automated US Non-VoIP SMS verification client for CCE Claude signups.

Bridges CCE's account registration flow with MOLIPLY's Non-VoIP SMS providers
(SMSPool and 5sim). When ``claude.ai`` prompts for phone verification after the
email OTP step, CCE automatically leases a US physical-carrier number, submits
it, polls for the 6-digit SMS code, and cancels/refunds the number if no SMS
arrives within the window.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
import os
import re
from typing import Any

import httpx

logger = logging.getLogger("cce.sms")

OTP_RE = re.compile(r"(?<!\d)(\d{6})(?!\d)")


@dataclass
class SmsLease:
    provider: str  # "herosms" | "smspool" | "fivesim"
    order_id: str
    phone: str  # E.164 or 10-digit US number


HEROSMS_SERVICES = {
    "claude": "acz",
    "anthropic": "acz",
    "openai": "dr",
    "chatgpt": "dr",
    "google": "go",
    "apple": "wx",
    "telegram": "tg",
}


def _herosms_key() -> str:
    key = (os.environ.get("HEROSMS_API_KEY") or "").strip()
    if key:
        return key
    try:
        from app.services import runtime_settings as runtime

        return (runtime.get("herosms_api_key", "") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _herosms_endpoint() -> str:
    url = (os.environ.get("HEROSMS_API_BASE") or "").strip()
    if url:
        return url
    try:
        from app.services import runtime_settings as runtime

        cfg = (runtime.get("herosms_api_base", "") or "").strip()
        if cfg:
            return cfg
    except Exception:  # noqa: BLE001
        pass
    return "https://hero-sms.com/stubs/handler_api.php"


def _smspool_key() -> str:
    key = (os.environ.get("SMSPOOL_API_KEY") or "").strip()
    if key:
        return key
    try:
        from app.services import runtime_settings as runtime

        return (runtime.get("smspool_api_key", "") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _fivesim_key() -> str:
    key = (os.environ.get("FIVESIM_API_KEY") or "").strip()
    if key:
        return key
    try:
        from app.services import runtime_settings as runtime

        return (runtime.get("fivesim_api_key", "") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _preferred_order() -> list[str]:
    base = ["herosms", "smspool", "fivesim"]
    try:
        from app.services import runtime_settings as runtime

        pref = (runtime.get("sms_default_provider", "") or "").strip().lower()
        if pref in base:
            return [pref] + [p for p in base if p != pref]
    except Exception:  # noqa: BLE001
        pass
    return base


def sms_configured() -> bool:
    return bool(_herosms_key() or _smspool_key() or _fivesim_key())


def _normalize_us_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 11 and digits.startswith("1"):
        return digits[1:]
    return digits


async def lease_us_number(service: str = "claude") -> SmsLease | None:
    """Lease one US Non-VoIP phone number from Hero-SMS, SMSPool, or 5sim."""
    for provider in _preferred_order():
        if provider == "herosms":
            herosms = _herosms_key()
            if not herosms:
                continue
            try:
                svc_code = HEROSMS_SERVICES.get(service.lower(), service)
                async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
                    resp = await client.get(
                        _herosms_endpoint(),
                        params={
                            "api_key": herosms,
                            "action": "getNumberV2",
                            "service": svc_code,
                            "country": "187",  # USA Physical (Non-VoIP)
                        },
                    )
                if resp.status_code < 400:
                    text = (resp.text or "").strip()
                    if text.startswith("{"):
                        body = resp.json()
                        order_id = body.get("activationId") or body.get("id")
                        number = body.get("phoneNumber") or body.get("phone")
                        if order_id and number:
                            return SmsLease("herosms", str(order_id), _normalize_us_phone(str(number)))
                    elif text.startswith("ACCESS_NUMBER:"):
                        parts = text.split(":", 2)
                        if len(parts) == 3 and parts[1] and parts[2]:
                            return SmsLease("herosms", parts[1].strip(), _normalize_us_phone(parts[2]))
            except Exception:  # noqa: BLE001
                logger.warning("Hero-SMS lease failed; checking fallback", exc_info=False)

        elif provider == "smspool":
            smspool = _smspool_key()
            if not smspool:
                continue
            try:
                async with httpx.AsyncClient(base_url="https://api.smspool.net", timeout=20.0) as client:
                    resp = await client.post(
                        "/purchase/sms",
                        data={"key": smspool, "country": "US", "service": service, "quantity": 1},
                    )
                if resp.status_code < 400:
                    body = resp.json()
                    order_id = body.get("order_id") or body.get("orderid")
                    number = body.get("number") or body.get("phonenumber")
                    if order_id and number:
                        return SmsLease("smspool", str(order_id), _normalize_us_phone(str(number)))
            except Exception:  # noqa: BLE001
                logger.warning("SMSPool lease failed; checking fallback", exc_info=False)

        elif provider == "fivesim":
            fivesim = _fivesim_key()
            if not fivesim:
                continue
            try:
                async with httpx.AsyncClient(base_url="https://5sim.net/v1", timeout=20.0) as client:
                    resp = await client.get(
                        f"/user/buy/activation/usa/any/{service}",
                        headers={"Authorization": f"Bearer {fivesim}", "Accept": "application/json"},
                    )
                if resp.status_code < 400:
                    body = resp.json()
                    order_id = body.get("id")
                    number = body.get("phone")
                    if order_id and number:
                        return SmsLease("fivesim", str(order_id), _normalize_us_phone(str(number)))
            except Exception:  # noqa: BLE001
                logger.warning("5sim lease failed", exc_info=False)
    return None


async def poll_sms_code(lease: SmsLease, *, timeout_seconds: int = 110, interval: float = 4.0) -> str | None:
    """Poll the leased number until a 6-digit OTP arrives or timeout expires."""
    loops = max(1, int(timeout_seconds / max(1.0, interval)))
    for _ in range(loops):
        await asyncio.sleep(interval)
        try:
            if lease.provider == "herosms":
                async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                    resp = await client.get(
                        _herosms_endpoint(),
                        params={"api_key": _herosms_key(), "action": "getStatus", "id": lease.order_id},
                    )
                if resp.status_code < 400:
                    text = (resp.text or "").strip()
                    if text.startswith("STATUS_OK:"):
                        _, payload = text.split(":", 1)
                        match = OTP_RE.search(payload)
                        if match:
                            return match.group(1)
                    elif text.startswith("{"):
                        body = resp.json()
                        sms_obj = body.get("sms") or {}
                        raw_msg = str(sms_obj.get("code") or sms_obj.get("text") or "")
                        match = OTP_RE.search(raw_msg)
                        if match:
                            return match.group(1)
            elif lease.provider == "smspool":
                async with httpx.AsyncClient(base_url="https://api.smspool.net", timeout=15.0) as client:
                    resp = await client.post(
                        "/sms/check",
                        data={"key": _smspool_key(), "orderid": lease.order_id},
                    )
                if resp.status_code < 400:
                    body = resp.json()
                    text = str(body.get("sms") or body.get("code") or "")
                    match = OTP_RE.search(text)
                    if match:
                        return match.group(1)
            elif lease.provider == "fivesim":
                async with httpx.AsyncClient(base_url="https://5sim.net/v1", timeout=15.0) as client:
                    resp = await client.get(
                        f"/user/check/{lease.order_id}",
                        headers={"Authorization": f"Bearer {_fivesim_key()}", "Accept": "application/json"},
                    )
                if resp.status_code < 400:
                    body = resp.json()
                    for msg in body.get("sms") or []:
                        text = str(msg.get("code") or msg.get("text") or "")
                        match = OTP_RE.search(text)
                        if match:
                            return match.group(1)
        except Exception:  # noqa: BLE001
            continue
    return None


async def cancel_lease(lease: SmsLease) -> None:
    """Return an unused phone number to the supplier so no balance is lost."""
    try:
        if lease.provider == "herosms":
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                await client.get(
                    _herosms_endpoint(),
                    params={
                        "api_key": _herosms_key(),
                        "action": "setStatus",
                        "status": 8,
                        "id": lease.order_id,
                    },
                )
        elif lease.provider == "smspool":
            async with httpx.AsyncClient(base_url="https://api.smspool.net", timeout=15.0) as client:
                await client.post("/sms/cancel", data={"key": _smspool_key(), "orderid": lease.order_id})
        elif lease.provider == "fivesim":
            async with httpx.AsyncClient(base_url="https://5sim.net/v1", timeout=15.0) as client:
                await client.get(
                    f"/user/cancel/{lease.order_id}",
                    headers={"Authorization": f"Bearer {_fivesim_key()}", "Accept": "application/json"},
                )
    except Exception:  # noqa: BLE001
        pass
