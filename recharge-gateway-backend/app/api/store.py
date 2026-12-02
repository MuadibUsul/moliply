import logging
import time
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import require_user
from app.config import settings
from app.database import get_db
from app.models import (
    CATEGORY_LABELS,
    DELIVERY_LABELS,
    Order,
    OrderDelivery,
    OrderItem,
    OrderStatus,
    Product,
    ProductCategory,
    User,
)
from app.schemas import CouponValidateRequest, OrderCreateRequest, PaymentCreateRequest
from app.security import client_ip, create_user_token, limiter
from app.services import accounts
from app.services import orders as order_service
from app.services import telemetry
from app.services.chains import crypto_watcher
from app.services.catalog import batch_serialize_products, list_categories, money, serialize_product
from app.services.crypto import decrypt_text
from app.services.fulfillment import cce_delivery
from app.services.payments import masked_order_title

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/store", tags=["store"])

# "Popular" ranks on what the customer sees, so the seed offset counts too;
# otherwise every new product would sit behind the pre-existing catalogue.
DISPLAY_SOLD = func.coalesce(Product.base_sales_count, 0) + func.coalesce(Product.sold_count, 0)

SORT_OPTIONS = {
    "popular": (DISPLAY_SOLD.desc(), Product.sort_order.asc()),
    "price-asc": (Product.price.asc(), Product.id.asc()),
    "price-desc": (Product.price.desc(), Product.id.asc()),
    "newest": (Product.created_at.desc(), Product.id.desc()),
    "default": (Product.sort_order.asc(), Product.id.asc()),
}


_STORE_TTL_SEC = 15.0
_STORE_CACHE: dict[str, tuple[float, dict]] = {}


def _cache_get(key: str) -> dict | None:
    hit = _STORE_CACHE.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    return None


def _cache_set(key: str, val: dict, ttl: float = _STORE_TTL_SEC) -> dict:
    if len(_STORE_CACHE) > 128:
        _STORE_CACHE.clear()
    _STORE_CACHE[key] = (time.monotonic() + ttl, val)
    return val


def invalidate_store_cache() -> None:
    _STORE_CACHE.clear()


@router.get("/categories")
def categories(db: Session = Depends(get_db)) -> dict:
    cached = _cache_get("categories")
    if cached is not None:
        return cached
    return _cache_set("categories", {"items": list_categories(db)})


@router.get("/live-telemetry")
@limiter.limit(settings.lookup_rate_limit)
def live_telemetry(request: Request, db: Session = Depends(get_db)) -> dict:
    """Anonymous supply-health strip shown on the home and redeem pages."""
    cached = _cache_get("live_telemetry")
    if cached is not None:
        return cached
    return _cache_set("live_telemetry", telemetry.live_telemetry(db))


@router.get("/status")
@limiter.limit(settings.lookup_rate_limit)
def public_system_status(request: Request, db: Session = Depends(get_db)) -> dict:
    """Public real-time platform status for https://moliply.shop/status."""
    import os
    import httpx
    from sqlalchemy import text
    from app.models import utcnow
    from app.services import locks

    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False

    redis_ok = True
    try:
        r = locks._get_client()
        if r is not None:
            r.ping()
    except Exception:  # noqa: BLE001
        redis_ok = False

    relay_status = "operational"
    relay_detail = "独立网关 moliply.com 在线 · 支持桥接自动签发"
    remote_base = (os.environ.get("RELAY_BASE_URL") or "https://moliply.com").strip().rstrip("/")
    cached_relay = _cache_get("remote_relay_status")
    if cached_relay is None:
        try:
            resp = httpx.get(f"{remote_base}/v1/status", timeout=3.0)
            if resp.status_code < 300:
                cached_relay = _cache_set("remote_relay_status", resp.json(), ttl=20.0)
        except Exception:  # noqa: BLE001
            cached_relay = None
    if isinstance(cached_relay, dict):
        r_overall = str(cached_relay.get("status") or "operational")
        relay_status = "operational" if r_overall == "operational" else "degraded"
        summary = cached_relay.get("summary") or {}
        active_ch = summary.get("channels_active", 0)
        avg_ttft = summary.get("avg_ttft_ms", 0)
        relay_detail = f"独立网关 moliply.com · 活跃上游 {active_ch} 条 · 平均首字延迟 {avg_ttft} ms"

    cce_pool = cce_delivery.pool_overview()

    services = [
        {
            "key": "storefront",
            "name": "商城交易与自动发货引擎",
            "status": "operational" if (db_ok and redis_ok) else "degraded",
            "detail": "PostgreSQL + Redis 正常 · 24/7 自动锁单交付" if (db_ok and redis_ok) else "存储或缓存波动",
        },
        {
            "key": "relay",
            "name": "MOLIPLY API 统一网关（moliply.com）",
            "status": relay_status,
            "detail": relay_detail,
        },
        {
            "key": "cce",
            "name": "Claude 高权重号池（CCE Next-Gen）",
            "status": "operational" if cce_pool.get("reachable") else "degraded",
            "detail": (
                f"现成 Pro {cce_pool.get('ready_pro', 0)} · 成熟白号 {cce_pool.get('mature_free', 0)} · 养号中 {cce_pool.get('warming_free', 0)}"
                if cce_pool.get("reachable")
                else "号池控制面维护中"
            ),
        },
        {
            "key": "fulfillment",
            "name": "自助兑换 / 接码 / 家庭组履约集群",
            "status": "operational" if redis_ok else "degraded",
            "detail": "双队列 Celery 异步履约在线",
        },
    ]
    overall = "operational" if all(s["status"] == "operational" for s in services) else "degraded"
    return {
        "overall": overall,
        "updated_at": utcnow().isoformat() + "Z",
        "services": services,
    }


@router.get("/products")
def products(
    db: Session = Depends(get_db),
    category: str | None = Query(default=None),
    delivery: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=80),
    sort: str = Query(default="default"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=48),
) -> dict:
    cache_key = f"products:{(category or '').upper()}:{(delivery or '').upper()}:{sort}:{page}:{page_size}" if not q else None
    if cache_key:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

    query = db.query(Product).filter(Product.active.is_(True))
    if category and category.upper() != "ALL":
        try:
            query = query.filter(Product.category == ProductCategory(category.upper()))
        except ValueError:
            raise HTTPException(status_code=400, detail="未知的商品分类")
    if delivery:
        query = query.filter(Product.delivery_type == delivery.upper())
    if q:
        needle = f"%{q.strip()}%"
        query = query.filter(or_(Product.name.ilike(needle), Product.brand.ilike(needle), Product.subtitle.ilike(needle)))
    total = query.count()
    order_by = SORT_OPTIONS.get(sort, SORT_OPTIONS["default"])
    rows = query.order_by(*order_by).offset((page - 1) * page_size).limit(page_size).all()
    payload = {
        "items": batch_serialize_products(db, rows),
        "total": total,
        "page": page,
        "page_size": page_size,
        "categories": list_categories(db),
        "delivery_options": [{"key": key, "label": label} for key, label in DELIVERY_LABELS.items()],
    }
    return _cache_set(cache_key, payload) if cache_key else payload


@router.get("/products/{slug}")
def product_detail(slug: str, db: Session = Depends(get_db)) -> dict:
    cache_key = f"product:{slug.strip().lower()}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    query = db.query(Product).filter(Product.active.is_(True))
    if slug.isdigit():
        product = query.filter(Product.id == int(slug)).first()
    else:
        product = query.filter(Product.slug == slug).first()
    if not product:
        raise HTTPException(status_code=404, detail="商品不存在或已下架")
    return _cache_set(cache_key, {"product": serialize_product(db, product)})


@router.post("/coupons/validate")
@limiter.limit(settings.lookup_rate_limit)
def coupon_validate(payload: CouponValidateRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    try:
        coupon, discount = order_service.validate_coupon(db, payload.code, Decimal(str(payload.amount)))
    except order_service.OrderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return {
        "valid": True,
        "code": coupon.code if coupon else "",
        "discount": money(discount),
        "message": f"优惠码已生效，立减 ¥{money(discount):.2f}",
    }


@router.post("/orders", status_code=201)
@limiter.limit("20/minute")
def create_order(payload: OrderCreateRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    from app.security import decode_user_token

    auth_user: User | None = None
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        raw_tok = auth_header[7:].strip()
        if raw_tok:
            try:
                tok_data = decode_user_token(raw_tok)
                candidate = db.get(User, int(tok_data.get("sub", 0)))
                if candidate and candidate.token_version == int(tok_data.get("ver", -1)):
                    auth_user = candidate
            except Exception:  # noqa: BLE001
                auth_user = None

    try:
        user, account_created, auto_password_created = accounts.get_or_create_express_user(
            db,
            str(payload.email),
            payload.password,
            authenticated_user=auth_user,
        )
    except accounts.AccountError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    order = order_service.create_order(
        db,
        email=user.email,
        user_id=user.id,
        items=payload.items,
        coupon_code=payload.coupon_code,
        client_ip=client_ip(request),
        user_agent=request.headers.get("user-agent", "")[:200],
        ref_code=payload.ref_code,
        relay_delivery_mode=payload.relay_delivery_mode,
    )
    user_token, _ = create_user_token(user)
    return {
        "order": order_service.serialize_order(db, order, reveal=False, reveal_email=True),
        "payment_method": payload.payment_method,
        "user_token": user_token,
        "user_email": user.email,
        "account_created": account_created,
        "auto_password_created": auto_password_created,
    }


@router.get("/reseller/balance")
def reseller_balance(request: Request, db: Session = Depends(get_db)) -> dict:
    from app.services import growth

    key = request.headers.get("x-reseller-key", "")
    found = growth.find_partner_by_api_key(db, key)
    if not found:
        raise HTTPException(status_code=401, detail="无效的代理 API Key")
    code, entry = found
    return {
        "code": code,
        "name": entry.get("name", code),
        "balance_cny": round(float(entry.get("balance_cny", 0.0)), 2),
        "discount_rate": float(entry.get("commission_rate", 0.10)),
        "orders_count": int(entry.get("orders_count", 0)),
    }


@router.post("/reseller/orders", status_code=201)
@limiter.limit("60/minute")
def reseller_create_order(payload: OrderCreateRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    """B2B Wholesale Reseller API: authenticates via X-Reseller-Key, debits prepaid balance, and auto-delivers."""
    from app.services import growth

    key = request.headers.get("x-reseller-key", "")
    found = growth.find_partner_by_api_key(db, key)
    if not found:
        raise HTTPException(status_code=401, detail="无效的代理 API Key")
    partner_code, entry = found
    discount_rate = float(entry.get("commission_rate", 0.10))

    order = order_service.create_order(
        db,
        email=str(payload.email),
        items=payload.items,
        coupon_code=None,
        client_ip=client_ip(request),
        user_agent=f"reseller:{partner_code}",
        ref_code=partner_code,
    )
    wholesale_cost = (order.amount * Decimal(str(max(0.1, 1.0 - discount_rate)))).quantize(Decimal("0.01"))
    try:
        remaining = growth.deduct_reseller_balance(db, partner_code, wholesale_cost, order.order_no)
    except ValueError as exc:
        order.status = OrderStatus.CANCELLED
        db.add(order)
        db.commit()
        raise HTTPException(status_code=402, detail=str(exc)) from exc

    order_service.mark_order_paid(db, order, f"reseller:{partner_code}", f"RES-{order.order_no}")
    db.refresh(order)
    return {
        "partner": partner_code,
        "wholesale_cost_cny": float(wholesale_cost),
        "remaining_balance_cny": remaining,
        "order": order_service.serialize_order(db, order, reveal=True, reveal_email=True),
    }


@router.get("/my/orders")
def my_orders(user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    orders = order_service.find_user_orders(db, user.id)
    return {
        "email": user.email,
        "items": [order_service.serialize_order(db, order, reveal=True) for order in orders],
    }


def _get_order(db: Session, order_no: str, user: User) -> Order:
    order = db.query(Order).filter(func.upper(Order.order_no) == order_no.strip().upper()).first()
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="订单不存在")
    return order


@router.get("/orders/{order_no}")
def order_detail(
    order_no: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict:
    order = _get_order(db, order_no, user)
    return {"order": order_service.serialize_order(db, order, reveal=True)}


@router.get("/orders/{order_no}/status")
def order_status(
    order_no: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict:
    order = _get_order(db, order_no, user)
    payload = order_service.serialize_order(db, order, reveal=True)
    return {
        "order_no": order.order_no,
        "status": order.status.value,
        "status_label": payload["status_label"],
        "paid": order.status in {OrderStatus.PAID, OrderStatus.DELIVERED},
        "delivered": order.status == OrderStatus.DELIVERED,
        "stock_pending": order.stock_pending,
        "order": payload,
    }


@router.post("/orders/{order_no}/pay")
@limiter.limit("20/minute")
def pay(
    order_no: str,
    payload: PaymentCreateRequest,
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict:
    order = _get_order(db, order_no, user)
    if order.status == OrderStatus.PENDING and order.expires_at:
        from app.models import utcnow

        if order.expires_at < utcnow():
            raise HTTPException(status_code=409, detail="订单已超时，请重新下单")
    return order_service.create_payment(db, order, payload.provider, client_ip(request), payload.coin)


@router.post("/orders/{order_no}/crypto-check")
@limiter.limit("6/minute")
def crypto_check(
    order_no: str,
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict:
    order = _get_order(db, order_no, user)
    if order.payment_provider not in {"usdt_trc20", "usdc_erc20", "eth", "btc"}:
        raise HTTPException(status_code=409, detail="该订单不是 USDT-TRC20 直收订单")
    crypto_watcher.scan_pending_orders(db)
    db.expire_all()
    order = _get_order(db, order_no, user)
    return {
        "matched": order.status in {OrderStatus.PAID, OrderStatus.DELIVERED},
        "order": order_service.serialize_order(db, order, reveal=True),
    }


@router.post("/orders/{order_no}/mock-settle")
@limiter.limit("30/minute")
def mock_settle(
    order_no: str,
    request: Request,
    channel: str = Query(default="wechat"),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict:
    order = _get_order(db, order_no, user)
    order_service.settle_mock_order(db, order, channel=channel)
    order = _get_order(db, order_no, user)
    return {"order": order_service.serialize_order(db, order, reveal=True)}


@router.get("/orders/{order_no}/deliveries/{delivery_id}/bundle")
@limiter.limit("20/minute")
def download_cce_bundle(
    order_no: str,
    delivery_id: int,
    request: Request,
    os_name: str = Query(default="windows", alias="os"),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> Response:
    """Pack a ready-to-run CCE launcher zip for the customer's existing delivery key."""
    order = _get_order(db, order_no, user)
    if order.status not in {OrderStatus.PAID, OrderStatus.DELIVERED}:
        raise HTTPException(status_code=409, detail="订单尚未完成支付，无法下载整合包")
    delivery = (
        db.query(OrderDelivery)
        .join(OrderItem, OrderItem.id == OrderDelivery.order_item_id)
        .filter(OrderItem.order_id == order.id, OrderDelivery.id == delivery_id)
        .first()
    )
    if not delivery:
        raise HTTPException(status_code=404, detail="交付记录不存在")
    if delivery.kind != "CCE_DELIVERY_KEY":
        raise HTTPException(status_code=400, detail="该交付项不支持客户端整合包下载")
    try:
        payload_text = decrypt_text(delivery.payload_enc)
        filename, zip_bytes = cce_delivery.build_customer_bundle(payload_text, os_name=os_name)
    except cce_delivery.CceBundleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/payment-title-preview")
def payment_title_preview(order_no: str = Query(default="MOL202610180001")) -> dict:
    """Transparency/debug endpoint: the exact descriptor sent to the gateway."""
    if settings.is_production and not settings.debug:
        raise HTTPException(status_code=404, detail="Not found")
    return {"title": masked_order_title(order_no), "categories": CATEGORY_LABELS}
