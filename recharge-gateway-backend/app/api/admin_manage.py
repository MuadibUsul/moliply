import logging
import os
from datetime import datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    AccountInventory,
    ActivationCode,
    AuditLog,
    ChannelMode,
    CodeStatus,
    Coupon,
    DeliveryType,
    FreeAccountPool,
    FreeAccountStatus,
    FulfillmentStrategy,
    InventoryStatus,
    JitAccountJob,
    JitJobState,
    Order,
    OrderStatus,
    Product,
    ProductCategory,
    ProductVariant,
    RegionPreference,
    RechargeState,
    RechargeTask,
    SKU_LABELS,
    SkuType,
    User,
    VccCard,
    VccStatus,
    utcnow,
)
from app.schemas import (
    AccountImportRequest,
    AdminLoginRequest,
    AdminResetPasswordRequest,
    CodeGenerateRequest,
    CodeImportRequest,
    CodeStatusRequest,
    CouponCreateRequest,
    CouponUpdateRequest,
    FreeAccountImportRequest,
    OrderActionReasonRequest,
    ProductCreateRequest,
    ProductUpdateRequest,
    SettingsUpdateRequest,
    SupplierConfigRequest,
    VariantUpdateRequest,
    VccCardBatchImportRequest,
    VccCardCalibrateRequest,
    VccCardCreateRequest,
    VccCardPasteImportRequest,
    RoutingPolicyRequest,
    VccCardUpdateRequest,
)
from app.services.accounts import hash_password
from app.security import (
    admin_login_guard,
    decode_admin_token,
    client_ip,
    create_admin_token,
    limiter,
    require_admin,
    revoke_admin_token,
    verify_admin_password,
    verify_admin_totp,
)
from app.services import card_import
from app.services import channel_dispatcher
from app.services import region_router
from app.services import orders as order_service
from app.services import redeem as redeem_service
from app.services import feishu
from app.services import runtime_settings
from app.services.errors import RechargeError
from app.services.catalog import available_stock, money, serialize_product
from app.services.code_generator import generate_code, is_valid_code_format, normalize_code
from app.services.crypto import (
    card_fingerprint,
    decrypt_text,
    encrypt_text,
    luhn_valid,
    mask_card_number,
    mask_email,
)
from app.services.fulfillment import self_vcc_circuit, vcc_pool_scheduler
from app.services.upstream_provider import UpstreamProvider

logger = logging.getLogger(__name__)
ADMIN_COOKIE = "moliply_admin"
router = APIRouter(prefix="/api/v1/admin", tags=["admin-public"])
protected = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])

CODE_STATUS_LABELS = {
    "UNUSED": "未使用",
    "LOCKED": "执行中",
    "USED": "已核销",
    "DISABLED": "已作废",
}
TASK_STATUS_LABELS = {
    "PENDING": "排队中",
    "CHECKING_ACCOUNT": "核验账号",
    "CREATING_CHECKOUT": "创建支付",
    "PAYING": "提交支付",
    "AWAITING_3DS": "等待 3DS",
    "SUCCESS": "充值成功",
    "FAILED": "充值失败",
}
VCC_STATUS_LABELS = {"ACTIVE": "可用", "EXHAUSTED": "待销卡回血", "SUSPENDED": "风控挂起", "CLOSED": "已销卡"}


@router.post("/login")
@limiter.limit(settings.admin_login_rate_limit)
def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    import secrets

    ip = client_ip(request)
    guard_key = ip or "unknown"
    if admin_login_guard.is_blocked(guard_key):
        raise HTTPException(
            status_code=429,
            detail=f"登录失败次数过多，请 {settings.admin_login_lockout_minutes} 分钟后再试",
        )

    username_ok = secrets.compare_digest(payload.username, settings.admin_username)
    password_ok = verify_admin_password(payload.password)
    totp_ok = verify_admin_totp(payload.totp_code)
    if not (username_ok and password_ok and totp_ok):
        reason = "invalid_credentials" if not (username_ok and password_ok) else "invalid_totp"
        count = admin_login_guard.register_failure(guard_key)
        try:
            db.add(
                AuditLog(
                    actor=payload.username[:64],
                    action="admin.login_failed",
                    entity_type="admin",
                    entity_id=payload.username[:64],
                    detail=reason,
                    ip=ip,
                )
            )
            db.commit()
        except Exception:
            db.rollback()
        if count >= settings.admin_failed_login_limit:
            feishu.dispatch_security_alert(
                "MOLIPLY 后台登录失败告警",
                {
                    "管理员账号": payload.username[:64],
                    "来源 IP": ip,
                    "连续失败": count,
                    "锁定分钟": settings.admin_login_lockout_minutes,
                    "说明": "已触发后台登录锁定，请排查是否为暴力破解或密码泄露",
                },
            )
            raise HTTPException(
                status_code=429,
                detail=f"登录失败次数过多，已临时锁定 {settings.admin_login_lockout_minutes} 分钟",
            )
        raise HTTPException(status_code=401, detail="用户名、密码或动态验证码错误")
    admin_login_guard.clear(guard_key)
    try:
        db.add(
            AuditLog(
                actor=payload.username,
                action="admin.login",
                entity_type="admin",
                entity_id=payload.username,
                detail="success",
                ip=ip,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
    token, ttl = create_admin_token(payload.username)
    # Mirrored into a cookie so same-origin pieces (the CCE console behind
    # Caddy) can be authenticated without a second password.
    response.set_cookie(
        ADMIN_COOKIE,
        token,
        max_age=ttl,
        httponly=True,
        secure=not settings.debug,
        samesite="lax",
        path="/",
    )
    return {"token": token, "expires_in": ttl, "username": payload.username}


@router.post("/logout")
def admin_logout(request: Request, response: Response) -> dict:
    cookie_token = request.cookies.get(ADMIN_COOKIE, "")
    header = request.headers.get("authorization", "")
    bearer_token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    if cookie_token:
        revoke_admin_token(cookie_token)
    if bearer_token:
        revoke_admin_token(bearer_token)
    response.delete_cookie(ADMIN_COOKIE, path="/")
    return {"ok": True}


@router.get("/session")
def admin_session(request: Request) -> dict:
    """Liveness probe for Caddy ``forward_auth`` on the CCE console.

    Accepts the cookie or a bearer token. Returns 200 only for a valid admin
    session, and passes the CCE admin token back in a header so the reverse
    proxy can inject it downstream.
    """
    token = request.cookies.get(ADMIN_COOKIE, "")
    if not token:
        header = request.headers.get("authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    if not token:
        raise HTTPException(status_code=401, detail="请先登录运营后台")
    payload = decode_admin_token(token)
    return {"ok": True, "sub": payload.get("sub", "")}


def _serialize_code(db: Session, code: ActivationCode) -> dict:
    from app.models import OrderItem

    product_name = ""
    if code.order_item_id:
        item = db.get(OrderItem, code.order_item_id)
        product_name = f"{item.product_name} · {item.spec_label}".strip(" ·") if item else ""
    return {
        "id": code.id,
        "code": code.code,
        "sku_type": code.sku_type.value,
        "sku_label": SKU_LABELS.get(code.sku_type.value, code.sku_type.value),
        "channel_mode": code.channel_mode.value,
        "preferred_region": code.preferred_region.value,
        "status": code.status.value,
        "status_label": CODE_STATUS_LABELS.get(code.status.value, code.status.value),
        "bound_email_masked": mask_email(code.bound_account_email) if code.bound_account_email else None,
        "product_name": product_name,
        "note": code.note,
        "created_at": code.created_at.isoformat() + "Z",
        "used_at": code.used_at.isoformat() + "Z" if code.used_at else None,
    }


def _serialize_task(db: Session, task: RechargeTask) -> dict:
    payload = redeem_service.serialize_task(db, task)
    payload["target_email_full"] = task.target_email
    payload["attempts"] = task.attempts
    payload["upstream_order_no"] = task.upstream_order_no
    payload["vcc_card_id"] = task.vcc_card_id
    payload["state_label"] = TASK_STATUS_LABELS.get(task.state.value, task.state.value)
    return payload


@protected.get("/overview")
def overview(days: int = Query(default=12, ge=7, le=30), db: Session = Depends(get_db)) -> dict:
    now = utcnow()
    today_start = datetime(now.year, now.month, now.day)
    orders_total = db.query(func.count(Order.id)).scalar() or 0
    revenue_today = (
        db.query(func.coalesce(func.sum(Order.amount), 0))
        .filter(Order.paid_at >= today_start, Order.status.in_([OrderStatus.PAID, OrderStatus.DELIVERED]))
        .scalar()
        or Decimal("0")
    )
    pending_orders = db.query(func.count(Order.id)).filter(Order.status == OrderStatus.PENDING).scalar() or 0
    paid_orders = (
        db.query(func.count(Order.id))
        .filter(Order.status.in_([OrderStatus.PAID, OrderStatus.DELIVERED]))
        .scalar()
        or 0
    )
    delivered_orders = db.query(func.count(Order.id)).filter(Order.status == OrderStatus.DELIVERED).scalar() or 0
    delivery_rate = round(delivered_orders / paid_orders * 100, 1) if paid_orders else 0.0

    start = today_start - timedelta(days=days - 1)
    rows = (
        db.query(func.date(Order.created_at), func.count(Order.id))
        .filter(Order.created_at >= start)
        .group_by(func.date(Order.created_at))
        .all()
    )
    counts = {str(row[0]): int(row[1]) for row in rows}
    trend = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        key = day.strftime("%Y-%m-%d")
        trend.append({"date": day.strftime("%m-%d"), "key": key, "count": counts.get(key, 0)})

    code_rows = db.query(ActivationCode.status, func.count(ActivationCode.id)).group_by(ActivationCode.status).all()
    code_counts = {status.value: int(count) for status, count in code_rows}
    codes_total = sum(code_counts.values())

    task_rows = db.query(RechargeTask.state, func.count(RechargeTask.task_id)).group_by(RechargeTask.state).all()
    task_counts = {state.value: int(count) for state, count in task_rows}

    manual_review = (
        db.query(func.count(RechargeTask.task_id))
        .join(ActivationCode, ActivationCode.id == RechargeTask.code_id)
        .filter(RechargeTask.state == RechargeState.FAILED, ActivationCode.status == CodeStatus.LOCKED)
        .scalar()
        or 0
    )
    stock_pending_orders = (
        db.query(func.count(Order.id))
        .filter(Order.status == OrderStatus.PAID, Order.stock_pending.is_(True))
        .scalar()
        or 0
    )

    latest = db.query(Order).order_by(Order.created_at.desc()).limit(6).all()
    upstream = UpstreamProvider().channel_status()
    self_vcc = {
        "name": "自营 VCC 通道",
        "status": "online" if runtime_settings.get_bool("self_vcc_enabled", settings.self_vcc_enabled) else "disabled",
        "label": "已启用" if runtime_settings.get_bool("self_vcc_enabled", settings.self_vcc_enabled) else "未启用",
        "detail": "演练模式" if runtime_settings.get_bool("self_vcc_dry_run", settings.self_vcc_dry_run) else "实盘模式",
    }
    from app.services import growth

    return {
        "stats": {
            "orders_total": orders_total,
            "revenue_today": money(revenue_today),
            "pending_orders": pending_orders,
            "delivery_success_rate": delivery_rate,
            "codes_total": codes_total,
            "codes_unused": code_counts.get("UNUSED", 0),
            "codes_locked": code_counts.get("LOCKED", 0),
            "codes_used": code_counts.get("USED", 0),
            "tasks_total": sum(task_counts.values()),
            "tasks_success": task_counts.get("SUCCESS", 0),
            "tasks_failed": task_counts.get("FAILED", 0),
            "manual_review": manual_review,
            "stock_pending_orders": int(stock_pending_orders),
        },
        "unit_economics": growth.compute_unit_economics(db, days=days),
        "trend": trend,
        "channels": [
            {**upstream, "detail": "模拟模式" if settings.upstream_mode == "mock" else "实盘模式"},
            self_vcc,
            {
                "name": "待人工处理",
                "status": "attention" if manual_review else "online",
                "label": f"{manual_review} 个任务需要检查" if manual_review else "暂无积压",
                "detail": "人工复核",
            },
        ],
        "latest_orders": [
            order_service.serialize_order(db, order, reveal=False, reveal_email=False) for order in latest
        ],
    }


@protected.get("/affiliates")
def admin_list_affiliates(db: Session = Depends(get_db)) -> dict:
    from app.services import growth

    return {"items": growth.list_partners(db)}


@protected.post("/affiliates")
def admin_create_affiliate(
    code: str = Query(..., min_length=2, max_length=24),
    name: str = Query(default="", max_length=64),
    commission_rate: float = Query(default=0.15, ge=0.0, le=0.5),
    enable_reseller_api: bool = Query(default=True),
    initial_balance_cny: float = Query(default=0.0, ge=0.0, le=1_000_000.0),
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    from app.services import growth

    try:
        return growth.create_partner(
            db,
            code=code,
            name=name or code,
            commission_rate=commission_rate,
            enable_reseller_api=enable_reseller_api,
            initial_balance_cny=initial_balance_cny,
            actor=admin.get("sub", "admin"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@protected.post("/affiliates/{code}/topup")
def admin_topup_affiliate(
    code: str,
    amount_cny: float = Query(..., ge=-100_000.0, le=1_000_000.0),
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    from app.services import growth

    try:
        return growth.topup_partner(db, code, amount_cny, actor=admin.get("sub", "admin"))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@protected.get("/orders")
def admin_orders(
    db: Session = Depends(get_db),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=160),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict:
    query = db.query(Order)
    if status and status.upper() != "ALL":
        try:
            query = query.filter(Order.status == OrderStatus(status.upper()))
        except ValueError:
            raise HTTPException(status_code=400, detail="未知订单状态")
    if q:
        needle = f"%{q.strip()}%"
        query = query.filter(or_(Order.order_no.ilike(needle), Order.email.ilike(needle)))
    total = query.count()
    rows = (
        query.order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [order_service.serialize_order(db, order, reveal=True, reveal_email=True) for order in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@protected.get("/orders/{order_no}")
def admin_order_detail(order_no: str, db: Session = Depends(get_db)) -> dict:
    order = db.query(Order).filter(func.upper(Order.order_no) == order_no.upper()).first()
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    return {"order": order_service.serialize_order(db, order, reveal=True, reveal_email=True)}


@protected.post("/orders/{order_no}/fulfill")
def admin_fulfill(order_no: str, db: Session = Depends(get_db), admin: dict = Depends(require_admin)) -> dict:
    order = db.query(Order).filter(func.upper(Order.order_no) == order_no.upper()).first()
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status == OrderStatus.PENDING:
        raise HTTPException(status_code=409, detail="订单尚未支付，不能发货")
    order_service.fulfill_order(db, order)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="order.fulfill",
            entity_type="order",
            entity_id=order.order_no,
            detail="manual retry",
        )
    )
    db.commit()
    return {"order": order_service.serialize_order(db, order, reveal=True, reveal_email=True)}


@protected.post("/orders/{order_no}/mark-paid")
def admin_mark_paid(order_no: str, db: Session = Depends(get_db), admin: dict = Depends(require_admin)) -> dict:
    order = db.query(Order).filter(func.upper(Order.order_no) == order_no.upper()).first()
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status != OrderStatus.PENDING:
        raise HTTPException(status_code=409, detail="订单当前状态不可标记为已支付")
    order_service.mark_order_paid(db, order, "manual", f"MANUAL-{order.order_no}")
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="order.mark_paid",
            entity_type="order",
            entity_id=order.order_no,
            detail="manual settlement",
        )
    )
    db.commit()
    return {"order": order_service.serialize_order(db, order, reveal=True, reveal_email=True)}


@protected.post("/users/reset-password")
def admin_reset_user_password(
    payload: AdminResetPasswordRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    user = (
        db.query(User)
        .filter(func.lower(User.email) == str(payload.email).strip().lower())
        .first()
    )
    if not user:
        raise HTTPException(status_code=404, detail="该邮箱没有对应的订单账户")
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    db.add(user)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="user.reset_password",
            entity_type="user",
            entity_id=str(user.id),
            detail=user.email,
        )
    )
    db.commit()
    return {"ok": True, "email": user.email, "message": "密码已重置，旧登录凭证已失效"}


@protected.post("/sso/relay-admin")
def admin_sso_relay_console() -> dict:
    """Mint a signed admin SSO jump URL into https://moliply.com/admin."""
    import httpx

    remote_base = (os.environ.get("RELAY_BASE_URL") or "").strip().rstrip("/")
    remote_secret = (os.environ.get("RELAY_INTERNAL_SECRET") or "").strip()
    public_relay = (os.environ.get("PUBLIC_RELAY_URL") or "https://moliply.com").strip().rstrip("/")
    if remote_base and remote_secret:
        try:
            resp = httpx.post(
                f"{remote_base}/internal/sso/mint-admin-ticket",
                headers={"X-Relay-Internal-Secret": remote_secret},
                timeout=6.0,
            )
            if resp.status_code < 300:
                url = str(resp.json().get("url") or "")
                if url:
                    return {"url": url, "sso": True}
        except Exception:  # noqa: BLE001
            pass
    return {"url": f"{public_relay}/admin", "sso": False}


@protected.get("/settings")
def admin_get_settings(db: Session = Depends(get_db)) -> dict:
    data = runtime_settings.public_settings()
    store_base = settings.public_store_url.rstrip("/")
    data["callbacks"] = {
        "alipay": runtime_settings.get("alipay_notify_url"),
        "wechat": runtime_settings.get("wechat_notify_url"),
        "stripe": f"{store_base}/api/v1/payments/stripe/webhook",
        "nowpayments": runtime_settings.get("nowpayments_ipn_url"),
    }
    data["feishu_event_options"] = feishu.event_options()
    data["recent_notifications"] = feishu.recent_logs(db)
    return data


@protected.post("/feishu/test")
def admin_test_feishu(
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    result = feishu.send_test_message(admin.get("sub", "admin"))
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="feishu.test",
            entity_type="notification",
            entity_id="feishu",
            detail=result.get("status", ""),
        )
    )
    db.commit()
    return {"result": result, "recent_notifications": feishu.recent_logs(db)}


@protected.patch("/settings")
def admin_update_settings(
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    try:
        result = runtime_settings.update_settings(
            db,
            payload.values,
            payload.clear_secrets,
            actor=admin.get("sub", "admin"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="settings.update",
            entity_type="platform_setting",
            entity_id="runtime",
            detail=f"keys={','.join(sorted(payload.values.keys()))[:450]}",
        )
    )
    db.commit()
    store_base = settings.public_store_url.rstrip("/")
    result["callbacks"] = {
        "alipay": runtime_settings.get("alipay_notify_url"),
        "wechat": runtime_settings.get("wechat_notify_url"),
        "stripe": f"{store_base}/api/v1/payments/stripe/webhook",
        "nowpayments": runtime_settings.get("nowpayments_ipn_url"),
    }
    result["feishu_event_options"] = feishu.event_options()
    result["recent_notifications"] = feishu.recent_logs(db)
    return result


@protected.get("/codes")
def admin_codes(
    db: Session = Depends(get_db),
    status: str | None = Query(default=None),
    sku_type: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict:
    query = db.query(ActivationCode)
    if status and status.upper() != "ALL":
        try:
            query = query.filter(ActivationCode.status == CodeStatus(status.upper()))
        except ValueError:
            raise HTTPException(status_code=400, detail="未知卡密状态")
    if sku_type and sku_type.upper() != "ALL":
        try:
            query = query.filter(ActivationCode.sku_type == SkuType(sku_type.upper()))
        except ValueError:
            raise HTTPException(status_code=400, detail="未知 SKU")
    if q:
        query = query.filter(ActivationCode.code.ilike(f"%{q.strip().upper()}%"))
    total = query.count()
    rows = (
        query.order_by(ActivationCode.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    status_rows = db.query(ActivationCode.status, func.count(ActivationCode.id)).group_by(ActivationCode.status).all()
    counts = {status_value.value: int(count) for status_value, count in status_rows}
    return {
        "items": [_serialize_code(db, code) for code in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "stats": {
            "total": sum(counts.values()),
            "unused": counts.get("UNUSED", 0),
            "locked": counts.get("LOCKED", 0),
            "used": counts.get("USED", 0),
            "disabled": counts.get("DISABLED", 0),
        },
        "sku_options": [{"key": key, "label": label} for key, label in SKU_LABELS.items()],
    }


@protected.post("/orders/{order_no}/approve-risk")
def admin_approve_risk_order(
    order_no: str,
    request: Request,
    note: str = Query(default="", max_length=200),
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    """Approve a risk-held new-buyer large order and immediately fulfill it."""
    order = order_service.approve_risk_review_order(
        db,
        order_no,
        note=note,
        actor=admin.get("sub", "admin"),
        ip=client_ip(request),
    )
    return {"order": order_service.serialize_order(db, order, reveal=True, reveal_email=True)}


@protected.post("/orders/{order_no}/refund-and-revoke")
def admin_refund_and_revoke_order(
    order_no: str,
    request: Request,
    reason: str = Query(default="", max_length=200),
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    """Mark an order REFUNDED, disable its activation codes, and remotely revoke any CCE delivery keys."""
    return order_service.refund_and_revoke_order(
        db,
        order_no,
        reason=reason,
        actor=admin.get("sub", "admin"),
        ip=client_ip(request),
    )


@protected.post("/codes/generate")
def admin_generate_codes(
    payload: CodeGenerateRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    created: list[str] = []
    seen: set[str] = set()
    attempts = 0
    while len(created) < payload.count and attempts < payload.count * 20:
        attempts += 1
        value = generate_code()
        if value in seen:
            continue
        if db.query(ActivationCode.id).filter(ActivationCode.code == value).first():
            continue
        seen.add(value)
        db.add(
            ActivationCode(
                code=value,
                sku_type=SkuType(payload.sku_type),
                channel_mode=ChannelMode(payload.channel_mode),
                preferred_region=RegionPreference(payload.preferred_region),
                status=CodeStatus.UNUSED,
                note=payload.note,
            )
        )
        created.append(value)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="codes.generate",
            entity_type="activation_code",
            entity_id="batch",
            detail=f"count={len(created)} sku={payload.sku_type}",
        )
    )
    db.commit()
    auto_fulfilled = order_service.fulfill_pending_backorders(db) if created else 0
    return {"created": len(created), "codes": created[:50], "sku_type": payload.sku_type, "auto_fulfilled": auto_fulfilled}


@protected.post("/codes/import")
def admin_import_codes(
    payload: CodeImportRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    created: list[str] = []
    skipped = 0
    seen: set[str] = set()
    lines = [line.strip() for line in payload.text.splitlines() if line.strip()]
    for line in lines:
        parts = [part.strip() for part in line.replace("\t", ",").split(",")]
        raw_code = parts[0]
        upstream_code = parts[1] if len(parts) > 1 else ""
        normalized = normalize_code(raw_code)
        if is_valid_code_format(normalized):
            local_code = normalized
        else:
            local_code = generate_code()
            upstream_code = upstream_code or raw_code
        if local_code in seen:
            skipped += 1
            continue
        if db.query(ActivationCode.id).filter(ActivationCode.code == local_code).first():
            skipped += 1
            continue
        seen.add(local_code)
        db.add(
            ActivationCode(
                code=local_code,
                sku_type=SkuType(payload.sku_type),
                channel_mode=ChannelMode(payload.channel_mode),
                preferred_region=RegionPreference(payload.preferred_region),
                status=CodeStatus.UNUSED,
                upstream_code_enc=encrypt_text(upstream_code) if upstream_code else None,
                note=payload.note or "批量导入",
            )
        )
        created.append(local_code)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="codes.import",
            entity_type="activation_code",
            entity_id="batch",
            detail=f"created={len(created)} skipped={skipped}",
        )
    )
    db.commit()
    auto_fulfilled = order_service.fulfill_pending_backorders(db) if created else 0
    return {"created": len(created), "skipped": skipped, "codes": created[:20], "auto_fulfilled": auto_fulfilled}


@protected.patch("/codes/{code_id}/status")
def admin_code_status(
    code_id: int,
    payload: CodeStatusRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    code = db.get(ActivationCode, code_id)
    if not code:
        raise HTTPException(status_code=404, detail="激活码不存在")
    target = CodeStatus(payload.status)
    if target == CodeStatus.DISABLED:
        if code.status != CodeStatus.UNUSED:
            raise HTTPException(status_code=409, detail="仅未使用的激活码可以作废")
        if code.order_item_id is not None:
            raise HTTPException(status_code=409, detail="该激活码已交付给客户订单，请通过订单退款流程作废")
        code.status = CodeStatus.DISABLED
    elif target == CodeStatus.UNUSED:
        if code.status != CodeStatus.DISABLED:
            raise HTTPException(status_code=409, detail="仅已作废的激活码可以恢复")
        code.status = CodeStatus.UNUSED
    db.add(code)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="code.status",
            entity_type="activation_code",
            entity_id=str(code.id),
            detail=target.value,
        )
    )
    db.commit()
    return {"item": _serialize_code(db, code)}


@protected.get("/tasks")
def admin_tasks(
    db: Session = Depends(get_db),
    state: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=160),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict:
    query = db.query(RechargeTask)
    if state and state.upper() != "ALL":
        try:
            query = query.filter(RechargeTask.state == RechargeState(state.upper()))
        except ValueError:
            raise HTTPException(status_code=400, detail="未知任务状态")
    if q:
        needle = f"%{q.strip()}%"
        query = query.filter(or_(RechargeTask.task_id.ilike(needle), RechargeTask.target_email.ilike(needle)))
    total = query.count()
    rows = query.order_by(RechargeTask.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [_serialize_task(db, task) for task in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@protected.post("/tasks/{task_id}/retry")
def admin_retry_task(
    task_id: str,
    request: Request,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    task = redeem_service.retry_task(db, task_id, client_ip(request))
    return {"task": _serialize_task(db, task)}


@protected.post("/tasks/{task_id}/resolve")
def admin_resolve_task(
    task_id: str,
    request: Request,
    success: bool = Query(default=True),
    note: str = Query(default="", max_length=250),
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    """Close a manual-review task after the operator checked the upstream."""
    task = redeem_service.resolve_manually(db, task_id, success, note, client_ip(request))
    return {"task": _serialize_task(db, task)}


@protected.post("/tasks/cleanup")
def admin_cleanup_tokens(db: Session = Depends(get_db)) -> dict:
    count = redeem_service.cleanup_sensitive_tokens(db)
    return {"cleared": count}


@router.get("/tasks/{task_id}/evidence")
def admin_task_evidence(task_id: str, request: Request, db: Session = Depends(get_db)):
    """Serve the failure screenshot a self-VCC run captured.

    Lives on the public router because an ``<a href>`` cannot attach a bearer
    header; the login cookie is accepted instead, falling back to the token.
    The stored path is resolved and confined to the artifact directory.
    """
    from pathlib import Path

    from fastapi.responses import FileResponse

    if not _evidence_viewer_allowed(request):
        raise HTTPException(status_code=401, detail="请先登录运营后台")

    task = db.get(RechargeTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="充值任务不存在")
    if not task.evidence_path:
        raise HTTPException(status_code=404, detail="该任务没有失败现场快照")
    path = Path(task.evidence_path).resolve()
    artifact_dir = Path(os.getenv("ARTIFACT_DIR", "/tmp/moliply_artifacts")).resolve()
    if artifact_dir not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="快照文件已清理或不在快照目录内")
    return FileResponse(path, media_type="image/png", filename=path.name)


def _evidence_viewer_allowed(request: Request) -> bool:
    token = request.cookies.get(ADMIN_COOKIE, "")
    if not token:
        header = request.headers.get("authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    if not token:
        return False
    try:
        decode_admin_token(token)
    except HTTPException:
        return False
    return True


def _create_vcc_card(
    db: Session,
    payload: VccCardCreateRequest,
    actor: str,
    ip: str = "",
) -> tuple[VccCard, str]:
    digits = "".join(ch for ch in payload.card_number if ch.isdigit())
    if not luhn_valid(digits):
        raise HTTPException(status_code=400, detail="卡号未通过 Luhn 校验")
    if payload.billing_address.country != "US":
        raise HTTPException(status_code=400, detail="美国账单地址的 country 必须为 US")
    if payload.ph_billing_address and payload.ph_billing_address.country != "PH":
        raise HTTPException(status_code=400, detail="菲律宾账单地址的 country 必须为 PH")
    allowed_bins = {
        value.strip()
        for value in runtime_settings.get("us_bin_allowlist", settings.us_bin_allowlist).split(",")
        if value.strip()
    }
    if allowed_bins and digits[:6] not in allowed_bins:
        raise HTTPException(status_code=400, detail="卡 BIN 不在已配置的美国 BIN 白名单中")
    fingerprint = card_fingerprint(digits)
    existing = db.query(VccCard.id).filter(VccCard.card_fingerprint == fingerprint).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"该卡号已录入（卡片 #{existing[0]}）")
    card = VccCard(
        provider=payload.provider,
        card_bin=digits[:6],
        card_fingerprint=fingerprint,
        card_number_enc=encrypt_text(digits),
        cvv_enc=encrypt_text(payload.cvv),
        exp_month=payload.exp_month.zfill(2),
        exp_year=payload.exp_year[-2:],
        holder_name=payload.holder_name,
        billing_address_json=payload.billing_address.model_dump(),
        ph_billing_address_json=payload.ph_billing_address.model_dump() if payload.ph_billing_address else None,
        three_ds_email_account=payload.three_ds_email_account,
        available_balance=Decimal(str(payload.available_balance)),
        max_bind_count=payload.max_bind_count,
        proxy_url=payload.proxy_url,
        timezone_id=payload.timezone_id,
        locale=payload.locale,
        status=VccStatus.ACTIVE,
    )
    db.add(card)
    db.add(
        AuditLog(
            actor=actor,
            action="vcc.add",
            entity_type="vcc_card",
            entity_id=digits[-4:],
            detail=f"bin={card.card_bin} ph={bool(card.ph_billing_address_json)} proxy={bool(card.proxy_url)}",
            ip=ip,
        )
    )
    db.commit()
    return card, digits


@protected.get("/cards")
def admin_cards(db: Session = Depends(get_db)) -> dict:
    cards = db.query(VccCard).order_by(VccCard.created_at.desc()).all()
    items = []
    for card in cards:
        try:
            masked = mask_card_number(decrypt_text(card.card_number_enc))
        except Exception:
            masked = "****"
        items.append(
            {
                "id": card.id,
                "provider": card.provider,
                "card_bin": card.card_bin,
                "card_masked": masked,
                "exp_month": card.exp_month,
                "exp_year": card.exp_year,
                "holder_name": card.holder_name,
                "has_ph_billing": bool(card.ph_billing_address_json),
                "proxy_bound": bool(card.proxy_url),
                "timezone_id": card.timezone_id,
                "locale": card.locale,
                "three_ds_email_masked": mask_email(card.three_ds_email_account) if card.three_ds_email_account else None,
                "available_balance": money(card.available_balance),
                "reserved_balance": money(card.reserved_balance or 0),
                "max_bind_count": card.max_bind_count,
                "current_bind_count": card.current_bind_count,
                "failed_count": card.failed_count,
                "consecutive_failures": card.consecutive_failures,
                "cooling_down": bool(card.cooldown_until and card.cooldown_until > utcnow()),
                "cooldown_until": (card.cooldown_until.isoformat() + "Z") if card.cooldown_until else None,
                "last_error": card.last_error,
                "is_locked": card.is_locked,
                "total_used_count": card.total_used_count,
                "status": card.status.value,
                "status_label": VCC_STATUS_LABELS.get(card.status.value, card.status.value),
                "created_at": card.created_at.isoformat() + "Z",
            }
        )
    return {
        "items": items,
        "summary": {
            "total": len(items),
            "active": sum(1 for item in items if item["status"] == "ACTIVE"),
            "suspended": sum(1 for item in items if item["status"] == "SUSPENDED"),
            "available": sum(
                1
                for item in items
                if item["status"] == "ACTIVE"
                and item["current_bind_count"] < item["max_bind_count"]
                and not item["is_locked"]
            ),
            "cooling": sum(1 for item in items if item["cooling_down"]),
            "exhausted": sum(1 for item in items if item["status"] == "EXHAUSTED"),
            "closed": sum(1 for item in items if item["status"] == "CLOSED"),
        },
    }


@protected.post("/cards")
def admin_add_card(
    payload: VccCardCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    card, digits = _create_vcc_card(db, payload, admin.get("sub", "admin"), client_ip(request))
    return {"id": card.id, "card_masked": mask_card_number(digits), "status": card.status.value}


@protected.post("/cards/mint")
def admin_mint_card(
    request: Request,
    spend_limit_usd: float = Query(default=22.0, ge=1.0, le=1000.0),
    zip_code: str = Query(default="97204", max_length=16),
    max_bind_count: int = Query(default=1, ge=1, le=20),
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    """Mint a virtual card via the shared A/B Dual-Track VCC Issuer API into MOLIPLY's VccCard pool."""
    card = vcc_pool_scheduler.mint_card_to_pool(
        db,
        region="US",
        spend_limit_usd=Decimal(str(spend_limit_usd)),
        zip_code=zip_code,
        max_bind_count=max_bind_count,
        actor=admin.get("sub", "admin"),
    )
    if card is None:
        raise HTTPException(
            status_code=400,
            detail="A/B 双轨 API 自动开卡未返回有效卡号，请检查 LITHIC_API_KEY 或 VCC_API_URL / VCC_API_KEY 配置",
        )
    digits = decrypt_text(card.card_number_enc)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="vcc.api_mint",
            entity_type="vcc_card",
            entity_id=str(card.id),
            detail=f"provider={card.provider} bin={card.card_bin} limit={spend_limit_usd}",
            ip=client_ip(request),
        )
    )
    db.commit()
    return {
        "id": card.id,
        "provider": card.provider,
        "card_bin": card.card_bin,
        "card_masked": mask_card_number(digits),
        "available_balance": money(card.available_balance),
        "status": card.status.value,
    }


@protected.post("/cards/batch-import")
def admin_batch_import_cards(
    payload: VccCardBatchImportRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    created = 0
    skipped = 0
    failed: list[str] = []
    for index, item in enumerate(payload.cards, start=1):
        try:
            _create_vcc_card(db, item, admin.get("sub", "admin"), client_ip(request))
            created += 1
        except HTTPException as exc:
            db.rollback()
            if exc.status_code == 409:
                skipped += 1
                failed.append(f"第 {index} 张：{exc.detail}")
                continue
            failed.append(str(exc.detail))
    return {"created": created, "skipped": skipped, "failed": failed}


DEFAULT_US_BILLING = {
    "line1": "1 Main St",
    "city": "New York",
    "state": "NY",
    "postal_code": "10001",
    "country": "US",
}


@protected.post("/cards/paste-import")
def admin_paste_import_cards(
    payload: VccCardPasteImportRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    """Import a pasted issuer-console dump (JSON array or CSV/TSV lines)."""
    try:
        parsed = card_import.parse_batch_cards(
            payload.text,
            default_balance=Decimal(str(payload.default_balance)),
            encrypt=encrypt_text,
        )
    except card_import.CardBatchParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    billing = payload.billing_address.model_dump() if payload.billing_address else dict(DEFAULT_US_BILLING)
    ph_billing = payload.ph_billing_address.model_dump() if payload.ph_billing_address else None
    if billing["country"] != "US":
        raise HTTPException(status_code=400, detail="美国账单地址的 country 必须为 US")
    if ph_billing and ph_billing["country"] != "PH":
        raise HTTPException(status_code=400, detail="菲律宾账单地址的 country 必须为 PH")

    allowed_bins = {
        value.strip()
        for value in runtime_settings.get("us_bin_allowlist", settings.us_bin_allowlist).split(",")
        if value.strip()
    }
    if allowed_bins:
        rejected = [row for row in parsed if row["card_bin"] not in allowed_bins]
        if rejected:
            tails = "、".join(row["last4"] for row in rejected[:5])
            raise HTTPException(
                status_code=400,
                detail=f"有 {len(rejected)} 张卡的 BIN 不在白名单内（尾号 {tails}）",
            )

    if payload.dry_run:
        return {
            "parsed": len(parsed),
            "dry_run": True,
            "preview": [
                {
                    "card_bin": row["card_bin"],
                    "last4": row["last4"],
                    "exp": f"{row['exp_month']}/{row['exp_year']}",
                    "balance": money(row["available_balance"]),
                }
                for row in parsed[:20]
            ],
        }

    known = {
        value
        for (value,) in db.query(VccCard.card_fingerprint)
        .filter(VccCard.card_fingerprint.isnot(None))
        .all()
    }

    created = 0
    skipped = 0
    failed: list[str] = []
    for index, row in enumerate(parsed, start=1):
        fingerprint = card_fingerprint(row["pan"])
        if fingerprint in known:
            skipped += 1
            failed.append(f"第 {index} 张（尾号 {row['last4']}）卡号已存在，已跳过")
            continue
        known.add(fingerprint)
        card = VccCard(
            provider=payload.provider,
            card_bin=row["card_bin"],
            card_fingerprint=fingerprint,
            card_number_enc=row["card_number_enc"],
            cvv_enc=row["cvv_enc"],
            exp_month=row["exp_month"],
            exp_year=row["exp_year"],
            holder_name=row["holder_name"],
            billing_address_json=billing,
            ph_billing_address_json=ph_billing,
            available_balance=row["available_balance"],
            reserved_balance=Decimal("0.00"),
            max_bind_count=payload.max_bind_count,
            status=VccStatus.ACTIVE,
        )
        db.add(card)
        try:
            db.commit()
            created += 1
        except Exception:  # noqa: BLE001
            db.rollback()
            failed.append(f"第 {index} 张（尾号 {row['last4']}）写入失败")

    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="vcc.paste_import",
            entity_type="vcc_card",
            entity_id="batch",
            detail=f"created={created} skipped={skipped} failed={len(failed)}",
            ip=client_ip(request),
        )
    )
    db.commit()
    return {"created": created, "skipped": skipped, "failed": failed}


@protected.post("/cards/{card_id}/calibrate")
def admin_calibrate_card(
    card_id: int,
    payload: VccCardCalibrateRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    """Re-sync a card balance after an out-of-band top-up or spend."""
    card = db.get(VccCard, card_id)
    if not card:
        raise HTTPException(status_code=404, detail="卡片不存在")
    before = card.available_balance
    vcc_pool_scheduler.calibrate_balance(db, card, Decimal(str(payload.available_balance)))
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="vcc.calibrate",
            entity_type="vcc_card",
            entity_id=str(card.id),
            detail=f"{before} -> {card.available_balance} {payload.note}"[:250],
        )
    )
    db.commit()
    return {"id": card.id, "available_balance": money(card.available_balance), "status": card.status.value}


@protected.get("/cards/summary")
def admin_card_summary(db: Session = Depends(get_db)) -> dict:
    data = vcc_pool_scheduler.summary(db)
    exhausted = db.query(VccCard).filter(VccCard.status == VccStatus.EXHAUSTED).all()
    data["pending_close"] = [
        {
            "id": card.id,
            "card_masked": "****" + "".join(ch for ch in decrypt_text(card.card_number_enc) if ch.isdigit())[-4:],
            "balance": money(card.available_balance),
            "binds": f"{card.current_bind_count}/{card.max_bind_count}",
        }
        for card in exhausted
    ]
    return data


@protected.post("/cards/{card_id}/mark-closed")
def admin_mark_card_closed(
    card_id: int,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    card = db.get(VccCard, card_id)
    if not card:
        raise HTTPException(status_code=404, detail="卡片不存在")
    vcc_pool_scheduler.mark_closed(db, card)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="vcc.mark_closed",
            entity_type="vcc_card",
            entity_id=str(card.id),
            detail="销卡回血标记",
        )
    )
    db.commit()
    return {"id": card.id, "status": card.status.value}


@protected.patch("/routing-policy")
def admin_routing_policy(
    payload: RoutingPolicyRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    runtime_settings.update_settings(
        db,
        {"routing_policy": payload.routing_policy},
        actor=admin.get("sub", "admin"),
    )
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="routing.policy",
            entity_type="platform_setting",
            entity_id="routing_policy",
            detail=payload.routing_policy,
        )
    )
    db.commit()
    return {"routing_policy": payload.routing_policy}


@protected.patch("/cards/{card_id}")
def admin_update_card(
    card_id: int,
    payload: VccCardUpdateRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    card = db.get(VccCard, card_id)
    if not card:
        raise HTTPException(status_code=404, detail="卡片不存在")
    if payload.status:
        card.status = VccStatus(payload.status)
    if payload.available_balance is not None:
        card.available_balance = Decimal(str(payload.available_balance))
    if payload.reset_failed_count:
        card.failed_count = 0
        card.consecutive_failures = 0
        card.cooldown_until = None
    if payload.proxy_url is not None:
        card.proxy_url = payload.proxy_url or None
    if payload.timezone_id is not None:
        card.timezone_id = payload.timezone_id or None
    if payload.locale is not None:
        card.locale = payload.locale or None
    db.add(card)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="vcc.update",
            entity_type="vcc_card",
            entity_id=str(card.id),
            detail=f"status={card.status.value} proxy={bool(card.proxy_url)}",
        )
    )
    db.commit()
    return {"id": card.id, "status": card.status.value}


@protected.get("/products")
def admin_products(db: Session = Depends(get_db)) -> dict:
    products = db.query(Product).order_by(Product.sort_order.asc()).all()
    items = []
    for product in products:
        data = serialize_product(db, product)
        data["stock"] = available_stock(db, product)
        data["account_stock"] = (
            db.query(func.count(AccountInventory.id))
            .filter(
                AccountInventory.product_id == product.id,
                AccountInventory.status == InventoryStatus.AVAILABLE,
            )
            .scalar()
            or 0
        )
        items.append(data)
    return {"items": items, "sku_options": [{"key": key, "label": label} for key, label in SKU_LABELS.items()]}


@protected.patch("/products/{product_id}")
def admin_update_product(
    product_id: int,
    payload: ProductUpdateRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="商品不存在")
    if payload.active is not None:
        product.active = payload.active
    if payload.name is not None:
        product.name = payload.name.strip()
    if payload.subtitle is not None:
        product.subtitle = payload.subtitle.strip()
    if payload.category is not None:
        product.category = ProductCategory(payload.category)
    if payload.brand is not None:
        product.brand = payload.brand.strip()
    if payload.logo_key is not None:
        product.logo_key = payload.logo_key.strip()
    if payload.sort_order is not None:
        product.sort_order = payload.sort_order
    if payload.price is not None:
        product.price = Decimal(str(payload.price))
    if payload.original_price is not None:
        product.original_price = Decimal(str(payload.original_price)) if payload.original_price > 0 else None
    if payload.badge is not None:
        product.badge = payload.badge or None
    if payload.warranty is not None:
        product.warranty = payload.warranty.strip()
    if payload.delivery_note is not None:
        product.delivery_note = payload.delivery_note.strip()
    if payload.description is not None:
        product.description = payload.description.strip()
    if payload.base_sales_count is not None:
        product.base_sales_count = payload.base_sales_count
    if payload.fulfillment_strategy is not None:
        product.fulfillment_strategy = FulfillmentStrategy(payload.fulfillment_strategy)

    # Keep single-variant price/original_price in lockstep with product.price so
    # storefront detail pages and checkout never charge a stale variant price.
    if len(product.variants) == 1:
        sole_variant = product.variants[0]
        if payload.price is not None:
            sole_variant.price = product.price
        if payload.original_price is not None:
            sole_variant.original_price = product.original_price
        db.add(sole_variant)

    db.add(product)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="product.update",
            entity_type="product",
            entity_id=str(product.id),
            detail=(
                f"active={product.active} price={product.price} "
                f"base_sales={product.base_sales_count} strategy={product.fulfillment_strategy.value}"
            ),
        )
    )
    db.commit()
    db.refresh(product)
    from app.services import indexnow

    indexnow.ping_urls([f"/products/{product.slug}", "/products", "/sitemap.xml", "/llms.txt"])
    return {"item": serialize_product(db, product)}


@protected.post("/free-accounts/import")
def admin_import_free_accounts(
    payload: FreeAccountImportRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    """Park nurtured free accounts for JIT upgrades.

    Line format: ``email----password----recovery[----session json]``. Nothing is
    charged yet; these accounts cost nothing until an order claims one.
    """
    product = db.get(Product, payload.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="商品不存在")
    if product.fulfillment_strategy != FulfillmentStrategy.JIT_ACCOUNT_RECHARGE:
        raise HTTPException(
            status_code=409,
            detail="该商品的履约策略不是 JIT_ACCOUNT_RECHARGE，请先切换策略",
        )
    lines = [line.strip() for line in payload.text.splitlines() if line.strip()]
    created = 0
    skipped = 0
    for line in lines:
        parts = [part.strip() for part in line.split("----")]
        email = parts[0]
        if "@" not in email:
            skipped += 1
            continue
        if db.query(FreeAccountPool.id).filter(FreeAccountPool.email == email).first():
            skipped += 1
            continue
        recovery = parts[2] if len(parts) > 2 and parts[2] else None
        session = parts[3] if len(parts) > 3 and parts[3] else None
        db.add(
            FreeAccountPool(
                product_id=product.id,
                email=email,
                password_enc=encrypt_text(parts[1] if len(parts) > 1 and parts[1] else ""),
                recovery_enc=encrypt_text(recovery) if recovery else None,
                session_raw_enc=encrypt_text(session) if session else None,
                status=FreeAccountStatus.AVAILABLE,
            )
        )
        created += 1
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="free_accounts.import",
            entity_type="product",
            entity_id=str(product.id),
            detail=f"created={created} skipped={skipped}",
        )
    )
    db.commit()
    auto_fulfilled = order_service.fulfill_pending_backorders(db, product_id=product.id) if created else 0
    return {"created": created, "skipped": skipped, "auto_fulfilled": auto_fulfilled}


@protected.get("/free-accounts")
def admin_free_accounts(
    product_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(FreeAccountPool).order_by(FreeAccountPool.id.desc())
    if product_id is not None:
        query = query.filter(FreeAccountPool.product_id == product_id)
    rows = query.limit(500).all()
    return {
        "items": [
            {
                "id": row.id,
                "product_id": row.product_id,
                "email": row.email,
                "status": row.status.value,
                "has_session": bool(row.session_raw_enc),
                "has_recovery": bool(row.recovery_enc),
                "order_item_id": row.order_item_id,
                "note": row.note,
                "created_at": row.created_at.isoformat() + "Z",
            }
            for row in rows
        ],
        "available": db.query(func.count(FreeAccountPool.id))
        .filter(FreeAccountPool.status == FreeAccountStatus.AVAILABLE)
        .scalar()
        or 0,
    }


@protected.post("/accounts/import")
def admin_import_accounts(
    payload: AccountImportRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    product = db.get(Product, payload.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="商品不存在")
    if product.delivery_type.value != "ACCOUNT_CREDENTIALS":
        raise HTTPException(status_code=409, detail="该商品不是账密类商品")
    lines = [line.strip() for line in payload.text.splitlines() if line.strip()]
    created = 0
    for line in lines:
        label = mask_email(line.split("----")[0].strip()) if "@" in line else "成品账号"
        db.add(
            AccountInventory(
                product_id=product.id,
                label=label,
                payload_enc=encrypt_text(line),
                status=InventoryStatus.AVAILABLE,
            )
        )
        created += 1
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="accounts.import",
            entity_type="product",
            entity_id=str(product.id),
            detail=f"count={created}",
        )
    )
    db.commit()
    auto_fulfilled = order_service.fulfill_pending_backorders(db, product_id=product.id) if created else 0
    return {"created": created, "auto_fulfilled": auto_fulfilled}


@protected.get("/channels")
def admin_channels(db: Session = Depends(get_db)) -> dict:
    manual_review = (
        db.query(func.count(RechargeTask.task_id))
        .join(ActivationCode, ActivationCode.id == RechargeTask.code_id)
        .filter(RechargeTask.state == RechargeState.FAILED, ActivationCode.status == CodeStatus.LOCKED)
        .scalar()
        or 0
    )
    stock_pending_orders = (
        db.query(func.count(Order.id))
        .filter(Order.status == OrderStatus.PAID, Order.stock_pending.is_(True))
        .scalar()
        or 0
    )
    card = vcc_pool_scheduler.peek_card(db, region_router.US)
    return {
        "payment": {
            "gateway": runtime_settings.get("payment_gateway", "wechat"),
            "ready": runtime_settings.public_settings()["payment_ready"],
            "mode": runtime_settings.get("payment_mode", settings.payment_mode),
        },
        "upstream": UpstreamProvider().channel_status(),
        "upstream_configured": channel_dispatcher.upstream_configured(),
        "self_vcc": {
            "enabled": runtime_settings.get_bool("self_vcc_enabled", settings.self_vcc_enabled),
            "dry_run": runtime_settings.get_bool("self_vcc_dry_run", settings.self_vcc_dry_run),
            "available_card_id": card.id if card else None,
            "circuit": self_vcc_circuit.state(),
        },
        "manual_review": manual_review,
    }


@protected.post("/channels/self-vcc/circuit/reset")
def admin_reset_self_vcc_circuit(
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    """Close the self-VCC breaker by hand, e.g. right after fixing a selector."""
    self_vcc_circuit.reset()
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="channel.circuit_reset",
            entity_type="channel",
            entity_id="self_vcc",
            detail="manual reset",
        )
    )
    db.commit()
    return {"circuit": self_vcc_circuit.state()}


@protected.get("/channels/supplier")
def admin_get_supplier(admin: dict = Depends(require_admin)) -> dict:
    """Read the supplier credential state as held by the upstream service."""
    try:
        return UpstreamProvider().supplier_config()
    except RechargeError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc


@protected.post("/channels/supplier")
def admin_save_supplier(payload: SupplierConfigRequest, db: Session = Depends(get_db), admin: dict = Depends(require_admin)) -> dict:
    try:
        result = UpstreamProvider().save_supplier(payload.model_dump(exclude_none=True))
    except RechargeError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="channels.supplier.save",
            entity_type="supplier",
            entity_id="yunshu",
            detail=f"keys={','.join(sorted(payload.model_dump(exclude_none=True).keys()))}"[:450],
        )
    )
    db.commit()
    return result


def _active_list_prices(db: Session) -> dict[str, Decimal]:
    """Lowest active listed price per SKU.

    The cheapest active variant is the honest number: it is what a customer
    would actually pay, and a second, pricier variant must not hide a loss.
    """
    rows = (
        db.query(ProductVariant.sku_type, func.min(ProductVariant.price))
        .join(Product, Product.id == ProductVariant.product_id)
        .filter(
            ProductVariant.active.is_(True),
            Product.active.is_(True),
            ProductVariant.sku_type.isnot(None),
        )
        .group_by(ProductVariant.sku_type)
        .all()
    )
    return {sku.value: price for sku, price in rows if sku is not None}


@protected.post("/channels/supplier/probe")
def admin_probe_supplier(db: Session = Depends(get_db), admin: dict = Depends(require_admin)) -> dict:
    """Verify the key and pull live quotes. Spends nothing.

    Quotes are joined with our own listed prices so the margin column reflects
    the shop, not a constant copied into the frontend once and then forgotten.
    """
    try:
        result = UpstreamProvider().probe_supplier()
    except RechargeError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    prices = _active_list_prices(db)
    for quote in result.get("quotes", []):
        price = prices.get(quote.get("sku", ""))
        quote["sell_price"] = float(price) if price is not None else None
        cost = quote.get("price_cents")
        quote["margin"] = (
            round(float(price) - cost / 100, 2)
            if price is not None and cost is not None
            else None
        )
    return result


# ---------------------------------------------------------------------------
# Commercial order actions: cancel, refund, resend delivery email
# ---------------------------------------------------------------------------
@protected.post("/orders/{order_no}/cancel")
def admin_cancel_order(
    order_no: str,
    payload: OrderActionReasonRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    order = db.query(Order).filter(Order.order_no == order_no).first()
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    updated = order_service.cancel_order(
        db,
        order,
        actor=admin.get("sub", "admin"),
        reason=payload.reason,
        ip=client_ip(request),
    )
    return {"order": order_service.serialize_order(db, updated, reveal=True, reveal_email=True)}


@protected.post("/orders/{order_no}/refund")
def admin_refund_order(
    order_no: str,
    payload: OrderActionReasonRequest,
    request: Request,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    order = db.query(Order).filter(Order.order_no == order_no).first()
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    result = order_service.refund_order(
        db,
        order,
        actor=admin.get("sub", "admin"),
        reason=payload.reason,
        ip=client_ip(request),
    )
    return {
        "order": order_service.serialize_order(db, result["order"], reveal=True, reveal_email=True),
        "revoked_codes": result["revoked_codes"],
    }


@protected.post("/orders/{order_no}/resend-email")
def admin_resend_order_email(
    order_no: str,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    from app.services import mailer

    order = db.query(Order).filter(Order.order_no == order_no).first()
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status not in {OrderStatus.PAID, OrderStatus.DELIVERED}:
        raise HTTPException(status_code=409, detail="仅已支付或已交付的订单可补发邮件")
    if not mailer.smtp_configured():
        raise HTTPException(status_code=400, detail="SMTP 发信尚未配置，请先在系统设置中完成配置")
    payload = order_service.serialize_order(db, order, reveal=True, reveal_email=True)
    sent = mailer.send_delivery_email(order.email, payload)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="order.resend_email",
            entity_type="order",
            entity_id=order.order_no,
            detail=f"sent={sent}",
        )
    )
    db.commit()
    return {"ok": sent}


# ---------------------------------------------------------------------------
# Product & Variant creation/editing
# ---------------------------------------------------------------------------
@protected.post("/products", status_code=201)
def admin_create_product(
    payload: ProductCreateRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    import re

    slug = payload.slug.strip().lower()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,94}[a-z0-9])?", slug):
        raise HTTPException(status_code=400, detail="商品 slug 仅支持小写字母、数字和连字符（-）")
    if db.query(Product.id).filter(Product.slug == slug).first():
        raise HTTPException(status_code=409, detail="商品 slug 已存在")
    sku_enum = None
    if payload.delivery_type == "ACTIVATION_CODE" and not (payload.sku_type or "").strip():
        raise HTTPException(status_code=400, detail="激活码商品必须选择 SKU")
    if payload.sku_type:
        try:
            sku_enum = SkuType(payload.sku_type)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"无效的 SKU 类型：{payload.sku_type}") from exc
    product = Product(
        slug=slug,
        name=payload.name.strip(),
        subtitle=payload.subtitle.strip(),
        category=ProductCategory(payload.category),
        brand=payload.brand.strip(),
        logo_key=payload.logo_key.strip(),
        delivery_type=DeliveryType(payload.delivery_type),
        fulfillment_strategy=FulfillmentStrategy(payload.fulfillment_strategy),
        price=Decimal(str(payload.price)),
        original_price=Decimal(str(payload.original_price)) if payload.original_price else None,
        badge=payload.badge or None,
        warranty=payload.warranty.strip(),
        delivery_note=payload.delivery_note.strip(),
        description=payload.description.strip(),
        base_sales_count=payload.base_sales_count,
        sort_order=payload.sort_order,
        active=True,
    )
    db.add(product)
    db.flush()
    variant = ProductVariant(
        product_id=product.id,
        label=payload.variant_label.strip(),
        months=payload.months,
        price=Decimal(str(payload.price)),
        original_price=Decimal(str(payload.original_price)) if payload.original_price else None,
        sku_type=sku_enum,
        active=True,
    )
    db.add(variant)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="product.create",
            entity_type="product",
            entity_id=str(product.id),
            detail=f"slug={slug}",
        )
    )
    db.commit()
    db.refresh(product)
    from app.services import indexnow

    indexnow.ping_urls([f"/products/{product.slug}", "/products", "/sitemap.xml", "/llms.txt"])
    return {"product": serialize_product(db, product)}


@protected.patch("/variants/{variant_id}")
def admin_update_variant(
    variant_id: int,
    payload: VariantUpdateRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    variant = db.get(ProductVariant, variant_id)
    if not variant:
        raise HTTPException(status_code=404, detail="商品规格不存在")
    if payload.label is not None:
        variant.label = payload.label.strip()
    if payload.months is not None:
        variant.months = payload.months
    if payload.price is not None:
        variant.price = Decimal(str(payload.price))
    if payload.original_price is not None:
        variant.original_price = Decimal(str(payload.original_price)) if payload.original_price > 0 else None
    if payload.active is not None:
        variant.active = payload.active
    db.add(variant)
    db.flush()

    product = db.get(Product, variant.product_id)
    if product is not None:
        active_variants = [v for v in product.variants if v.active]
        if active_variants:
            cheapest = min(active_variants, key=lambda v: v.price)
            product.price = cheapest.price
            product.original_price = cheapest.original_price
            db.add(product)

    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="variant.update",
            entity_type="product_variant",
            entity_id=str(variant.id),
            detail=f"price={variant.price} months={variant.months} active={variant.active}",
        )
    )
    db.commit()
    return {
        "id": variant.id,
        "label": variant.label,
        "months": variant.months,
        "price": float(variant.price),
        "original_price": float(variant.original_price) if variant.original_price else None,
        "active": variant.active,
    }


# ---------------------------------------------------------------------------
# Coupon CRUD
# ---------------------------------------------------------------------------
def _serialize_coupon(coupon: Coupon) -> dict:
    return {
        "id": coupon.id,
        "code": coupon.code,
        "amount": float(coupon.amount),
        "min_amount": float(coupon.min_amount),
        "active": coupon.active,
        "max_uses": coupon.max_uses,
        "used_count": coupon.used_count,
        "expires_at": coupon.expires_at.isoformat() + "Z" if coupon.expires_at else None,
        "created_at": coupon.created_at.isoformat() + "Z",
    }


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value or not value.strip():
        return None
    cleaned = value.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is not None:
        from datetime import timezone as _tz

        dt = dt.astimezone(_tz.utc).replace(tzinfo=None)
    return dt


@protected.get("/coupons")
def admin_coupons(db: Session = Depends(get_db)) -> dict:
    rows = db.query(Coupon).order_by(Coupon.id.desc()).limit(200).all()
    return {"items": [_serialize_coupon(row) for row in rows]}


@protected.post("/coupons", status_code=201)
def admin_create_coupon(
    payload: CouponCreateRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    code = payload.code.strip().upper()
    if db.query(Coupon.id).filter(func.upper(Coupon.code) == code).first():
        raise HTTPException(status_code=409, detail="优惠码已存在")
    try:
        expires_at = _parse_iso_dt(payload.expires_at)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="过期时间格式无效，请使用 ISO 格式") from exc
    coupon = Coupon(
        code=code,
        amount=Decimal(str(payload.amount)),
        min_amount=Decimal(str(payload.min_amount)),
        max_uses=payload.max_uses,
        active=payload.active,
        expires_at=expires_at,
    )
    db.add(coupon)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="coupon.create",
            entity_type="coupon",
            entity_id=code,
            detail=f"amount={payload.amount} min={payload.min_amount}",
        )
    )
    db.commit()
    db.refresh(coupon)
    return {"coupon": _serialize_coupon(coupon)}


@protected.patch("/coupons/{coupon_id}")
def admin_update_coupon(
    coupon_id: int,
    payload: CouponUpdateRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    coupon = db.get(Coupon, coupon_id)
    if not coupon:
        raise HTTPException(status_code=404, detail="优惠码不存在")
    if payload.active is not None:
        coupon.active = payload.active
    if payload.amount is not None:
        coupon.amount = Decimal(str(payload.amount))
    if payload.min_amount is not None:
        coupon.min_amount = Decimal(str(payload.min_amount))
    if payload.max_uses is not None:
        coupon.max_uses = payload.max_uses
    if payload.expires_at is not None:
        try:
            coupon.expires_at = _parse_iso_dt(payload.expires_at)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="过期时间格式无效") from exc
    db.add(coupon)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="coupon.update",
            entity_type="coupon",
            entity_id=coupon.code,
            detail=f"active={coupon.active}",
        )
    )
    db.commit()
    db.refresh(coupon)
    return {"coupon": _serialize_coupon(coupon)}


@protected.delete("/coupons/{coupon_id}")
def admin_delete_coupon(
    coupon_id: int,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    coupon = db.get(Coupon, coupon_id)
    if not coupon:
        raise HTTPException(status_code=404, detail="优惠码不存在")
    code = coupon.code
    db.delete(coupon)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="coupon.delete",
            entity_type="coupon",
            entity_id=code,
            detail="deleted",
        )
    )
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Operational metrics & on-demand self-healing recovery
# ---------------------------------------------------------------------------
@protected.get("/metrics")
def admin_metrics(db: Session = Depends(get_db)) -> dict:
    """Live operational metrics for dashboards, alert badges, and uptime monitors."""
    stock_pending = (
        db.query(func.count(Order.id))
        .filter(Order.status == OrderStatus.PAID, Order.stock_pending.is_(True))
        .scalar()
        or 0
    )
    manual_review = (
        db.query(func.count(RechargeTask.task_id))
        .join(ActivationCode, ActivationCode.id == RechargeTask.code_id)
        .filter(RechargeTask.state == RechargeState.FAILED, ActivationCode.status == CodeStatus.LOCKED)
        .scalar()
        or 0
    )
    stock_pending_orders = (
        db.query(func.count(Order.id))
        .filter(Order.status == OrderStatus.PAID, Order.stock_pending.is_(True))
        .scalar()
        or 0
    )
    active_tasks = (
        db.query(func.count(RechargeTask.task_id))
        .filter(RechargeTask.state.notin_([RechargeState.SUCCESS, RechargeState.FAILED]))
        .scalar()
        or 0
    )
    active_jit = (
        db.query(func.count(JitAccountJob.id))
        .filter(JitAccountJob.state.in_([JitJobState.PENDING, JitJobState.RECHARGING]))
        .scalar()
        or 0
    )
    failed_jit = (
        db.query(func.count(JitAccountJob.id))
        .filter(JitAccountJob.state == JitJobState.FAILED)
        .scalar()
        or 0
    )
    locked_cards = (
        db.query(func.count(VccCard.id))
        .filter(VccCard.is_locked.is_(True))
        .scalar()
        or 0
    )
    pending_orders = (
        db.query(func.count(Order.id))
        .filter(Order.status == OrderStatus.PENDING)
        .scalar()
        or 0
    )
    attention_count = int(stock_pending) + int(manual_review) + int(failed_jit)
    return {
        "status": "ok",
        "attention_count": attention_count,
        "orders_pending": int(pending_orders),
        "orders_stock_pending": int(stock_pending),
        "tasks_active": int(active_tasks),
        "tasks_manual_review": int(manual_review),
        "jit_active": int(active_jit),
        "jit_failed": int(failed_jit),
        "vcc_locked": int(locked_cards),
    }


@protected.post("/automation/recover")
def admin_run_recovery(
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    """Trigger immediate expiry sweep, stale-lock recovery, and backorder fulfillment."""
    from app.services import automation

    summary = automation.run_all_recovery(db)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="automation.recover",
            entity_type="system",
            entity_id="recovery",
            detail=str(summary)[:450],
        )
    )
    db.commit()
    return summary


@protected.get("/claude/overview")
def admin_claude_overview(db: Session = Depends(get_db)) -> dict:
    """Unified view of storefront Claude products, pending orders, and the CCE warm-up/delivery pool."""
    from app.models import OrderItem
    from app.services.catalog import available_account_stock
    from app.services.fulfillment import cce_delivery

    products = (
        db.query(Product)
        .filter(
            (Product.slug == "claude-pro-account")
            | (Product.fulfillment_strategy == FulfillmentStrategy.CCE_ACCOUNT_KEY)
            | (Product.brand.ilike("%claude%"))
        )
        .order_by(Product.sort_order.asc(), Product.id.asc())
        .all()
    )
    cce_product_ids = [
        p.id for p in products if p.fulfillment_strategy == FulfillmentStrategy.CCE_ACCOUNT_KEY
    ]
    pending_orders = 0
    if cce_product_ids:
        pending_orders = int(
            db.query(func.count(func.distinct(Order.id)))
            .join(OrderItem, OrderItem.order_id == Order.id)
            .filter(
                Order.status == OrderStatus.PAID,
                Order.stock_pending.is_(True),
                OrderItem.product_id.in_(cce_product_ids),
            )
            .scalar()
            or 0
        )

    return {
        "pool": cce_delivery.pool_overview(),
        "pending_claude_orders": pending_orders,
        "products": [
            {
                "id": p.id,
                "slug": p.slug,
                "name": p.name,
                "subtitle": p.subtitle,
                "delivery_type": p.delivery_type.value,
                "fulfillment_strategy": p.fulfillment_strategy.value,
                "bound_to_cce": p.fulfillment_strategy == FulfillmentStrategy.CCE_ACCOUNT_KEY,
                "active": bool(p.active),
                "price": float(p.price),
                "sold_count": int((p.base_sales_count or 0) + (p.sold_count or 0)),
                "available_stock": available_account_stock(db, p)
                if p.delivery_type == DeliveryType.ACCOUNT_CREDENTIALS
                else 0,
            }
            for p in products
        ],
    }


@protected.post("/claude/bind-product/{product_id}")
def admin_bind_claude_product(
    product_id: int,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict:
    """Bind a storefront Claude account product to CCE automated delivery and trigger backorder sweep."""
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="商品不存在")
    product.delivery_type = DeliveryType.ACCOUNT_CREDENTIALS
    product.fulfillment_strategy = FulfillmentStrategy.CCE_ACCOUNT_KEY
    db.add(product)
    db.add(
        AuditLog(
            actor=admin.get("sub", "admin"),
            action="claude.bind_product",
            entity_type="product",
            entity_id=str(product.id),
            detail=f"slug={product.slug} -> CCE_ACCOUNT_KEY",
        )
    )
    db.commit()
    auto_fulfilled = order_service.fulfill_pending_backorders(db, product_id=product.id)
    return {"ok": True, "product_id": product.id, "auto_fulfilled": auto_fulfilled}


@protected.get("/alerts/status")
def admin_alerts_status() -> dict:
    from app.services.alerts import alert_channels_status

    return alert_channels_status()


@protected.post("/alerts/test")
def admin_alerts_test(admin: dict = Depends(require_admin)) -> dict:
    from app.services.alerts import send_ops_alert

    return send_ops_alert(
        "运维告警通道测试",
        "这是一条来自 MOLIPLY 管理后台的测试告警消息（Telegram / Webhook 已连通）。",
        severity="info",
        dedup_key=None,
        metadata={"actor": admin.get("sub", "admin")},
    )


@protected.post("/sms/probe")
def admin_sms_probe(
    payload: dict | None = None,
    admin: dict = Depends(require_admin),
) -> dict:
    """Test Hero-SMS connectivity/balance and report configured SMS provider routing."""
    from app.services.sms import providers as sms_providers

    _ = admin
    body = payload or {}
    override_key = str(body.get("herosms_api_key") or "").strip()
    override_base = str(body.get("herosms_api_base") or "").strip()

    hero = sms_providers.HeroSMSProvider()
    if override_key:
        hero.api_key = override_key
    if override_base:
        hero.endpoint = override_base

    hero_result: dict = {
        "provider": "herosms",
        "configured": hero.configured(),
        "endpoint": hero.endpoint,
        "ok": False,
        "balance": None,
        "detail": "尚未填写 Hero-SMS API Key",
    }
    if hero.configured():
        try:
            bal = hero.get_balance()
            hero_result["ok"] = True
            hero_result["balance"] = round(bal, 4)
            hero_result["detail"] = f"Hero-SMS 连通正常 · 当前账户余额 ${bal:.4f}"
        except sms_providers.SmsProviderError as exc:
            hero_result["detail"] = f"{exc.message} ({exc.code})"

    return {
        "herosms": hero_result,
        "available_providers": sms_providers.available_providers(),
        "default_provider": runtime_settings.get("sms_default_provider", ""),
    }
