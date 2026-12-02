"""Database-backed runtime settings for the admin console.

Environment variables remain the defaults. Values saved here override them at
runtime (with a 2-second per-process cache) so payment/crypto/upstream/support
changes do not require editing .env or rebuilding containers.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import PlatformSetting
from app.services.crypto import decrypt_text, encrypt_text
from app.services.notification_events import DEFAULT_FEISHU_EVENTS, FEISHU_EVENT_KEYS

logger = logging.getLogger(__name__)

SECRET_KEYS = {
    "alipay_app_private_key",
    "wechat_mch_private_key",
    "wechat_apiv3_key",
    "stripe_secret_key",
    "stripe_webhook_secret",
    "nowpayments_api_key",
    "nowpayments_ipn_secret",
    "tron_api_key",
    "etherscan_api_key",
    "upstream_api_key",
    "upstream_api_secret",
    "rdvcc_imap_password",
    "smtp_password",
    "feishu_webhook_url",
    "feishu_secret",
    "alert_telegram_bot_token",
    "alert_webhook_url",
    "google_oauth_client_secret",
    "github_oauth_client_secret",
    "herosms_api_key",
    "smspool_api_key",
    "fivesim_api_key",
    "proxy_url",
    "ph_residential_proxy_url",
    "us_residential_proxy_url",
}

BOOL_KEYS = {
    "mock_payment_enabled",
    "stripe_enabled",
    "crypto_enabled",
    "self_vcc_enabled",
    "self_vcc_dry_run",
    "jit_fulfillment_enabled",
    "smtp_use_ssl",
    "enforce_stock",
    "manual_backorder_enabled",
    "feishu_enabled",
    "feishu_mention_all",
    "self_vcc_headless",
    "self_vcc_cancel_autorenew",
    "order_risk_limits_enabled",
    "enforce_payment_ip_match",
    "large_order_new_buyer_review_enabled",
}

INT_KEYS = {
    "upstream_max_wait_seconds",
    "upstream_poll_interval_seconds",
    "rdvcc_imap_port",
    "rdvcc_3ds_code_window_seconds",
    "smtp_port",
    "order_expire_minutes",
    "feishu_low_stock_threshold",
    "self_vcc_timeout_seconds",
    "tron_confirmations",
    "eth_confirmations",
    "btc_confirmations",
    "crypto_invoice_minutes",
    "crypto_payment_grace_minutes",
    "vcc_max_consecutive_failures",
    "vcc_cooldown_minutes",
    "vcc_pool_watermark",
    "vcc_card_retry_limit",
    "sms_receive_window_seconds",
    "sms_cancel_min_seconds",
    "sms_weight_herosms",
    "sms_weight_smspool",
    "sms_weight_fivesim",
    "large_order_window_hours",
    "small_order_cooldown_minutes",
    "max_pending_orders_per_email",
    "max_pending_orders_per_ip",
    "trusted_buyer_min_days",
}

FLOAT_KEYS = {
    "stripe_cny_per_usd",
    "crypto_cny_per_usd",
    "self_vcc_min_balance",
    "self_vcc_ph_min_balance",
    "self_vcc_us_min_balance",
    "crypto_btc_cny_rate",
    "crypto_eth_cny_rate",
    "ph_plus_amount_php",
    "ph_pro_20x_amount_php",
    "ph_pro_100_amount_php",
    "ph_pro_200v2_amount_php",
    "ph_pro_500_amount_php",
    "us_plus_amount_usd",
    "us_pro_20x_amount_usd",
    "ph_plus_cost_usd",
    "ph_pro_100_cost_usd",
    "ph_pro_200_cost_usd",
    "ph_pro_500_cost_usd",
    "us_pro_100_cost_usd",
    "us_pro_200_cost_usd",
    "us_pro_500_cost_usd",
    "us_pro_100_amount_usd",
    "us_pro_200v2_amount_usd",
    "us_pro_500_amount_usd",
    "us_plus_cost_usd",
    "large_order_threshold_cny",
    "herosms_max_price",
}

ENV_DEFAULTS = {
    "payment_mode": lambda: settings.payment_mode,
    "payment_gateway": lambda: "wechat",
    "mock_payment_enabled": lambda: settings.mock_payment_enabled,
    "order_risk_limits_enabled": lambda: (
        settings.order_risk_limits_enabled
        if settings.order_risk_limits_enabled is not None
        else settings.is_production
    ),
    "enforce_payment_ip_match": lambda: settings.enforce_payment_ip_match,
    "large_order_new_buyer_review_enabled": lambda: settings.large_order_new_buyer_review_enabled,
    "trusted_buyer_min_days": lambda: settings.trusted_buyer_min_days,
    "large_order_threshold_cny": lambda: settings.large_order_threshold_cny,
    "large_order_window_hours": lambda: settings.large_order_window_hours,
    "small_order_cooldown_minutes": lambda: settings.small_order_cooldown_minutes,
    "max_pending_orders_per_email": lambda: 3 if settings.is_production else 0,
    "max_pending_orders_per_ip": lambda: 5 if settings.is_production else 0,
    "official_payment_subject_prefix": lambda: settings.official_payment_subject_prefix,
    "alipay_app_id": lambda: settings.alipay_app_id,
    "alipay_public_key": lambda: settings.alipay_public_key,
    "alipay_api_base": lambda: settings.alipay_api_base,
    "alipay_notify_url": lambda: settings.alipay_notify,
    "wechat_app_id": lambda: settings.wechat_app_id,
    "wechat_mch_id": lambda: settings.wechat_mch_id,
    "wechat_mch_serial_no": lambda: settings.wechat_mch_serial_no,
    "wechat_platform_public_key": lambda: settings.wechat_platform_public_key,
    "wechat_api_base": lambda: settings.wechat_api_base,
    "wechat_notify_url": lambda: settings.wechat_notify,
    "stripe_enabled": lambda: settings.stripe_enabled,
    "stripe_cny_per_usd": lambda: settings.stripe_cny_per_usd,
    "crypto_enabled": lambda: settings.crypto_enabled,
    "crypto_provider": lambda: settings.crypto_provider,
    "usdt_trc20_wallet_address": lambda: settings.usdt_trc20_wallet_address,
    "usdt_trc20_contract": lambda: settings.usdt_trc20_contract,
    "tron_api_base": lambda: settings.tron_api_base,
    "tron_confirmations": lambda: settings.tron_confirmations,
    "direct_crypto_coins": lambda: settings.direct_crypto_coins,
    "usdc_erc20_wallet_address": lambda: settings.usdc_erc20_wallet_address,
    "usdc_erc20_contract": lambda: settings.usdc_erc20_contract,
    "eth_wallet_address": lambda: settings.eth_wallet_address,
    "btc_wallet_address": lambda: settings.btc_wallet_address,
    "etherscan_api_base": lambda: settings.etherscan_api_base,
    "eth_confirmations": lambda: settings.eth_confirmations,
    "btc_api_base": lambda: settings.btc_api_base,
    "btc_confirmations": lambda: settings.btc_confirmations,
    "crypto_btc_cny_rate": lambda: settings.crypto_btc_cny_rate,
    "crypto_eth_cny_rate": lambda: settings.crypto_eth_cny_rate,
    "crypto_invoice_minutes": lambda: settings.crypto_invoice_minutes,
    "crypto_payment_grace_minutes": lambda: settings.crypto_payment_grace_minutes,
    "nowpayments_api_base": lambda: settings.nowpayments_api_base,
    "nowpayments_ipn_url": lambda: settings.nowpayments_ipn,
    "crypto_cny_per_usd": lambda: settings.crypto_cny_per_usd,
    "crypto_supported_coins": lambda: settings.crypto_supported_coins,
    "upstream_mode": lambda: settings.upstream_mode,
    "upstream_api_base": lambda: settings.upstream_api_base,
    "upstream_allowed_hosts": lambda: settings.upstream_allowed_hosts,
    "upstream_max_wait_seconds": lambda: settings.upstream_max_wait_seconds,
    "upstream_poll_interval_seconds": lambda: settings.upstream_poll_interval_seconds,
    "self_vcc_enabled": lambda: settings.self_vcc_enabled,
    "self_vcc_dry_run": lambda: settings.self_vcc_dry_run,
    "self_vcc_headless": lambda: settings.self_vcc_headless,
    "self_vcc_cancel_autorenew": lambda: settings.self_vcc_cancel_autorenew,
    "self_vcc_timeout_seconds": lambda: settings.self_vcc_timeout_seconds,
    "self_vcc_min_balance": lambda: settings.self_vcc_min_balance,
    "self_vcc_ph_min_balance": lambda: settings.self_vcc_ph_min_balance,
    "self_vcc_us_min_balance": lambda: settings.self_vcc_us_min_balance,
    "vcc_max_consecutive_failures": lambda: settings.vcc_max_consecutive_failures,
    "vcc_cooldown_minutes": lambda: settings.vcc_cooldown_minutes,
    "vcc_pool_watermark": lambda: settings.vcc_pool_watermark,
    "vcc_card_retry_limit": lambda: settings.vcc_card_retry_limit,
    "ph_plus_amount_php": lambda: settings.ph_plus_amount_php,
    "ph_pro_100_amount_php": lambda: settings.ph_pro_100_amount_php,
    "ph_pro_200v2_amount_php": lambda: settings.ph_pro_200v2_amount_php,
    "ph_pro_500_amount_php": lambda: settings.ph_pro_500_amount_php,
    "ph_pro_20x_amount_php": lambda: settings.ph_pro_20x_amount_php,
    "us_plus_amount_usd": lambda: settings.us_plus_amount_usd,
    "us_pro_100_amount_usd": lambda: settings.us_pro_100_amount_usd,
    "us_pro_200v2_amount_usd": lambda: settings.us_pro_200v2_amount_usd,
    "us_pro_500_amount_usd": lambda: settings.us_pro_500_amount_usd,
    "us_pro_20x_amount_usd": lambda: settings.us_pro_20x_amount_usd,
    "ph_plus_cost_usd": lambda: settings.ph_plus_cost_usd,
    "ph_pro_100_cost_usd": lambda: settings.ph_pro_100_cost_usd,
    "ph_pro_200_cost_usd": lambda: settings.ph_pro_200_cost_usd,
    "ph_pro_500_cost_usd": lambda: settings.ph_pro_500_cost_usd,
    "us_plus_cost_usd": lambda: settings.us_plus_cost_usd,
    "us_pro_100_cost_usd": lambda: settings.us_pro_100_cost_usd,
    "us_pro_200_cost_usd": lambda: settings.us_pro_200_cost_usd,
    "us_pro_500_cost_usd": lambda: settings.us_pro_500_cost_usd,
    "routing_policy": lambda: settings.routing_policy,
    "jit_fulfillment_enabled": lambda: settings.jit_fulfillment_enabled,
    "rdvcc_checkout_url_template": lambda: settings.rdvcc_checkout_url_template,
    "rdvcc_checkout_allowed_hosts": lambda: settings.rdvcc_checkout_allowed_hosts,
    "proxy_health_url": lambda: settings.proxy_health_url,
    "proxy_required_country": lambda: settings.proxy_required_country,
    "us_bin_allowlist": lambda: settings.us_bin_allowlist,
    "sms_receive_window_seconds": lambda: settings.sms_receive_window_seconds,
    "sms_cancel_min_seconds": lambda: settings.sms_cancel_min_seconds,
    "sms_default_provider": lambda: settings.sms_default_provider,
    "herosms_api_base": lambda: settings.herosms_api_base,
    "herosms_max_price": lambda: settings.herosms_max_price,
    "sms_weight_herosms": lambda: settings.sms_weight_herosms,
    "sms_weight_smspool": lambda: settings.sms_weight_smspool,
    "sms_weight_fivesim": lambda: settings.sms_weight_fivesim,
    "rdvcc_imap_host": lambda: settings.rdvcc_imap_host,
    "rdvcc_imap_port": lambda: settings.rdvcc_imap_port,
    "rdvcc_imap_user": lambda: settings.rdvcc_imap_user,
    "rdvcc_3ds_sender": lambda: settings.rdvcc_3ds_sender,
    "rdvcc_3ds_code_regex": lambda: settings.rdvcc_3ds_code_regex,
    "rdvcc_3ds_code_window_seconds": lambda: settings.rdvcc_3ds_code_window_seconds,
    "support_wechat": lambda: settings.support_wechat,
    "support_hours": lambda: settings.support_hours,
    "smtp_host": lambda: settings.smtp_host,
    "smtp_port": lambda: settings.smtp_port,
    "smtp_user": lambda: settings.smtp_user,
    "smtp_from": lambda: settings.smtp_from,
    "ops_alert_email": lambda: settings.ops_alert_email,
    "smtp_use_ssl": lambda: settings.smtp_use_ssl,
    "order_expire_minutes": lambda: settings.order_expire_minutes,
    "enforce_stock": lambda: settings.enforce_stock,
    "manual_backorder_enabled": lambda: settings.manual_backorder_enabled,
    "feishu_enabled": lambda: settings.feishu_enabled,
    "feishu_events": lambda: DEFAULT_FEISHU_EVENTS,
    "feishu_low_stock_threshold": lambda: settings.feishu_low_stock_threshold,
    "feishu_mention_all": lambda: settings.feishu_mention_all,
    "alert_telegram_chat_id": lambda: __import__("os").environ.get("ALERT_TELEGRAM_CHAT_ID", ""),
    "google_oauth_client_id": lambda: __import__("os").environ.get("GOOGLE_OAUTH_CLIENT_ID", ""),
    "github_oauth_client_id": lambda: __import__("os").environ.get("GITHUB_OAUTH_CLIENT_ID", ""),
}

# Secrets also have environment defaults, read through settings attributes.
SECRET_ENV_DEFAULTS = {
    "alipay_app_private_key": lambda: settings.alipay_app_private_key,
    "wechat_mch_private_key": lambda: settings.wechat_mch_private_key,
    "wechat_apiv3_key": lambda: settings.wechat_apiv3_key,
    "stripe_secret_key": lambda: settings.stripe_secret_key,
    "stripe_webhook_secret": lambda: settings.stripe_webhook_secret,
    "nowpayments_api_key": lambda: settings.nowpayments_api_key,
    "nowpayments_ipn_secret": lambda: settings.nowpayments_ipn_secret,
    "tron_api_key": lambda: settings.tron_api_key,
    "etherscan_api_key": lambda: settings.etherscan_api_key,
    "upstream_api_key": lambda: settings.upstream_api_key,
    "upstream_api_secret": lambda: settings.upstream_api_secret,
    "rdvcc_imap_password": lambda: settings.rdvcc_imap_password,
    "smtp_password": lambda: settings.smtp_password,
    "feishu_webhook_url": lambda: settings.feishu_webhook_url,
    "feishu_secret": lambda: settings.feishu_secret,
    "alert_telegram_bot_token": lambda: __import__("os").environ.get("ALERT_TELEGRAM_BOT_TOKEN", ""),
    "alert_webhook_url": lambda: __import__("os").environ.get("ALERT_WEBHOOK_URL", ""),
    "google_oauth_client_secret": lambda: __import__("os").environ.get("GOOGLE_OAUTH_CLIENT_SECRET", ""),
    "github_oauth_client_secret": lambda: __import__("os").environ.get("GITHUB_OAUTH_CLIENT_SECRET", ""),
    "herosms_api_key": lambda: settings.herosms_api_key,
    "smspool_api_key": lambda: settings.smspool_api_key,
    "fivesim_api_key": lambda: settings.fivesim_api_key,
    "proxy_url": lambda: settings.proxy_url,
    "ph_residential_proxy_url": lambda: settings.ph_residential_proxy_url,
    "us_residential_proxy_url": lambda: settings.us_residential_proxy_url,
}

ALLOWED_KEYS = set(ENV_DEFAULTS) | SECRET_KEYS
_ENUM_VALUES = {
    "payment_mode": {"mock", "live"},
    "payment_gateway": {"wechat", "alipay"},
    "crypto_provider": {"nowpayments", "usdt_trc20", "mock"},
    "upstream_mode": {"mock", "http"},
    "routing_policy": {"HYBRID_SELF_FIRST", "SELF_VCC_ONLY", "UPSTREAM_ONLY"},
    "sms_default_provider": {"", "herosms", "smspool", "fivesim"},
}

_cache: dict[str, str] | None = None
_cache_at = 0.0
_cache_ttl = 2.0
_lock = threading.Lock()


def _defaults() -> dict[str, str]:
    values = {key: str(factory() or "") for key, factory in ENV_DEFAULTS.items()}
    values.update({key: str(factory() or "") for key, factory in SECRET_ENV_DEFAULTS.items()})
    return values


def _load() -> dict[str, str]:
    values = _defaults()
    try:
        with SessionLocal() as db:
            rows = db.query(PlatformSetting).all()
        for row in rows:
            if row.key not in ALLOWED_KEYS:
                continue
            try:
                values[row.key] = decrypt_text(row.value) if row.is_secret else row.value
            except Exception:
                logger.warning("Unable to decrypt setting %s; ignoring stored value", row.key)
    except Exception:
        # The table may not exist yet on the very first startup.
        logger.debug("Runtime settings table unavailable; using environment defaults")
    return values


def _all() -> dict[str, str]:
    global _cache, _cache_at
    now = time.monotonic()
    with _lock:
        if _cache is None or now - _cache_at > _cache_ttl:
            _cache = _load()
            _cache_at = now
        return _cache


def refresh() -> None:
    global _cache
    with _lock:
        _cache = None


def get(key: str, default: str = "") -> str:
    return _all().get(key, default)


def get_bool(key: str, default: bool = False) -> bool:
    value = get(key, "true" if default else "false").strip().lower()
    return value in {"1", "true", "yes", "on"}


def get_int(key: str, default: int = 0) -> int:
    try:
        return int(float(get(key, str(default))))
    except (TypeError, ValueError):
        return default


def get_float(key: str, default: float = 0.0) -> float:
    try:
        return float(get(key, str(default)))
    except (TypeError, ValueError):
        return default


def get_list(key: str, default: list[str] | None = None) -> list[str]:
    raw = get(key, "")
    if not raw:
        return list(default or [])
    return [item.strip() for item in raw.split(",") if item.strip()]


def _serialize(key: str, value: Any) -> str:
    if key in BOOL_KEYS:
        if isinstance(value, bool):
            return "true" if value else "false"
        text = str(value).strip().lower()
        if text not in {"true", "false"}:
            raise ValueError(f"{key} 必须是 true/false")
        return text
    if key in INT_KEYS:
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} 必须是整数") from exc
        if number < 0:
            raise ValueError(f"{key} 不能为负数")
        return str(number)
    if key in FLOAT_KEYS:
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{key} 必须是数字") from exc
        if number < 0:
            raise ValueError(f"{key} 不能为负数")
        return str(number)
    text = str(value).strip()
    if len(text) > 4096:
        raise ValueError(f"{key} 过长")
    if key in _ENUM_VALUES and text not in _ENUM_VALUES[key]:
        raise ValueError(f"{key} 取值无效")
    if key == "crypto_supported_coins":
        text = ",".join(item.upper() for item in text.split(",") if item.strip())
    if key == "feishu_events":
        items = [item.strip() for item in text.split(",") if item.strip()]
        invalid = [item for item in items if item not in FEISHU_EVENT_KEYS]
        if invalid:
            raise ValueError(f"未知飞书事件：{','.join(invalid)}")
        text = ",".join(dict.fromkeys(items))
    return text


def update_settings(
    db: Session,
    values: dict[str, Any],
    clear_secrets: list[str] | None = None,
    actor: str = "admin",
) -> dict:
    for key in values:
        if key not in ALLOWED_KEYS:
            raise ValueError(f"未知设置项：{key}")
    for key in clear_secrets or []:
        if key not in SECRET_KEYS:
            raise ValueError(f"只能清除密钥类设置：{key}")

    for key, value in values.items():
        if key in SECRET_KEYS:
            if value is None or str(value).strip() == "":
                continue
            encoded = encrypt_text(str(value))
            row = db.get(PlatformSetting, key)
            if row is None:
                row = PlatformSetting(key=key)
            row.value = encoded
            row.is_secret = True
            row.updated_by = actor
            db.add(row)
        else:
            serialized = _serialize(key, value)
            row = db.get(PlatformSetting, key)
            if row is None:
                row = PlatformSetting(key=key)
            row.value = serialized
            row.is_secret = False
            row.updated_by = actor
            db.add(row)

    for key in clear_secrets or []:
        row = db.get(PlatformSetting, key)
        if row is not None:
            db.delete(row)

    db.commit()
    refresh()
    return public_settings()


def _coerce_public(key: str, value: str) -> Any:
    if key in BOOL_KEYS:
        return value.strip().lower() in {"1", "true", "yes", "on"}
    if key in INT_KEYS:
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return 0
    if key in FLOAT_KEYS:
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0
    return value


def _official_payment_ready(data: dict[str, str]) -> bool:
    """All credentials for the *selected* official gateway are present."""
    if data.get("payment_gateway") == "alipay":
        return bool(
            data.get("alipay_app_id") and data.get("alipay_app_private_key") and data.get("alipay_public_key")
        )
    if data.get("payment_gateway") == "wechat":
        return bool(
            data.get("wechat_app_id")
            and data.get("wechat_mch_id")
            and data.get("wechat_mch_serial_no")
            and data.get("wechat_mch_private_key")
            and data.get("wechat_apiv3_key")
        )
    return False


def _crypto_ready(data: dict[str, str]) -> bool:
    if data.get("crypto_provider") == "usdt_trc20":
        try:
            from app.services import direct_crypto

            return bool(direct_crypto.enabled_coins())
        except Exception:
            return False
    return bool(data.get("nowpayments_api_key") and data.get("nowpayments_ipn_secret"))


def public_settings() -> dict:
    data = _all()
    values = {key: _coerce_public(key, val) for key, val in data.items() if key not in SECRET_KEYS}
    secrets = {key: bool(data.get(key)) for key in SECRET_KEYS}
    return {
        "values": values,
        "secret_configured": secrets,
        "payment_ready": _official_payment_ready(data),
        "stripe_ready": bool(data.get("stripe_secret_key")),
        "crypto_ready": _crypto_ready(data),
        "upstream_ready": bool(
            data.get("upstream_mode") == "http" and data.get("upstream_api_base") and data.get("upstream_api_key")
        ),
        "support_ready": bool(data.get("support_wechat") and data.get("support_wechat") != "MOLIPLY-SUPPORT"),
        "feishu_ready": bool(data.get("feishu_webhook_url")),
        "sms_ready": bool(
            data.get("herosms_api_key") or data.get("smspool_api_key") or data.get("fivesim_api_key")
        ),
    }
