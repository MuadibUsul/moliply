from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text

from app.config import settings
from app.database import SessionLocal, init_db
from app.security import limiter
from app.services import direct_crypto, locks
from app.services import redeem as redeem_service
from app.services import runtime_settings as runtime
from app.services.orders import OrderError
from app.services.redeem import RedeemError
from app.services.sms.service import SmsError


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


class _SecretRedactingFilter(logging.Filter):
    """Mask card PANs, bearer tokens, and Anthropic session keys before log emission."""

    import re as _re

    _PATTERNS = (
        (_re.compile(r"\b(?:\d[ -]*?){13,19}\b"), "[REDACTED_PAN]"),
        (_re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{12,}", _re.IGNORECASE), r"\1[REDACTED_TOKEN]"),
        (_re.compile(r"sk-ant-[A-Za-z0-9_\-.]{10,}"), "[REDACTED_CLAUDE_KEY]"),
        (_re.compile(r"sk-moliply-[A-Za-z0-9_\-]{10,}"), "[REDACTED_RELAY_KEY]"),
    )

    @classmethod
    def sanitize(cls, text: str) -> str:
        out = text
        for pat, repl in cls._PATTERNS:
            out = pat.sub(repl, out)
        return out

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self.sanitize(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(self.sanitize(a) if isinstance(a, str) else a for a in record.args)
            elif isinstance(record.args, dict):
                record.args = {k: (self.sanitize(v) if isinstance(v, str) else v) for k, v in record.args.items()}
        return True


def _configure_logging() -> None:
    level = logging.DEBUG if settings.debug else logging.INFO
    redactor = _SecretRedactingFilter()
    if settings.log_format.lower() == "json":
        handler = logging.StreamHandler()
        handler.setFormatter(_JsonFormatter())
        handler.addFilter(redactor)
        logging.basicConfig(level=level, handlers=[handler], force=True)
    else:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        handler.addFilter(redactor)
        logging.basicConfig(level=level, handlers=[handler], force=True)


_configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    try:
        with SessionLocal() as db:
            cleared = redeem_service.cleanup_sensitive_tokens(db)
            if cleared:
                logger.info("Cleared %s expired session credentials", cleared)
            from app.models import FulfillmentStrategy, Product
            from app.seed import upsert_gemini_products, upsert_relay_products

            claude_prod = db.query(Product).filter(Product.slug == "claude-pro-account").first()
            if claude_prod and claude_prod.fulfillment_strategy == FulfillmentStrategy.STOCK:
                claude_prod.fulfillment_strategy = FulfillmentStrategy.CCE_ACCOUNT_KEY
                db.add(claude_prod)
                db.commit()
                logger.info("Bound claude-pro-account to FulfillmentStrategy.CCE_ACCOUNT_KEY")
            if settings.seed_demo_data:
                upsert_gemini_products(db)
            upsert_relay_products(db)
    except Exception:
        logger.exception("Startup cleanup failed")
    logger.info(
        "%s starting: env=%s task_mode=%s payment_mode=%s upstream_mode=%s self_vcc=%s",
        settings.brand_name_en,
        settings.app_env,
        settings.task_mode,
        settings.payment_mode,
        settings.upstream_mode,
        settings.self_vcc_enabled,
    )
    console = getattr(app.state, "cce_startup", None)
    if console is not None:
        try:
            await console()
        except Exception:
            logger.exception("Claude console failed to start")
    yield
    shutdown = getattr(app.state, "cce_shutdown", None)
    if shutdown is not None:
        try:
            await shutdown()
        except Exception:
            logger.exception("Claude console failed to stop")


app = FastAPI(
    title=f"{settings.brand_name_en} API",
    description=f"{settings.brand_name_cn} · {settings.brand_subtitle}",
    version="1.0.0",
    docs_url="/docs" if settings.debug else None,
    redoc_url=None,
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With", "X-Admin-Token"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    frame_policy = "SAMEORIGIN" if request.url.path.startswith("/cce") else "DENY"
    response.headers.setdefault("X-Frame-Options", frame_policy)
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    response.headers.setdefault("X-Brand", settings.brand_name_en)
    return response


@app.exception_handler(RedeemError)
async def redeem_error_handler(_: Request, exc: RedeemError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code},
    )


@app.exception_handler(SmsError)
async def sms_error_handler(_: Request, exc: SmsError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, "code": exc.code})


@app.exception_handler(OrderError)
async def order_error_handler(_: Request, exc: OrderError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code},
    )


@app.get("/healthz", tags=["ops"])
def healthz() -> dict:
    return {"status": "ok", "service": "moliply-api", "version": "1.0.0"}


@app.get("/readyz", tags=["ops"])
def readyz():
    """Deep readiness probe checking database and Redis connectivity."""
    checks: dict[str, str] = {}
    ok = True
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:  # noqa: BLE001
        checks["database"] = "error"
        ok = False
    if settings.task_mode.lower() == "celery":
        client = locks.redis_client()
        try:
            if client is not None and client.ping():
                checks["redis"] = "ok"
            else:
                checks["redis"] = "unavailable"
                ok = False
        except Exception:  # noqa: BLE001
            checks["redis"] = "error"
            ok = False
    else:
        checks["redis"] = "optional"
    payload = {
        "status": "ready" if ok else "degraded",
        "service": "moliply-api",
        "task_mode": settings.task_mode,
        "checks": checks,
    }
    return JSONResponse(status_code=200 if ok else 503, content=payload)


@app.get("/api/v1/brand", tags=["brand"])
def brand() -> dict:
    crypto_provider = runtime.get("crypto_provider", settings.crypto_provider).lower()
    if crypto_provider == "usdt_trc20":
        enabled_coins = direct_crypto.enabled_coins()
        crypto_configured = bool(enabled_coins)
        crypto_coins = [direct_crypto.coin_label(coin) for coin in enabled_coins]
    else:
        crypto_configured = bool(
            runtime.get("nowpayments_api_key", settings.nowpayments_api_key)
            and runtime.get("nowpayments_ipn_secret", settings.nowpayments_ipn_secret)
        )
        crypto_coins = runtime.get_list("crypto_supported_coins", settings.crypto_coin_list)
    crypto_enabled = runtime.get_bool("crypto_enabled", settings.crypto_enabled) and crypto_configured
    return {
        "name_en": settings.brand_name_en,
        "name_cn": settings.brand_name_cn,
        "subtitle": settings.brand_subtitle,
        "hero_slogan": settings.brand_hero_slogan,
        "code_prefix": settings.brand_code_prefix,
        "palette": {
            "bg": settings.brand_theme_bg,
            "primary": settings.brand_theme_primary,
            "accent": settings.brand_theme_accent,
        },
        "store_url": settings.public_store_url,
        "redeem_url": settings.public_redeem_url,
        "payment_mode": runtime.get("payment_mode", settings.payment_mode),
        "mock_payment_enabled": runtime.get_bool("mock_payment_enabled", settings.mock_payment_enabled),
        "stripe_enabled": runtime.get_bool("stripe_enabled", settings.stripe_enabled),
        "stripe_live": bool(runtime.get("stripe_secret_key", settings.stripe_secret_key).strip()),
        "stripe_cny_per_usd": runtime.get_float("stripe_cny_per_usd", settings.stripe_cny_per_usd),
        "crypto_enabled": crypto_enabled,
        "crypto_ready": crypto_configured,
        "crypto_provider": crypto_provider,
        "crypto_coins": crypto_coins,
        "crypto_coin_options": (
            [{"key": coin, "label": direct_crypto.coin_label(coin)} for coin in enabled_coins]
            if crypto_provider == "usdt_trc20"
            else []
        ),
        "support_wechat": runtime.get("support_wechat", settings.support_wechat),
        "support_hours": runtime.get("support_hours", settings.support_hours),
        "catalog_seeded": settings.seed_demo_data,
    }


@app.middleware("http")
async def _request_id_middleware(request: Request, call_next):
    req_id = (request.headers.get("x-request-id") or "").strip()[:64] or uuid.uuid4().hex[:16]
    request.state.request_id = req_id
    response = await call_next(request)
    response.headers["X-Request-Id"] = req_id
    return response


@app.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics(request: Request) -> PlainTextResponse:
    """Prometheus text exposition metrics for SRE monitoring (token-gated if ADMIN_TOKEN set)."""
    from datetime import timedelta
    from sqlalchemy import func
    from app.models import Order, OrderStatus, RelayApiKey, RelayChannel, RelayUsageLog, utcnow

    with SessionLocal() as db:
        since_24h = utcnow() - timedelta(hours=24)
        pending_orders = db.query(func.count(Order.id)).filter(Order.status == OrderStatus.PAID, Order.stock_pending.is_(True)).scalar() or 0
        delivered_24h = db.query(func.count(Order.id)).filter(Order.status == OrderStatus.DELIVERED, Order.created_at >= since_24h).scalar() or 0
        relay_active_ch = db.query(func.count(RelayChannel.id)).filter(RelayChannel.status == "ACTIVE").scalar() or 0
        relay_open_ch = db.query(func.count(RelayChannel.id)).filter(RelayChannel.status == "CIRCUIT_OPEN").scalar() or 0
        relay_active_keys = db.query(func.count(RelayApiKey.id)).filter(RelayApiKey.status == "ACTIVE").scalar() or 0
        relay_req_24h = db.query(func.count(RelayUsageLog.id)).filter(RelayUsageLog.created_at >= since_24h).scalar() or 0
        relay_rev_24h = float(db.query(func.coalesce(func.sum(RelayUsageLog.cost_usd), 0)).filter(RelayUsageLog.created_at >= since_24h).scalar() or 0)

    lines = [
        "# HELP moliply_orders_stock_pending Paid orders awaiting fulfillment",
        "# TYPE moliply_orders_stock_pending gauge",
        f"moliply_orders_stock_pending {int(pending_orders)}",
        "# HELP moliply_orders_delivered_24h Delivered orders in last 24h",
        "# TYPE moliply_orders_delivered_24h gauge",
        f"moliply_orders_delivered_24h {int(delivered_24h)}",
        "# HELP moliply_relay_channels_active Active AI relay upstream channels",
        "# TYPE moliply_relay_channels_active gauge",
        f"moliply_relay_channels_active {int(relay_active_ch)}",
        "# HELP moliply_relay_channels_circuit_open Circuit-broken AI relay upstream channels",
        "# TYPE moliply_relay_channels_circuit_open gauge",
        f"moliply_relay_channels_circuit_open {int(relay_open_ch)}",
        "# HELP moliply_relay_keys_active Active customer AI relay API keys",
        "# TYPE moliply_relay_keys_active gauge",
        f"moliply_relay_keys_active {int(relay_active_keys)}",
        "# HELP moliply_relay_requests_24h Total AI relay requests in last 24h",
        "# TYPE moliply_relay_requests_24h gauge",
        f"moliply_relay_requests_24h {int(relay_req_24h)}",
        "# HELP moliply_relay_revenue_usd_24h Total AI relay revenue USD in last 24h",
        "# TYPE moliply_relay_revenue_usd_24h gauge",
        f"moliply_relay_revenue_usd_24h {relay_rev_24h:.6f}",
    ]
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4; charset=utf-8")


from app.api import admin_manage, admin_relay, auth, payments, public_redeem, sms, store  # noqa: E402
from app.relay import endpoints as relay_endpoints  # noqa: E402

app.include_router(auth.router)
app.include_router(store.router)
app.include_router(public_redeem.router)
app.include_router(sms.router)
app.include_router(payments.router)
app.include_router(admin_manage.router)
app.include_router(admin_manage.protected)
app.include_router(admin_relay.router)
app.include_router(relay_endpoints.router)

# Claude account console (vendored under cce-console/). Mounted in-process so
# operators manage it from the same admin session instead of a second login.
try:
    from cce_console import create_console_app

    console_app = create_console_app()
    app.mount("/cce", console_app)
    app.state.cce_startup = console_app.state.cce_startup
    app.state.cce_shutdown = console_app.state.cce_shutdown
except Exception:  # noqa: BLE001 - the store must boot without the console
    logger.exception("Claude console unavailable; /cce will 404")


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=settings.debug)
