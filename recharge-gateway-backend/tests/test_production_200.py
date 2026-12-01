"""Tests for 200-score production polish: Request-ID, /metrics, /store/status, and Relay SKUs."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import FulfillmentStrategy, Product
from app.seed import upsert_relay_products


def test_request_id_header_and_prometheus_metrics(client: TestClient) -> None:
    res = client.get("/healthz", headers={"X-Request-Id": "trace-200-abc"})
    assert res.status_code == 200
    assert res.headers.get("x-request-id") == "trace-200-abc"

    auto_res = client.get("/healthz")
    assert auto_res.headers.get("x-request-id")

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "moliply_relay_channels_active" in metrics.text
    assert "moliply_orders_delivered_24h" in metrics.text


def test_public_system_status_and_relay_products_seeded(client: TestClient) -> None:
    with SessionLocal() as db:
        upsert_relay_products(db)
        prods = db.query(Product).filter(Product.fulfillment_strategy == FulfillmentStrategy.RELAY_API_KEY).all()
        slugs = {p.slug for p in prods}
        assert {"api-relay-starter", "api-relay-dev", "api-relay-team"}.issubset(slugs)

    st = client.get("/api/v1/store/status")
    assert st.status_code == 200
    body = st.json()
    assert body["overall"] in {"operational", "degraded"}
    keys = {s["key"] for s in body["services"]}
    assert keys == {"storefront", "relay", "cce", "fulfillment"}
