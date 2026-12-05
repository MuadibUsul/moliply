"""Admin product creation, editing, variant price sync, and listing tests."""

from __future__ import annotations

import uuid

from app.security import create_admin_token


def _admin_headers() -> dict[str, str]:
    token, _ = create_admin_token("admin")
    return {"Authorization": f"Bearer {token}"}


def test_create_activation_code_product_requires_sku(client):
    resp = client.post(
        "/api/v1/admin/products",
        headers=_admin_headers(),
        json={
            "slug": f"missing-sku-{uuid.uuid4().hex[:6]}",
            "name": "Missing SKU Probe",
            "delivery_type": "ACTIVATION_CODE",
            "fulfillment_strategy": "STOCK",
            "price": 99.0,
        },
    )
    assert resp.status_code == 400
    assert "SKU" in resp.json()["detail"]


def test_edit_single_variant_product_syncs_variant_and_checkout_price(client):
    slug = f"sync-probe-{uuid.uuid4().hex[:6]}"
    headers = _admin_headers()

    created = client.post(
        "/api/v1/admin/products",
        headers=headers,
        json={
            "slug": slug,
            "name": "Original Name",
            "subtitle": "Sub",
            "category": "AI_MEMBERSHIP",
            "brand": "MOLIPLY",
            "logo_key": "gpt",
            "delivery_type": "ACTIVATION_CODE",
            "fulfillment_strategy": "STOCK",
            "price": 100.0,
            "original_price": 150.0,
            "sku_type": "CHATGPT_PLUS_1M",
            "variant_label": "1 个月标准版",
            "months": 1,
            "sort_order": 5,
        },
    )
    assert created.status_code == 201, created.text
    prod = created.json()["product"]
    pid = prod["id"]
    vid = prod["variants"][0]["id"]
    assert prod["sort_order"] == 5

    # Update product price, brand, category, logo_key, and sort_order
    patched = client.patch(
        f"/api/v1/admin/products/{pid}",
        headers=headers,
        json={
            "name": "Updated Name",
            "price": 128.5,
            "original_price": 180.0,
            "brand": "OpenAI",
            "category": "SOFTWARE",
            "logo_key": "gemini",
            "sort_order": 2,
        },
    )
    assert patched.status_code == 200, patched.text
    item = patched.json()["item"]
    assert item["price"] == 128.5
    assert item["brand"] == "OpenAI"
    assert item["category"] == "SOFTWARE"
    assert item["logo_key"] == "gemini"
    assert item["sort_order"] == 2
    # Single-variant price & original_price must automatically sync
    assert item["variants"][0]["price"] == 128.5
    assert item["variants"][0]["original_price"] == 180.0

    # Also update variant label & months via /variants/{id}
    v_resp = client.patch(
        f"/api/v1/admin/variants/{vid}",
        headers=headers,
        json={"label": "3 个月尊享版", "months": 3, "price": 299.0},
    )
    assert v_resp.status_code == 200
    assert v_resp.json()["label"] == "3 个月尊享版"
    assert v_resp.json()["months"] == 3

    # Storefront product detail reflects updated variant & synced product price
    detail = client.get(f"/api/v1/store/products/{slug}")
    assert detail.status_code == 200
    sp = detail.json()["product"]
    assert sp["price"] == 299.0
    assert sp["variants"][0]["price"] == 299.0
    assert sp["variants"][0]["label"] == "3 个月尊享版"


def test_create_and_edit_relay_api_key_product_succeeds(client):
    slug = f"relay-probe-{uuid.uuid4().hex[:6]}"
    headers = _admin_headers()

    created = client.post(
        "/api/v1/admin/products",
        headers=headers,
        json={
            "slug": slug,
            "name": "API Credit Pack",
            "category": "API",
            "logo_key": "api",
            "delivery_type": "ACCOUNT_CREDENTIALS",
            "fulfillment_strategy": "RELAY_API_KEY",
            "price": 36.0,
            "variant_label": "$5 算力额度",
            "months": 12,
        },
    )
    assert created.status_code == 201, created.text
    prod = created.json()["product"]
    assert prod["fulfillment_strategy"] == "RELAY_API_KEY"
    assert prod["stock"] == 999

    updated = client.patch(
        f"/api/v1/admin/products/{prod['id']}",
        headers=headers,
        json={"price": 39.0, "fulfillment_strategy": "RELAY_API_KEY"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["item"]["price"] == 39.0
    assert updated.json()["item"]["variants"][0]["price"] == 39.0
