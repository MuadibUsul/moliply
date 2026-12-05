from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration.

    Every value can be supplied through environment variables or the root
    ``.env`` file. Keep secrets out of source control.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ------------------------------------------------------------------
    # Application
    # ------------------------------------------------------------------
    app_env: str = "development"
    debug: bool = True
    app_name: str = "MOLIPLY Auto-Recharge Gateway"
    api_base_url: str = "http://localhost:8000"
    public_store_url: str = "http://localhost:3000"
    public_redeem_url: str = "http://localhost:3000/redeem"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://up.moliply.test:3000"

    # ------------------------------------------------------------------
    # Brand tokens (spec section 1)
    # ------------------------------------------------------------------
    brand_name_en: str = "MOLIPLY"
    brand_name_cn: str = "MOLIPLY"
    brand_subtitle: str = "AI 会员 · 软件订阅 · 数字商品"
    brand_hero_slogan: str = "让优质数字服务，触手可及。"
    brand_code_prefix: str = "MOLI"
    brand_theme_bg: str = "#0B0F19"
    brand_theme_primary: str = "#2563EB"
    brand_theme_accent: str = "#06B6D4"
    support_wechat: str = "MOLIPLY-SUPPORT"
    support_hours: str = "每日 09:00–24:00"

    # Feishu custom-bot management notifications
    feishu_enabled: bool = False
    feishu_webhook_url: str = ""
    feishu_secret: str = ""
    feishu_low_stock_threshold: int = 5
    feishu_mention_all: bool = False

    # ------------------------------------------------------------------
    # Persistence / queue
    # ------------------------------------------------------------------
    database_url: str = "sqlite:///./moliply.db"
    redis_url: str = "redis://localhost:6379/0"
    task_mode: str = "inline"  # inline | celery | manual (tests)
    seed_demo_data: bool = True
    seed_demo_inventory: bool = True
    redeem_lock_ttl_seconds: int = 300
    token_retention_minutes: int = 5

    # ------------------------------------------------------------------
    # Security
    # ------------------------------------------------------------------
    secret_key: str = "dev-secret-key-change-me"
    master_aes_key: str = ""  # base64 encoded 32-byte key; required in production
    admin_username: str = "admin"
    admin_password: str = "change-me"
    admin_jwt_secret: str = "dev-admin-jwt-secret-change-me"
    admin_token_ttl_minutes: int = 720
    # Google Authenticator / RFC 6238 base32 secret. Empty disables TOTP in dev.
    admin_totp_secret: str = ""
    admin_failed_login_limit: int = 5
    admin_login_lockout_minutes: int = 15
    # Customer order accounts. Falls back to SECRET_KEY when unset in dev.
    user_jwt_secret: str = ""
    user_token_ttl_days: int = 30
    login_rate_limit: str = "10/minute"
    max_session_bytes: int = 262_144
    redeem_rate_limit: str = "10/minute"
    admin_login_rate_limit: str = "10/minute"
    lookup_rate_limit: str = "30/minute"
    failed_code_limit: int = 5
    failed_code_window_minutes: int = 30

    # ------------------------------------------------------------------
    # Payments (official WeChat Pay V3 Native / Alipay F2F channels)
    # ------------------------------------------------------------------
    payment_mode: str = "mock"  # mock | live
    mock_payment_enabled: bool = True
    # Hard safety gate: production never accepts mock settlement unless this
    # environment-only switch is explicitly enabled for a controlled test.
    allow_mock_payment_in_production: bool = False
    order_expire_minutes: int = 3
    # Risk controls: large order 1/day, small order 1/30min, payment IP == order IP,
    # and new-buyer large-order manual risk hold.
    # None means "auto-enabled in production, off in local/unit tests unless overridden".
    order_risk_limits_enabled: bool | None = None
    large_order_threshold_cny: float = 200.0
    large_order_window_hours: int = 24
    small_order_cooldown_minutes: int = 30
    enforce_payment_ip_match: bool = True
    large_order_new_buyer_review_enabled: bool = False
    trusted_buyer_min_days: int = 7
    enforce_stock: bool = True
    # When a shelf is empty, keep the product sellable if the operator's desk can
    # still fill it. Off means an empty shelf always greys the buy button out.
    manual_backorder_enabled: bool = True
    # The descriptor sent to the gateway; keep it free of platform/brand words.
    official_payment_subject_prefix: str = "MOLIPLY-技术开发与算力服务"
    alipay_app_id: str = ""
    alipay_app_private_key: str = ""
    alipay_public_key: str = ""
    alipay_api_base: str = "https://openapi.alipay.com"
    alipay_notify_url: str = ""
    wechat_app_id: str = ""
    wechat_mch_id: str = ""
    wechat_mch_serial_no: str = ""
    wechat_mch_private_key: str = ""
    wechat_apiv3_key: str = ""
    wechat_platform_public_key: str = ""
    wechat_api_base: str = "https://api.mch.weixin.qq.com"
    wechat_notify_url: str = ""
    stripe_enabled: bool = True
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_cny_per_usd: float = 7.25

    # ------------------------------------------------------------------
    # Crypto checkout (NOWPayments: USDT / USDC / BTC / ETH)
    # ------------------------------------------------------------------
    crypto_enabled: bool = False
    crypto_provider: str = "nowpayments"  # nowpayments | usdt_trc20 | mock
    nowpayments_api_key: str = ""
    nowpayments_ipn_secret: str = ""
    nowpayments_api_base: str = "https://api.nowpayments.io"
    nowpayments_ipn_url: str = ""
    crypto_cny_per_usd: float = 7.20
    crypto_supported_coins: str = "USDT,USDC,BTC,ETH"
    # Self-hosted USDT-TRC20 direct collection (no third-party gateway).
    usdt_trc20_wallet_address: str = ""
    usdt_trc20_contract: str = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
    tron_api_base: str = "https://api.trongrid.io"
    tron_api_key: str = ""
    tron_confirmations: int = 19
    # Optional multi-coin direct collection. Comma-separated:
    # USDT_TRC20,USDC_ERC20,ETH,BTC
    direct_crypto_coins: str = "USDT_TRC20"
    usdc_erc20_wallet_address: str = ""
    usdc_erc20_contract: str = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
    eth_wallet_address: str = ""
    btc_wallet_address: str = ""
    etherscan_api_base: str = "https://api.etherscan.io/v2/api"
    etherscan_api_key: str = ""
    eth_confirmations: int = 12
    btc_api_base: str = "https://blockstream.info/api"
    btc_confirmations: int = 2
    crypto_btc_cny_rate: float = 0.0
    crypto_eth_cny_rate: float = 0.0
    crypto_invoice_minutes: int = 30
    crypto_payment_grace_minutes: int = 15

    @property
    def crypto_coin_list(self) -> list[str]:
        return [item.strip().upper() for item in self.crypto_supported_coins.split(",") if item.strip()]

    @property
    def nowpayments_ipn(self) -> str:
        return self.nowpayments_ipn_url or f"{self.api_base_url}/api/v1/payments/nowpayments/ipn"

    # ------------------------------------------------------------------
    # Upstream recharge channel
    # ------------------------------------------------------------------
    upstream_mode: str = "mock"  # mock | http
    upstream_api_base: str = ""
    upstream_api_key: str = ""
    upstream_api_secret: str = ""
    # Optional comma-separated host allowlist; empty means any HTTPS host.
    upstream_allowed_hosts: str = ""
    upstream_mock_delay_seconds: float = 2.0
    upstream_mock_fail_rate: float = 0.0
    upstream_max_wait_seconds: int = 180
    upstream_poll_interval_seconds: float = 5.0

    # ------------------------------------------------------------------
    # OpenAI account pre-check (optional, requires a clean US proxy)
    # ------------------------------------------------------------------
    openai_account_check_enabled: bool = False
    openai_account_check_fail_open: bool = True
    openai_api_base: str = "https://chatgpt.com"
    openai_proxy_url: str = ""

    # ------------------------------------------------------------------
    # Self-owned VCC channel (RDVCC) + residential proxy
    # ------------------------------------------------------------------
    self_vcc_enabled: bool = False
    self_vcc_dry_run: bool = True
    self_vcc_headless: bool = True
    self_vcc_min_balance: float = 22.0
    self_vcc_timeout_seconds: int = 150
    # V2 hybrid routing: PH first, US fallback, upstream last.
    routing_policy: str = "HYBRID_SELF_FIRST"
    self_vcc_ph_min_balance: float = 18.50
    self_vcc_us_min_balance: float = 22.00
    self_vcc_cancel_autorenew: bool = True
    ph_plus_amount_php: float = 999.00
    ph_pro_20x_amount_php: float = 9990.00
    ph_pro_100_amount_php: float = 4995.00
    ph_pro_200v2_amount_php: float = 9990.00
    ph_pro_500_amount_php: float = 24975.00
    us_plus_amount_usd: float = 20.00
    us_pro_20x_amount_usd: float = 200.00
    us_pro_100_amount_usd: float = 100.00
    us_pro_200v2_amount_usd: float = 200.00
    us_pro_500_amount_usd: float = 500.00
    ph_plus_cost_usd: float = 16.70
    us_plus_cost_usd: float = 20.90
    # Per-SKU card cost overrides (USD). Region defaults above apply to Plus;
    # Pro tiers consume far more per charge.
    ph_pro_100_cost_usd: float = 89.20
    us_pro_100_cost_usd: float = 100.00
    ph_pro_200_cost_usd: float = 178.40
    us_pro_200_cost_usd: float = 200.00
    ph_pro_500_cost_usd: float = 446.00
    us_pro_500_cost_usd: float = 500.00
    # Pool fuses: pause a declined card, then suspend it, then alert the operator.
    vcc_max_consecutive_failures: int = 3
    vcc_cooldown_minutes: int = 30
    vcc_pool_watermark: int = 5
    # How many different cards one order may burn through in a region before the
    # dispatcher gives up on the self-owned channel.
    vcc_card_retry_limit: int = 2
    # Shared A/B Dual-Track VCC API auto-minting (Track B: Lithic, Track A: VMCard/FotonCard/Buvei)
    vcc_auto_mint_enabled: bool = True
    vcc_issuer_track: str = "AUTO"
    lithic_api_key: str = ""
    lithic_api_base: str = "https://api.lithic.com/v1"
    lithic_spend_limit_cents: int = 2200
    vcc_api_url: str = ""
    vcc_api_key: str = ""
    vcc_api_secret: str = ""
    vcc_api_bin: str = ""
    vcc_api_spend_limit: float = 22.0
    proxy_url: str = ""
    ph_residential_proxy_url: str = ""
    us_residential_proxy_url: str = ""
    proxy_health_url: str = "https://ipinfo.io/json"
    proxy_required_country: str = "US"
    # Optional comma-separated BIN allowlist (first 6 digits) for US cards.
    us_bin_allowlist: str = ""
    rdvcc_checkout_url_template: str = ""
    # Hosts allowed to receive card data in the self-owned checkout flow.
    rdvcc_checkout_allowed_hosts: str = "chatgpt.com,*.openai.com,stripe.com,*.stripe.com"

    # ------------------------------------------------------------------
    # RDVCC 3DS mailbox (IMAP)
    # ------------------------------------------------------------------
    rdvcc_imap_host: str = ""
    rdvcc_imap_port: int = 993
    rdvcc_imap_user: str = ""
    rdvcc_imap_password: str = ""
    rdvcc_3ds_sender: str = "rdvcc"
    rdvcc_3ds_code_regex: str = r"\b(\d{6})\b"
    rdvcc_3ds_code_window_seconds: int = 90

    # ------------------------------------------------------------------
    # Self-service SMS verification (Non-VoIP numbers)
    # ------------------------------------------------------------------
    # ``sms_receive_window_seconds`` is the free re-lease window: a number that
    # receives nothing inside it is cancelled upstream and the code is released.
    sms_receive_window_seconds: int = 120
    sms_cancel_min_seconds: int = 45
    sms_default_provider: str = ""
    herosms_api_key: str = ""
    herosms_api_base: str = "https://hero-sms.com/stubs/handler_api.php"
    herosms_max_price: float = 0.0
    smspool_api_key: str = ""
    fivesim_api_key: str = ""
    # Split of traffic between suppliers; 0 disables a driver entirely.
    sms_weight_herosms: int = 50
    sms_weight_smspool: int = 50
    sms_weight_fivesim: int = 50

    # ------------------------------------------------------------------
    # Outbound delivery email (optional)
    # ------------------------------------------------------------------
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "MOLIPLY <no-reply@moliply.com>"
    smtp_use_ssl: bool = True
    # Internal alert mailbox for pool/stock alarms; empty reuses ``smtp_from``.
    ops_alert_email: str = ""

    # ------------------------------------------------------------------
    # Production hardening & observability
    # ------------------------------------------------------------------
    jit_fulfillment_enabled: bool = True
    trusted_proxies: str = "127.0.0.1/32,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
    log_format: str = "text"  # text | json
    indexnow_key: str = ""

    @property
    def trusted_proxy_list(self) -> list[str]:
        return [item.strip() for item in self.trusted_proxies.split(",") if item.strip()]

    def validate_production_config(self) -> None:
        """Fail closed on unsafe defaults when APP_ENV=production."""
        if not self.is_production:
            return
        errors: list[str] = []
        if self.debug:
            errors.append("DEBUG must be false in production")
        if self.seed_demo_inventory:
            errors.append("SEED_DEMO_INVENTORY must be false in production")
        if not self.master_aes_key.strip():
            errors.append("MASTER_AES_KEY is required in production")
        if self.admin_password == "change-me" or len(self.admin_password) < 12:
            errors.append("ADMIN_PASSWORD must be non-default and at least 12 characters in production")
        for name, value in (
            ("SECRET_KEY", self.secret_key),
            ("ADMIN_JWT_SECRET", self.admin_jwt_secret),
        ):
            lowered = (value or "").lower()
            if len(value or "") < 32 or "change-me" in lowered or lowered.startswith("dev-"):
                errors.append(f"{name} must be a strong secret (>=32 chars) in production")
        if not (self.admin_totp_secret or "").strip():
            errors.append("ADMIN_TOTP_SECRET is required in production")
        if errors:
            raise RuntimeError("Unsafe production configuration: " + "; ".join(errors))

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @property
    def alipay_notify(self) -> str:
        return self.alipay_notify_url or f"{self.api_base_url}/api/v1/payments/alipay/notify"

    @property
    def wechat_notify(self) -> str:
        return self.wechat_notify_url or f"{self.api_base_url}/api/v1/payments/wechat/notify"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
