"""Stripe Checkout adapter (International Bank Card / Apple Pay / Google Pay)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import httpx

from app.config import settings
from app.services import runtime_settings as runtime
from app.services.payments.base import ParsedNotify, PaymentIntent, PaymentProvider, PaymentProviderError

logger = logging.getLogger(__name__)

RAW_BODY_KEY = "__stripe_raw_body__"


class StripeCheckoutProvider(PaymentProvider):
    name = "stripe"

    def __init__(self) -> None:
        self.secret_key = runtime.get("stripe_secret_key", settings.stripe_secret_key).strip()
        self.webhook_secret = runtime.get("stripe_webhook_secret", settings.stripe_webhook_secret).strip()

    def create_native(self, order_no: str, amount: Decimal, title: str, client_ip: str = "") -> PaymentIntent:
        if not runtime.get_bool("stripe_enabled", settings.stripe_enabled):
            raise PaymentProviderError("STRIPE_DISABLED", "国际银行卡通道暂未启用")
        if not self.secret_key:
            raise PaymentProviderError(
                "STRIPE_NOT_CONFIGURED",
                "国际银行卡通道正在接入中，请暂时选择微信支付、支付宝或 USDT 完成结算",
            )
        rate = Decimal(str(runtime.get_float("stripe_cny_per_usd", settings.stripe_cny_per_usd) or 7.25))
        if rate <= 0:
            rate = Decimal("7.25")
        usd_amount = (amount / rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if usd_amount < Decimal("0.50"):
            usd_amount = Decimal("0.50")
        cents = int((usd_amount * 100).to_integral_value())
        store_url = settings.public_store_url.rstrip("/")

        try:
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(
                    "https://api.stripe.com/v1/checkout/sessions",
                    auth=(self.secret_key, ""),
                    data={
                        "mode": "payment",
                        "success_url": f"{store_url}/pay/{order_no}?provider=stripe",
                        "cancel_url": f"{store_url}/pay/{order_no}?provider=stripe",
                        "client_reference_id": order_no,
                        "metadata[order_no]": order_no,
                        "line_items[0][quantity]": "1",
                        "line_items[0][price_data][currency]": "usd",
                        "line_items[0][price_data][unit_amount]": str(cents),
                        "line_items[0][price_data][product_data][name]": title or f"MOLIPLY Compute Service ({order_no})",
                    },
                )
            if resp.status_code >= 400:
                logger.warning("Stripe Checkout session failed: status=%s", resp.status_code)
                raise PaymentProviderError("STRIPE_CREATE_FAILED", "国际银行卡收银台创建失败，请稍后重试")
            sess = resp.json()
        except PaymentProviderError:
            raise
        except Exception as exc:
            logger.warning("Stripe Checkout request error: %s", exc.__class__.__name__)
            raise PaymentProviderError("STRIPE_CREATE_FAILED", "国际银行卡收银台连接超时，请稍后重试") from exc

        checkout_url = str(sess.get("url") or "")
        if not checkout_url:
            raise PaymentProviderError("STRIPE_CREATE_FAILED", "未获取到国际银行卡收银台链接")

        return PaymentIntent(
            provider="stripe",
            qr_content=checkout_url,
            pay_url=checkout_url,
            trade_no=str(sess.get("id") or ""),
            mock=False,
            expires_in=runtime.get_int("order_expire_minutes", settings.order_expire_minutes) * 60,
            payment_amount=usd_amount,
            payment_currency="USD",
            raw={"session_id": sess.get("id"), "price_currency": "USD", "price_amount": float(usd_amount)},
        )

    def parse_notify(self, payload: dict[str, Any], signature: str | None = None) -> ParsedNotify:
        raw_body = str(payload.get(RAW_BODY_KEY) or "")
        sig_header = signature or ""
        verified = False
        if self.webhook_secret and raw_body and sig_header:
            parts = dict(item.split("=", 1) for item in sig_header.split(",") if "=" in item)
            ts = parts.get("t", "")
            v1_sigs = [val for key, val in (item.split("=", 1) for item in sig_header.split(",") if "=" in item) if key == "v1"]
            if ts.isdigit() and abs(int(time.time()) - int(ts)) <= 300:
                signed_payload = f"{ts}.{raw_body}".encode("utf-8")
                expected = hmac.new(self.webhook_secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
                verified = any(hmac.compare_digest(expected, cand) for cand in v1_sigs)

        event_type = str(payload.get("type") or "")
        obj = (payload.get("data") or {}).get("object") or {}
        if not isinstance(obj, dict):
            obj = {}
        meta = obj.get("metadata") or {}
        order_no = str((meta.get("order_no") if isinstance(meta, dict) else "") or obj.get("client_reference_id") or "")
        amount_cents = int(obj.get("amount_total") or 0)
        amount_usd = (Decimal(amount_cents) / Decimal("100")).quantize(Decimal("0.01"))
        payment_status = str(obj.get("payment_status") or "").lower()
        currency = str(obj.get("currency") or "usd").upper()
        success = event_type == "checkout.session.completed" and payment_status == "paid"

        return ParsedNotify(
            provider="stripe",
            order_no=order_no,
            amount=amount_usd,
            trade_no=str(obj.get("payment_intent") or obj.get("id") or payload.get("id") or ""),
            verified=verified,
            success=success,
            currency=currency,
            raw={"status": payment_status, "event_type": event_type},
        )

    def success_body(self) -> str:
        return '{"received":true}'
