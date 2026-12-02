"""Upstream SMS number providers.

Both drivers answer the same three questions — lease a number, has the OTP
arrived, cancel and get the money back — so the service layer never branches on
supplier. Only the provider's own vocabulary differs, and each driver owns that
translation.

Cancellation is the load-bearing call: it is what makes "no code arrived" free
for the customer *and* for the shop, so every terminal failure path calls it.
"""

from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import httpx

from app.services import runtime_settings as runtime

logger = logging.getLogger(__name__)

# 4-8 digits, not part of a longer number and not a currency/amount.
OTP_PATTERN = re.compile(r"(?<!\d)(\d{4,8})(?!\d)")
# Numbers like "2026" or "100" show up in receipts; an OTP is 4-8 digits and
# this is only a last-resort filter after the pattern match.
WEAK_CODES = {"0000", "1111", "2024", "2025", "2026", "1234"}


class SmsProviderError(Exception):
    """A supplier-side failure. ``transient`` marks retry-worthy conditions."""

    def __init__(self, code: str, message: str, transient: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.transient = transient


class NoNumbersAvailable(SmsProviderError):
    def __init__(self, message: str = "该地区暂无可用号码") -> None:
        super().__init__("NO_NUMBERS", message)


@dataclass
class LeasedNumber:
    upstream_order_id: str
    phone_number: str
    provider: str
    raw: dict = field(default_factory=dict)


@dataclass
class ReceivedSms:
    """One poll result. ``code`` is set only when a plausible OTP was parsed."""

    arrived: bool
    code: str | None = None
    text: str = ""


def extract_otp(text: str) -> str | None:
    """Pull the most likely verification code out of a message body.

    The *last* strong match wins: senders usually lead with "your code is" and
    trail with the code, while leading numbers are often amounts or references.
    """
    if not text:
        return None
    matches = [match.group(1) for match in OTP_PATTERN.finditer(text)]
    if not matches:
        return None
    for candidate in reversed(matches):
        if candidate not in WEAK_CODES:
            return candidate
    return matches[-1]


class BaseSMSProvider(ABC):
    """Contract every upstream must satisfy."""

    name: str = "base"

    @abstractmethod
    def configured(self) -> bool:
        """True when credentials are present; the router skips unconfigured ones."""

    @abstractmethod
    def lease_number(self, service: str, country: str) -> LeasedNumber:
        """Buy one number. Raises :class:`NoNumbersAvailable` when the pool is dry."""

    @abstractmethod
    def poll_code(self, lease: LeasedNumber) -> ReceivedSms:
        """Check once, never block. Returns ``arrived=False`` while waiting."""

    @abstractmethod
    def cancel(self, lease: LeasedNumber) -> bool:
        """Return the number and refund the balance. Idempotent.

        Returns whether the supplier accepted it. A failure here is logged but
        must never break the customer's number change.
        """

    def _client(self, base: str, timeout: float = 20.0) -> httpx.Client:
        return httpx.Client(base_url=base.rstrip("/"), timeout=timeout)


# ---------------------------------------------------------------------------
# SMSPool
# ---------------------------------------------------------------------------


class SMSPoolProvider(BaseSMSProvider):
    """https://api.smspool.net — form-encoded, money per activation."""

    name = "smspool"
    BASE = "https://api.smspool.net"

    def __init__(self) -> None:
        self.api_key = runtime.get("smspool_api_key", "").strip()

    def configured(self) -> bool:
        return bool(self.api_key)

    def _request(self, path: str, data: dict) -> dict:
        payload = {**data, "key": self.api_key}
        try:
            with self._client(self.BASE) as client:
                response = client.post(path, data=payload)
        except httpx.HTTPError as exc:
            raise SmsProviderError("SMS_NETWORK", "接码上游网络异常", transient=True) from exc
        if response.status_code >= 500:
            raise SmsProviderError("SMS_UPSTREAM_DOWN", "接码上游暂时不可用", transient=True)
        if response.status_code >= 400:
            raise SmsProviderError("SMS_UPSTREAM_REJECTED", "接码上游拒绝了请求")
        try:
            body = response.json()
        except ValueError as exc:
            raise SmsProviderError("SMS_BAD_RESPONSE", "接码上游返回非 JSON") from exc
        if not isinstance(body, dict):
            raise SmsProviderError("SMS_BAD_RESPONSE", "接码上游返回结构异常")
        if str(body.get("success", 1)) == "0" or body.get("error"):
            message = str(body.get("message") or body.get("error") or "")
            if "out of stock" in message.lower() or "no numbers" in message.lower():
                raise NoNumbersAvailable()
            raise SmsProviderError("SMS_UPSTREAM_REJECTED", message or "接码上游拒绝了请求")
        return body

    def lease_number(self, service: str, country: str) -> LeasedNumber:
        body = self._request(
            "/purchase/sms",
            {"country": country, "service": service, "quantity": 1},
        )
        order_id = body.get("order_id") or body.get("orderid")
        number = body.get("number") or body.get("phonenumber")
        if order_id is None or not number:
            raise SmsProviderError("SMS_BAD_RESPONSE", "接码上游未返回号码")
        return LeasedNumber(
            upstream_order_id=str(order_id),
            phone_number=str(number),
            provider=self.name,
            raw=body,
        )

    def poll_code(self, lease: LeasedNumber) -> ReceivedSms:
        body = self._request("/sms/check", {"orderid": lease.upstream_order_id})
        status = str(body.get("status", "")).lower()
        text = str(body.get("sms") or body.get("code") or "")
        if status in {"3", "complete", "completed"} and text:
            return ReceivedSms(True, extract_otp(text), text)
        if text and status not in {"1", "pending", "waiting"}:
            # Some suppliers hand the message over before flipping status.
            return ReceivedSms(True, extract_otp(text), text)
        return ReceivedSms(False)

    def cancel(self, lease: LeasedNumber) -> bool:
        try:
            self._request("/sms/cancel", {"orderid": lease.upstream_order_id})
            return True
        except SmsProviderError as exc:
            logger.warning("SMSPool cancel failed for %s: %s", lease.upstream_order_id, exc.code)
            return False


# ---------------------------------------------------------------------------
# 5sim
# ---------------------------------------------------------------------------


class FiveSimProvider(BaseSMSProvider):
    """https://5sim.net/v1 — bearer token, JSON, explicit Non-VoIP operator."""

    name = "fivesim"
    BASE = "https://5sim.net/v1"
    # 5sim exposes `any`; it resolves to a real mobile operator (Non-VoIP)
    # rather than a virtual range, which is what the storefront sells.
    OPERATOR = "any"

    # 5sim uses lowercase country names rather than ISO-2 codes.
    COUNTRY_SLUGS: dict[str, str] = {
        "US": "usa",
        "GB": "england",
        "UK": "england",
        "PH": "philippines",
        "CA": "canada",
        "DE": "germany",
        "FR": "france",
        "NL": "netherlands",
        "AU": "australia",
        "JP": "japan",
        "SG": "singapore",
        "HK": "hongkong",
        "MY": "malaysia",
        "ID": "indonesia",
        "TH": "thailand",
        "VN": "vietnam",
    }

    def __init__(self) -> None:
        self.api_key = runtime.get("fivesim_api_key", "").strip()

    def configured(self) -> bool:
        return bool(self.api_key)

    def _request(self, method: str, path: str) -> dict:
        headers = {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}
        try:
            with self._client(self.BASE) as client:
                response = client.request(method, path, headers=headers)
        except httpx.HTTPError as exc:
            raise SmsProviderError("SMS_NETWORK", "接码上游网络异常", transient=True) from exc
        if response.status_code == 404:
            raise NoNumbersAvailable()
        if response.status_code == 402:
            try:
                from app.services import feishu

                feishu.dispatch_event(
                    "system.error",
                    "MOLIPLY 5sim 接码上游余额不足",
                    {"上游": "fivesim", "路径": path},
                    severity="error",
                    link_path="/admin/settings",
                )
            except Exception:  # noqa: BLE001
                pass
            raise SmsProviderError("SMS_LOW_BALANCE", "接码上游余额不足")
        if response.status_code >= 500:
            raise SmsProviderError("SMS_UPSTREAM_DOWN", "接码上游暂时不可用", transient=True)
        if response.status_code >= 400:
            raise SmsProviderError("SMS_UPSTREAM_REJECTED", "接码上游拒绝了请求")
        try:
            body = response.json()
        except ValueError as exc:
            raise SmsProviderError("SMS_BAD_RESPONSE", "接码上游返回非 JSON") from exc
        if not isinstance(body, dict):
            raise SmsProviderError("SMS_BAD_RESPONSE", "接码上游返回结构异常")
        if body.get("error"):
            raise SmsProviderError("SMS_UPSTREAM_REJECTED", str(body["error"]))
        return body

    def lease_number(self, service: str, country: str) -> LeasedNumber:
        slug = self.COUNTRY_SLUGS.get(country.upper(), country.lower())
        body = self._request(
            "GET", f"/user/buy/activation/{slug}/{self.OPERATOR}/{service}"
        )
        order_id = body.get("id")
        number = body.get("phone")
        if order_id is None or not number:
            raise SmsProviderError("SMS_BAD_RESPONSE", "接码上游未返回号码")
        return LeasedNumber(
            upstream_order_id=str(order_id),
            phone_number="+" + str(number).lstrip("+"),
            provider=self.name,
            raw=body,
        )

    def poll_code(self, lease: LeasedNumber) -> ReceivedSms:
        body = self._request("GET", f"/user/check/{lease.upstream_order_id}")
        sms = body.get("sms")
        if isinstance(sms, list) and sms:
            # Newest message last; take the last one carrying any text.
            for entry in reversed(sms):
                text = str((entry or {}).get("text") or "").strip()
                if text:
                    return ReceivedSms(True, extract_otp(text), text)
        status = str(body.get("status", "")).lower()
        if status in {"canceled", "cancelled", "expired", "finished", "complete"}:
            return ReceivedSms(False)
        return ReceivedSms(False)

    def cancel(self, lease: LeasedNumber) -> bool:
        try:
            self._request("GET", f"/user/cancel/{lease.upstream_order_id}")
            return True
        except SmsProviderError as exc:
            logger.warning("5sim cancel failed for %s: %s", lease.upstream_order_id, exc.code)
            return False


# ---------------------------------------------------------------------------
# Hero-SMS (SMS-Activate compatible handler_api.php protocol)
# ---------------------------------------------------------------------------


class HeroSMSProvider(BaseSMSProvider):
    """https://hero-sms.com/stubs/handler_api.php — SMS-Activate compatible API.

    Supports both V2 JSON payloads (``getNumberV2``) and classic colon-delimited
    plain-text responses (``ACCESS_NUMBER``, ``STATUS_OK``, ``ACCESS_BALANCE``),
    plus Hero-SMS's JSON error envelopes (e.g. ``{"title": "BAD_KEY"}``).
    """

    name = "herosms"
    DEFAULT_ENDPOINT = "https://hero-sms.com/stubs/handler_api.php"

    # Authoritative numeric Country IDs from Hero-SMS ?action=getCountries.
    # 187 is USA Physical (Non-VoIP) — required for Claude / OpenAI / Google.
    COUNTRY_IDS: dict[str, str] = {
        "US": "187",
        "GB": "16",
        "UK": "16",
        "PH": "4",
        "CA": "36",
        "DE": "43",
        "FR": "78",
        "NL": "48",
        "AU": "175",
        "JP": "182",
        "SG": "196",
        "HK": "14",
        "MY": "7",
        "ID": "6",
        "TH": "52",
        "VN": "10",
    }

    def __init__(self) -> None:
        self.api_key = runtime.get("herosms_api_key", "").strip()
        raw_base = runtime.get("herosms_api_base", "").strip()
        self.endpoint = raw_base or self.DEFAULT_ENDPOINT
        self.max_price = runtime.get_float("herosms_max_price", 0.0)

    def configured(self) -> bool:
        return bool(self.api_key)

    def _notify_low_balance(self, action: str) -> None:
        try:
            from app.services import feishu

            feishu.dispatch_event(
                "system.error",
                "MOLIPLY Hero-SMS 接码上游余额不足",
                {"上游": self.name, "动作": action},
                severity="error",
                link_path="/admin/settings",
            )
        except Exception:  # noqa: BLE001
            pass

    def _raise_for_token(self, token: str, detail: str = "", action: str = "") -> None:
        code = token.strip().upper()
        msg = (detail or token).strip()
        if code in {
            "NO_NUMBERS",
            "WRONG_MAX_PRICE",
            "NO_CHANNELS",
            "OPERATORS_NOT_FOUND",
        }:
            raise NoNumbersAvailable()
        if code in {"NO_BALANCE", "NO_BALANCE_FORWARD"}:
            self._notify_low_balance(action)
            raise SmsProviderError("SMS_LOW_BALANCE", "Hero-SMS 账户余额不足")
        if code in {"BAD_KEY", "NO_KEY", "ERROR_API"}:
            raise SmsProviderError("SMS_BAD_KEY", "Hero-SMS API Key 无效或未授权")
        if code in {
            "TOO_MANY_ACTIVE_RENTALS",
            "ERROR_SQL",
            "SQL_ERROR",
            "BANNED",
            "SERVER_ERROR",
        }:
            raise SmsProviderError("SMS_UPSTREAM_DOWN", msg or "Hero-SMS 上游繁忙", transient=True)
        raise SmsProviderError("SMS_UPSTREAM_REJECTED", msg or f"Hero-SMS 拒绝请求 ({code})")

    def _request_raw(self, params: dict[str, object]) -> tuple[str, dict | None]:
        query = {k: str(v) for k, v in params.items() if v is not None and str(v) != ""}
        query["api_key"] = self.api_key
        action = str(query.get("action", ""))
        try:
            with httpx.Client(timeout=20.0, follow_redirects=True) as client:
                response = client.get(self.endpoint, params=query)
        except httpx.HTTPError as exc:
            raise SmsProviderError("SMS_NETWORK", "Hero-SMS 接码上游网络异常", transient=True) from exc

        text = (response.text or "").strip()
        parsed_json: dict | None = None
        if text.startswith("{"):
            try:
                maybe = response.json()
                if isinstance(maybe, dict):
                    parsed_json = maybe
            except ValueError:
                parsed_json = None

        if response.status_code >= 500:
            raise SmsProviderError("SMS_UPSTREAM_DOWN", "Hero-SMS 接码上游暂时不可用", transient=True)

        if parsed_json is not None:
            err_token = str(
                parsed_json.get("title")
                or parsed_json.get("error")
                or parsed_json.get("code")
                or ""
            ).strip()
            err_detail = str(
                parsed_json.get("details")
                or parsed_json.get("message")
                or parsed_json.get("msg")
                or ""
            ).strip()
            if response.status_code >= 400 or (
                err_token and "activationId" not in parsed_json and "phoneNumber" not in parsed_json
                and "sms" not in parsed_json and "balance" not in parsed_json
            ):
                self._raise_for_token(err_token or f"HTTP_{response.status_code}", err_detail, action)

        if response.status_code == 401 or response.status_code == 403:
            self._raise_for_token("BAD_KEY", text, action)
        if response.status_code == 429:
            raise SmsProviderError("SMS_RATE_LIMITED", "Hero-SMS 请求过于频繁", transient=True)
        if response.status_code >= 400:
            self._raise_for_token(text.split(":", 1)[0], text, action)

        return text, parsed_json

    @classmethod
    def resolve_country(cls, country: str) -> str:
        cleaned = (country or "US").strip()
        if cleaned.isdigit():
            return cleaned
        return cls.COUNTRY_IDS.get(cleaned.upper(), "187")

    @staticmethod
    def _format_e164(number: str) -> str:
        digits = re.sub(r"\D", "", str(number or ""))
        if not digits:
            return ""
        return f"+{digits}"

    def lease_number(self, service: str, country: str) -> LeasedNumber:
        country_id = self.resolve_country(country)
        params: dict[str, object] = {
            "action": "getNumberV2",
            "service": service,
            "country": country_id,
        }
        if self.max_price > 0:
            params["maxPrice"] = f"{self.max_price:.4f}".rstrip("0").rstrip(".")

        text, data = self._request_raw(params)
        if data is not None:
            order_id = data.get("activationId") or data.get("id") or data.get("order_id")
            phone = data.get("phoneNumber") or data.get("phone") or data.get("number")
            if order_id is not None and phone:
                formatted = self._format_e164(str(phone))
                if formatted:
                    return LeasedNumber(
                        upstream_order_id=str(order_id),
                        phone_number=formatted,
                        provider=self.name,
                        raw=data,
                    )

        if text.startswith("ACCESS_NUMBER:"):
            parts = text.split(":", 2)
            if len(parts) == 3 and parts[1] and parts[2]:
                formatted = self._format_e164(parts[2])
                if formatted:
                    return LeasedNumber(
                        upstream_order_id=parts[1].strip(),
                        phone_number=formatted,
                        provider=self.name,
                        raw={"raw": text},
                    )

        if text:
            self._raise_for_token(text.split(":", 1)[0], text, "getNumberV2")
        raise SmsProviderError("SMS_BAD_RESPONSE", "Hero-SMS 未返回有效号码")

    def poll_code(self, lease: LeasedNumber) -> ReceivedSms:
        text, data = self._request_raw(
            {"action": "getStatus", "id": lease.upstream_order_id}
        )
        if data is not None:
            sms_obj = data.get("sms")
            if isinstance(sms_obj, dict):
                body_text = str(sms_obj.get("text") or sms_obj.get("code") or "").strip()
                code_val = str(sms_obj.get("code") or "").strip() or extract_otp(body_text)
                if body_text or code_val:
                    return ReceivedSms(True, code_val or None, body_text or (code_val or ""))
            return ReceivedSms(False)

        if text.startswith("STATUS_OK:"):
            _, payload = text.split(":", 1)
            payload = payload.strip()
            if payload:
                code = extract_otp(payload)
                if code is None and len(payload) <= 12 and " " not in payload:
                    code = payload
                return ReceivedSms(True, code, payload)
            return ReceivedSms(False)

        if text.startswith(("STATUS_WAIT_CODE", "STATUS_WAIT_RETRY", "STATUS_WAIT_RESEND")):
            return ReceivedSms(False)

        if text.startswith("STATUS_CANCEL"):
            return ReceivedSms(False)

        if text:
            self._raise_for_token(text.split(":", 1)[0], text, "getStatus")
        return ReceivedSms(False)

    def cancel(self, lease: LeasedNumber) -> bool:
        try:
            text, data = self._request_raw(
                {"action": "setStatus", "status": 8, "id": lease.upstream_order_id}
            )
        except SmsProviderError as exc:
            logger.warning("Hero-SMS cancel failed for %s: %s", lease.upstream_order_id, exc.code)
            return False

        if data is not None:
            return True
        upper = text.upper()
        if upper.startswith(("ACCESS_CANCEL", "ACCESS_READY", "STATUS_CANCEL")):
            return True
        logger.warning("Hero-SMS cancel rejected for %s: %s", lease.upstream_order_id, text[:120])
        return False

    def get_balance(self) -> float:
        text, data = self._request_raw({"action": "getBalance"})
        if data is not None and "balance" in data:
            try:
                return float(data["balance"])
            except (TypeError, ValueError) as exc:
                raise SmsProviderError("SMS_BAD_RESPONSE", "Hero-SMS 余额格式异常") from exc
        if text.startswith("ACCESS_BALANCE:"):
            _, raw_bal = text.split(":", 1)
            try:
                return float(raw_bal.strip())
            except ValueError as exc:
                raise SmsProviderError("SMS_BAD_RESPONSE", f"Hero-SMS 余额解析失败：{raw_bal}") from exc
        self._raise_for_token(text.split(":", 1)[0] if text else "EMPTY", text, "getBalance")
        return 0.0


PROVIDERS: dict[str, type[BaseSMSProvider]] = {
    HeroSMSProvider.name: HeroSMSProvider,
    SMSPoolProvider.name: SMSPoolProvider,
    FiveSimProvider.name: FiveSimProvider,
}


def build_provider(name: str) -> BaseSMSProvider:
    cls = PROVIDERS.get(name)
    if cls is None:
        raise SmsProviderError("SMS_UNKNOWN_PROVIDER", f"未知接码上游：{name}")
    return cls()


def _weight(name: str) -> int:
    return runtime.get_int(f"sms_weight_{name}", 0)


def available_providers() -> list[str]:
    """Configured providers, highest weight first, ties broken by name."""
    names = [name for name, cls in PROVIDERS.items() if cls().configured()]
    return sorted(names, key=lambda name: (-_weight(name), name))


def choose_provider(preferred: str | None = None) -> BaseSMSProvider:
    """Pick an upstream: an explicit preference wins if it is configured."""
    if preferred:
        candidate = build_provider(preferred)
        if candidate.configured():
            return candidate
    names = available_providers()
    if not names:
        raise SmsProviderError("SMS_NOT_CONFIGURED", "接码通道尚未配置，请联系客服")
    return build_provider(names[0])


__all__ = [
    "BaseSMSProvider",
    "FiveSimProvider",
    "HeroSMSProvider",
    "LeasedNumber",
    "NoNumbersAvailable",
    "PROVIDERS",
    "ReceivedSms",
    "SMSPoolProvider",
    "SmsProviderError",
    "available_providers",
    "build_provider",
    "choose_provider",
    "extract_otp",
]
