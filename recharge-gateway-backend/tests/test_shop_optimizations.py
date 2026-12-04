"""Unit tests for moliply.shop catalog SQL batching, Stripe webhook HMAC, and Relay top-up mode."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from decimal import Decimal

from sqlalchemy import event

from app.database import SessionLocal, engine, init_db
from app.models import Product
from app.services.catalog import batch_serialize_products, serialize_product
from app.services.payments.stripe_checkout import RAW_BODY_KEY, StripeCheckoutProvider


def test_batch_serialize_products_matches_single_and_avoids_n_plus_1() -> None:
    init_db()
    with SessionLocal() as db:
        rows = db.query(Product).filter(Product.active.is_(True)).limit(15).all()
        if not rows:
            return
        expected = [serialize_product(db, r) for r in rows]

        query_count = 0

        def _count_queries(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
            nonlocal query_count
            query_count += 1

        event.listen(engine, "before_cursor_execute", _count_queries)
        try:
            actual = batch_serialize_products(db, rows)
        finally:
            event.remove(engine, "before_cursor_execute", _count_queries)

        assert len(actual) == len(expected)
        for a, e in zip(actual, expected):
            assert a["slug"] == e["slug"]
            assert a["stock"] == e["stock"]
            assert a["availability"] == e["availability"]
            assert a["purchasable"] == e["purchasable"]
        # Grouped queries should stay <= 5 regardless of how many products exist
        assert query_count <= 5, f"Expected <=5 grouped queries, got {query_count}"


def test_stripe_webhook_hmac_verification() -> None:
    provider = StripeCheckoutProvider()
    provider.webhook_secret = "whsec_unit_test_secret"

    body_dict = {
        "id": "evt_test_123",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_999",
                "payment_intent": "pi_test_888",
                "client_reference_id": "MOL20261202123456",
                "metadata": {"order_no": "MOL20261202123456"},
                "amount_total": 1380,
                "currency": "usd",
                "payment_status": "paid",
            }
        },
    }
    raw_json = json.dumps(body_dict, separators=(",", ":"))
    ts = str(int(time.time()))
    sig = hmac.new(
        provider.webhook_secret.encode("utf-8"),
        f"{ts}.{raw_json}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    payload = dict(body_dict)
    payload[RAW_BODY_KEY] = raw_json

    parsed = provider.parse_notify(payload, f"t={ts},v1={sig}")
    assert parsed.verified is True
    assert parsed.success is True
    assert parsed.order_no == "MOL20261202123456"
    assert parsed.amount == Decimal("13.80")
    assert parsed.currency == "USD"

    tampered = provider.parse_notify(payload, f"t={ts},v1=deadbeef")
    assert tampered.verified is False


def test_shop_relay_routes_unmounted_and_stripe_runtime_settings_registered() -> None:
    from app.main import app
    from app.services import runtime_settings

    route_paths = set(app.openapi().get("paths", {}).keys())
    # The relay data plane and its admin API now run in-process; a dedicated
    # app.relay.standalone container stays possible for SSE load.
    assert "/relay/v1/messages" in route_paths
    assert "/api/v1/admin/relay/channels" in route_paths
    # Admin SSO jump to moliply.com/admin must be mounted
    assert "/api/v1/admin/sso/relay-admin" in route_paths

    pub = runtime_settings.public_settings()
    assert "stripe_enabled" in pub["values"]
    assert "stripe_cny_per_usd" in pub["values"]
    assert "stripe_secret_key" in pub["secret_configured"]
    assert "stripe_webhook_secret" in pub["secret_configured"]
