from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CodeRequest(StrictModel):
    code: str = Field(min_length=4, max_length=40)


class SessionRequest(CodeRequest):
    # Empty is allowed: some SKUs (icebreaker trial, SMS receipt) redeem
    # without any account credential.
    session_raw: str = Field(default="", max_length=262_144)


class SmsLeaseRequest(CodeRequest):
    service: str = Field(default="claude", min_length=2, max_length=24)
    country: str = Field(default="US", min_length=2, max_length=2)


class SmsChangeRequest(StrictModel):
    # Reserved for a future explicit region switch; the current flow keeps the
    # same service and country, so an empty body is valid.
    service: str | None = Field(default=None, max_length=24)
    country: str | None = Field(default=None, min_length=2, max_length=2)


class OrderItemIn(StrictModel):
    product_id: int
    variant_id: int | None = None
    quantity: int = Field(default=1, ge=1, le=5)


class OrderCreateRequest(StrictModel):
    email: EmailStr
    password: str | None = Field(default=None, max_length=128)
    items: list[OrderItemIn] = Field(min_length=1, max_length=10)
    coupon_code: str | None = Field(default=None, max_length=32)
    ref_code: str | None = Field(default=None, max_length=32)
    payment_method: Literal["wechat", "alipay", "stripe", "crypto"] = "wechat"
    relay_delivery_mode: Literal["auto_topup", "new_key"] = "auto_topup"

    @field_validator("password")
    @classmethod
    def _validate_optional_password(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if len(value) < 8:
            raise ValueError("订单管理密码至少需要 8 位")
        return value


class UserLoginRequest(StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(StrictModel):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordRequest(StrictModel):
    email: EmailStr


class ResetPasswordRequest(StrictModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=8)
    new_password: str = Field(min_length=8, max_length=128)


class AdminResetPasswordRequest(StrictModel):
    email: EmailStr
    new_password: str = Field(min_length=8, max_length=128)


class PaymentCreateRequest(StrictModel):
    provider: Literal["wechat", "alipay", "stripe", "crypto"] = "wechat"
    coin: str = Field(default="", max_length=20)


class CouponValidateRequest(StrictModel):
    code: str = Field(min_length=1, max_length=32)
    amount: float = Field(ge=0)


class AdminLoginRequest(StrictModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)
    totp_code: str = Field(default="", max_length=8)


class CodeGenerateRequest(StrictModel):
    count: int = Field(default=10, ge=1, le=1000)
    sku_type: Literal[
        "CHATGPT_PLUS_1M",
        "CHATGPT_PLUS_3M",
        "CHATGPT_PLUS_12M",
        "CLAUDE_PRO_1M",
        "CHATGPT_PRO_200",
        "CHATGPT_PRO_20X_1M",
        "GPT_PRO_100",
        "GPT_PRO_200",
        "GPT_PRO_500",
        "CODEX_SMS_US",
        "SMS_VERIFY",
        "API_CREDIT_100",
        "GENERIC_DIGITAL",
    ] = "CHATGPT_PLUS_1M"
    channel_mode: Literal[
        "UPSTREAM", "SELF_VCC", "UPSTREAM_ONLY", "SELF_VCC_ONLY", "HYBRID_SELF_FIRST"
    ] = "UPSTREAM"
    preferred_region: Literal["PH_FIRST", "US_ONLY"] = "PH_FIRST"
    note: str = Field(default="", max_length=200)


class CodeImportRequest(StrictModel):
    text: str = Field(min_length=1, max_length=200_000)
    sku_type: Literal[
        "CHATGPT_PLUS_1M",
        "CHATGPT_PLUS_3M",
        "CHATGPT_PLUS_12M",
        "CLAUDE_PRO_1M",
        "CHATGPT_PRO_200",
        "CHATGPT_PRO_20X_1M",
        "GPT_PRO_100",
        "GPT_PRO_200",
        "GPT_PRO_500",
        "CODEX_SMS_US",
        "SMS_VERIFY",
        "API_CREDIT_100",
        "GENERIC_DIGITAL",
    ] = "CHATGPT_PLUS_1M"
    channel_mode: Literal[
        "UPSTREAM", "SELF_VCC", "UPSTREAM_ONLY", "SELF_VCC_ONLY", "HYBRID_SELF_FIRST"
    ] = "UPSTREAM"
    preferred_region: Literal["PH_FIRST", "US_ONLY"] = "PH_FIRST"
    note: str = Field(default="", max_length=200)


class CodeStatusRequest(StrictModel):
    status: Literal["UNUSED", "DISABLED"]


class BillingAddress(StrictModel):
    line1: str = Field(min_length=3, max_length=120)
    city: str = Field(min_length=1, max_length=80)
    state: str = Field(min_length=2, max_length=40)
    postal_code: str = Field(min_length=3, max_length=16)
    country: Literal["US", "PH"] = "US"
    line2: str = Field(default="", max_length=120)


class VccCardCreateRequest(StrictModel):
    provider: str = Field(default="RDVCC", max_length=32)
    card_number: str = Field(min_length=12, max_length=25)
    cvv: str = Field(min_length=3, max_length=4)
    exp_month: str = Field(min_length=1, max_length=2)
    exp_year: str = Field(min_length=2, max_length=4)
    holder_name: str = Field(min_length=1, max_length=64)
    billing_address: BillingAddress
    ph_billing_address: BillingAddress | None = None
    three_ds_email_account: str | None = Field(default=None, max_length=128)
    available_balance: float = Field(ge=0, le=100_000)
    max_bind_count: int = Field(default=2, ge=1, le=2)
    # Sticky per-card egress. Accepts http(s):// and socks5:// with optional
    # inline credentials; empty falls back to the region-wide proxy.
    proxy_url: str | None = Field(default=None, max_length=255)
    timezone_id: str | None = Field(default=None, max_length=64)
    locale: str | None = Field(default=None, max_length=16)

    @field_validator("exp_month", "exp_year")
    @classmethod
    def digits_only(cls, value: str) -> str:
        if not value.isdigit():
            raise ValueError("有效期必须为数字")
        return value

    @field_validator("proxy_url")
    @classmethod
    def proxy_scheme(cls, value: str | None) -> str | None:
        if not value:
            return None
        scheme = value.split("://", 1)[0].lower() if "://" in value else ""
        if scheme not in {"http", "https", "socks5", "socks5h"}:
            raise ValueError("代理地址必须以 http://、https:// 或 socks5:// 开头")
        return value.strip()


class VccCardBatchImportRequest(StrictModel):
    cards: list[VccCardCreateRequest] = Field(min_length=1, max_length=200)


class VccCardPasteImportRequest(StrictModel):
    """Raw paste from the issuer console: a JSON array or CSV/TSV lines."""

    text: str = Field(min_length=4, max_length=200_000)
    default_balance: float = Field(default=25.0, ge=0, le=100_000)
    max_bind_count: int = Field(default=2, ge=1, le=2)
    provider: str = Field(default="RDVCC", max_length=32)
    billing_address: BillingAddress | None = None
    ph_billing_address: BillingAddress | None = None
    dry_run: bool = False


class VccCardCalibrateRequest(StrictModel):
    available_balance: float = Field(ge=0, le=100_000)
    note: str = Field(default="", max_length=200)


class RoutingPolicyRequest(StrictModel):
    routing_policy: Literal["HYBRID_SELF_FIRST", "SELF_VCC_ONLY", "UPSTREAM_ONLY"]


class VccCardUpdateRequest(StrictModel):
    status: Literal["ACTIVE", "SUSPENDED", "EXHAUSTED", "CLOSED"] | None = None
    available_balance: float | None = Field(default=None, ge=0, le=100_000)
    reset_failed_count: bool = False
    proxy_url: str | None = Field(default=None, max_length=255)
    timezone_id: str | None = Field(default=None, max_length=64)
    locale: str | None = Field(default=None, max_length=16)


class ProductUpdateRequest(StrictModel):
    active: bool | None = None
    name: str | None = Field(default=None, min_length=1, max_length=160)
    subtitle: str | None = Field(default=None, max_length=255)
    category: Literal["AI_MEMBERSHIP", "SOFTWARE", "DEVELOPER", "DESIGN", "DIGITAL", "API"] | None = None
    brand: str | None = Field(default=None, max_length=64)
    logo_key: str | None = Field(default=None, max_length=32)
    sort_order: int | None = Field(default=None, ge=0, le=100_000)
    price: float | None = Field(default=None, ge=0, le=100_000)
    original_price: float | None = Field(default=None, ge=0, le=100_000)
    badge: str | None = Field(default=None, max_length=32)
    warranty: str | None = Field(default=None, max_length=120)
    delivery_note: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=10_000)
    base_sales_count: int | None = Field(default=None, ge=0, le=10_000_000)
    fulfillment_strategy: Literal["STOCK", "JIT_ACCOUNT_RECHARGE", "CCE_ACCOUNT_KEY", "RELAY_API_KEY"] | None = None


class VariantUpdateRequest(StrictModel):
    label: str | None = Field(default=None, min_length=1, max_length=64)
    months: int | None = Field(default=None, ge=1, le=36)
    price: float | None = Field(default=None, ge=0, le=100_000)
    original_price: float | None = Field(default=None, ge=0, le=100_000)
    active: bool | None = None


class ProductCreateRequest(StrictModel):
    slug: str = Field(min_length=2, max_length=96)
    name: str = Field(min_length=2, max_length=160)
    subtitle: str = Field(default="", max_length=255)
    category: Literal["AI_MEMBERSHIP", "SOFTWARE", "DEVELOPER", "DESIGN", "DIGITAL", "API"] = "AI_MEMBERSHIP"
    brand: str = Field(default="MOLIPLY", max_length=64)
    logo_key: str = Field(default="gpt", max_length=32)
    delivery_type: Literal["ACTIVATION_CODE", "ACCOUNT_CREDENTIALS"] = "ACTIVATION_CODE"
    fulfillment_strategy: Literal["STOCK", "JIT_ACCOUNT_RECHARGE", "CCE_ACCOUNT_KEY", "RELAY_API_KEY"] = "STOCK"
    price: float = Field(ge=0.01, le=100_000)
    original_price: float | None = Field(default=None, ge=0, le=100_000)
    badge: str | None = Field(default=None, max_length=32)
    warranty: str = Field(default="30 天质保", max_length=120)
    delivery_note: str = Field(default="支付后自动发货", max_length=255)
    description: str = Field(default="", max_length=10_000)
    base_sales_count: int = Field(default=0, ge=0, le=10_000_000)
    sort_order: int = Field(default=0, ge=0, le=100_000)
    sku_type: str | None = Field(default=None, max_length=32)
    variant_label: str = Field(default="1 个月标准版", max_length=64)
    months: int = Field(default=1, ge=1, le=36)


class CouponCreateRequest(StrictModel):
    code: str = Field(min_length=2, max_length=32)
    amount: float = Field(gt=0, le=10_000)
    min_amount: float = Field(default=0, ge=0, le=100_000)
    max_uses: int | None = Field(default=None, ge=1, le=1_000_000)
    active: bool = True
    expires_at: str | None = Field(default=None, max_length=40)


class CouponUpdateRequest(StrictModel):
    active: bool | None = None
    amount: float | None = Field(default=None, gt=0, le=10_000)
    min_amount: float | None = Field(default=None, ge=0, le=100_000)
    max_uses: int | None = Field(default=None, ge=1, le=1_000_000)
    expires_at: str | None = Field(default=None, max_length=40)


class OrderActionReasonRequest(StrictModel):
    reason: str = Field(default="", max_length=240)


class AccountImportRequest(StrictModel):
    product_id: int
    text: str = Field(min_length=3, max_length=200_000)


class FreeAccountImportRequest(StrictModel):
    """One free account per line: ``email----password----recovery[----session]``."""

    product_id: int
    text: str = Field(min_length=3, max_length=200_000)

class SettingsUpdateRequest(StrictModel):
    values: dict[str, str | int | float | bool] = Field(default_factory=dict)
    clear_secrets: list[str] = Field(default_factory=list, max_length=20)

class SupplierConfigRequest(StrictModel):
    """Supplier credential held by the upstream service, not the store."""

    token: str | None = Field(default=None, max_length=200)
    api_base: str | None = Field(default=None, max_length=300)
    sku_map: str | None = Field(default=None, max_length=4000)
    catalog_race: str | None = Field(default=None, max_length=200)
    sku_options: str | None = Field(default=None, max_length=400)
    enabled: bool | None = None
