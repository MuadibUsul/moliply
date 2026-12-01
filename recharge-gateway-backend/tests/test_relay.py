"""Comprehensive unit & integration tests for `api.moliply.shop` AI Relay Gateway."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import (
    DeliveryType,
    FulfillmentStrategy,
    Order,
    OrderItem,
    OrderStatus,
    Product,
    ProductCategory,
    RelayApiKey,
    RelayChannel,
    RelayUsageLog,
    SkuType,
)
from app.relay import accounting, adapters, pricing, router as ch_router
from app.services import orders as order_service
from app.services.crypto import decrypt_text, encrypt_text


@pytest.fixture(autouse=True)
def _reset_relay_runtime():
    accounting.reset_runtime_state()
    ch_router.reset_router_state()
    pricing.invalidate_price_cache()
    with SessionLocal() as db:
        db.query(RelayUsageLog).delete()
        db.query(RelayApiKey).delete()
        db.query(RelayChannel).delete()
        db.commit()
    yield
    accounting.reset_runtime_state()
    ch_router.reset_router_state()


def _create_channel(
    name: str,
    *,
    protocol: str = "anthropic",
    auth_type: str = "api_key",
    base_url: str = "https://mock-upstream.local",
    api_key: str = "upstream-secret-key",
    credentials_dict: dict[str, Any] | None = None,
    priority: int = 10,
    max_concurrency: int = 10,
    cost_multiplier: str = "0.5000",
) -> int:
    with SessionLocal() as db:
        ch = RelayChannel(
            name=name,
            protocol=protocol,
            auth_type=auth_type,
            base_url=base_url,
            api_key_enc=encrypt_text(api_key) if api_key else "",
            credentials_enc=encrypt_text(json.dumps(credentials_dict)) if credentials_dict else "",
            models_json=["*"],
            model_map_json={},
            weight=10,
            priority=priority,
            max_concurrency=max_concurrency,
            rpm_limit=600,
            sticky_ttl_seconds=300,
            cost_multiplier=Decimal(cost_multiplier),
            status="ACTIVE",
        )
        db.add(ch)
        db.commit()
        db.refresh(ch)
        return ch.id


def _issue_key(credit_usd: float = 10.0, order_no: str = "") -> tuple[int, str]:
    with SessionLocal() as db:
        row, plaintext = accounting.issue_relay_key(
            db,
            credit_limit_usd=credit_usd,
            label="test-key",
            owner_email="dev@moliply.shop",
            order_no=order_no,
            rpm_limit=600,
        )
        db.commit()
        return row.id, plaintext


def test_anthropic_zero_mutation_passthrough_and_prompt_cache_billing(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    ch_id = _create_channel("anth-primary", protocol="anthropic", cost_multiplier="0.5000")
    key_id, plaintext = _issue_key(credit_usd=5.0)

    captured: dict[str, Any] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["raw_body"] = request.content
        captured["x-api-key"] = request.headers.get("x-api-key")
        captured["anthropic-beta"] = request.headers.get("anthropic-beta")
        return httpx.Response(
            200,
            json={
                "id": "msg_123",
                "type": "message",
                "model": "claude-sonnet-4-20250514",
                "content": [{"type": "text", "text": "hello"}],
                "usage": {
                    "input_tokens": 1000,
                    "output_tokens": 500,
                    "cache_creation_input_tokens": 2000,
                    "cache_read_input_tokens": 10000,
                },
            },
        )

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(_handler))
    monkeypatch.setattr(adapters, "get_upstream_client", lambda _cid, _p: mock_client)

    raw_payload = b'{"model":"claude-sonnet-4-20250514","max_tokens":128,"thinking":{"type":"enabled","budget_tokens":1024},"messages":[{"role":"user","content":"hi"}]}'
    res = client.post(
        "/relay/v1/messages",
        content=raw_payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": plaintext,
            "anthropic-version": "2023-06-01",
            "anthropic-beta": "prompt-caching-2024-07-31",
        },
    )
    assert res.status_code == 200, res.text
    # Byte-for-byte zero-mutation pass-through verified!
    assert captured["raw_body"] == raw_payload
    assert captured["x-api-key"] == "upstream-secret-key"
    assert captured["anthropic-beta"] == "prompt-caching-2024-07-31"

    # Verify Prompt Caching discount math:
    # input: 1000 * $3/1M = 0.003, output: 500 * $15/1M = 0.0075
    # cache_write: 2000 * $3.75/1M = 0.0075, cache_read: 10000 * $0.30/1M = 0.003
    # total retail = $0.021000; upstream (0.5x) = $0.010500
    with SessionLocal() as db:
        log = db.query(RelayUsageLog).filter(RelayUsageLog.api_key_id == key_id).first()
        assert log is not None
        assert log.channel_id == ch_id
        assert log.cache_read_tokens == 10000
        assert Decimal(log.cost_usd) == Decimal("0.021000")
        assert Decimal(log.upstream_cost_usd) == Decimal("0.010500")
        k = db.get(RelayApiKey, key_id)
        assert k is not None
        assert Decimal(k.reserved_usd) == Decimal("0")
        assert Decimal(k.used_usd) == Decimal("0.021000")

    # Self-service usage endpoint
    me = client.get("/relay/v1/me/usage", headers={"Authorization": f"Bearer {plaintext}"})
    assert me.status_code == 200
    assert me.json()["requests_total"] == 1
    assert me.json()["cache_read_tokens_total"] == 10000


def test_openai_streaming_sse_usage_and_insufficient_quota(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _create_channel("oai-stream", protocol="openai")
    key_id, plaintext = _issue_key(credit_usd=1.0)

    sse_chunks = (
        'data: {"id":"chatcmpl-1","choices":[{"delta":{"content":"Hi"}}]}\n\n'
        'data: {"id":"chatcmpl-1","choices":[],"usage":{"prompt_tokens":2000,"completion_tokens":1000}}\n\n'
        "data: [DONE]\n\n"
    ).encode("utf-8")

    def _handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=sse_chunks, headers={"content-type": "text/event-stream"})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(_handler))
    monkeypatch.setattr(adapters, "get_upstream_client", lambda _cid, _p: mock_client)

    res = client.post(
        "/relay/v1/chat/completions",
        json={"model": "gpt-4o", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
        headers={"Authorization": f"Bearer {plaintext}"},
    )
    assert res.status_code == 200
    assert b"[DONE]" in res.content

    with SessionLocal() as db:
        log = db.query(RelayUsageLog).filter(RelayUsageLog.api_key_id == key_id).first()
        assert log is not None
        assert log.is_stream is True
        assert log.input_tokens == 2000
        assert log.output_tokens == 1000
        # gpt-4o: 2000 * 2.5/1M + 1000 * 10/1M = 0.005 + 0.010 = 0.015
        assert Decimal(log.cost_usd) == Decimal("0.015000")

    # Exhausted key returns 402 insufficient_quota
    _, tiny_key = _issue_key(credit_usd=0.01)
    r402 = client.post(
        "/relay/v1/chat/completions",
        json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
        headers={"Authorization": f"Bearer {tiny_key}"},
    )
    assert r402.status_code == 402


def test_circuit_breaker_and_automatic_failover(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    ch_bad = _create_channel("anth-flaky", protocol="anthropic", priority=1)
    ch_good = _create_channel("anth-backup", protocol="anthropic", priority=10)
    keys = [_issue_key(credit_usd=5.0)[1] for _ in range(3)]

    def _make_client(cid: int, _proxy: str | None) -> httpx.AsyncClient:
        def _handler(_req: httpx.Request) -> httpx.Response:
            if cid == ch_bad:
                return httpx.Response(503, json={"error": "overloaded"})
            return httpx.Response(
                200,
                json={"id": "msg_ok", "usage": {"input_tokens": 100, "output_tokens": 50}},
            )

        return httpx.AsyncClient(transport=httpx.MockTransport(_handler))

    monkeypatch.setattr(adapters, "get_upstream_client", _make_client)

    # 3 distinct keys hit ch_bad (503) and automatically failover to ch_good (200) -> ch_bad opens circuit!
    for plaintext in keys:
        r = client.post(
            "/relay/v1/messages",
            json={"model": "claude-sonnet-4", "messages": [{"role": "user", "content": "hi"}]},
            headers={"x-api-key": plaintext},
        )
        assert r.status_code == 200
        assert r.headers.get("x-moliply-channel") == str(ch_good)

    with SessionLocal() as db:
        bad_row = db.get(RelayChannel, ch_bad)
        assert bad_row is not None
        assert bad_row.status == "CIRCUIT_OPEN"


def test_oauth_subscription_refresh_and_concurrency_overflow(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    # Priority 1: OAuth subscription channel with max_concurrency=1
    ch_sub = _create_channel(
        "claude-sub-oauth-01",
        protocol="anthropic",
        auth_type="oauth_token",
        api_key="",
        credentials_dict={
            "access_token": "expired-oauth-token",
            "refresh_token": "valid-refresh-token",
            "token_url": "https://auth.mock.local/oauth/token",
        },
        priority=1,
        max_concurrency=1,
    )
    ch_api = _create_channel("claude-api-fallback", protocol="anthropic", auth_type="api_key", priority=10)
    _, plaintext = _issue_key(credit_usd=5.0)

    # Mock OAuth token refresh endpoint
    orig_async_client = httpx.AsyncClient

    def _oauth_transport_handler(req: httpx.Request) -> httpx.Response:
        if str(req.url) == "https://auth.mock.local/oauth/token":
            return httpx.Response(200, json={"access_token": "fresh-oauth-token", "expires_in": 3600})
        return httpx.Response(404)

    monkeypatch.setattr(
        "app.relay.credentials.httpx.AsyncClient",
        lambda **kwargs: orig_async_client(transport=httpx.MockTransport(_oauth_transport_handler)),
    )

    seen_auth: list[str] = []

    def _upstream_factory(cid: int, _proxy: str | None) -> httpx.AsyncClient:
        def _handler(req: httpx.Request) -> httpx.Response:
            auth = req.headers.get("authorization") or ""
            seen_auth.append(auth)
            if cid == ch_sub and auth == "Bearer expired-oauth-token":
                return httpx.Response(401, json={"error": "token_expired"})
            return httpx.Response(200, json={"id": "msg_sub_ok", "usage": {"input_tokens": 100, "output_tokens": 50}})

        return orig_async_client(transport=httpx.MockTransport(_handler))

    monkeypatch.setattr(adapters, "get_upstream_client", _upstream_factory)

    # 1) First request hits 401 on expired OAuth token -> refreshes single-flight -> retries with fresh token -> 200!
    r = client.post(
        "/relay/v1/messages",
        json={"model": "claude-sonnet-4", "messages": [{"role": "user", "content": "hi"}]},
        headers={"x-api-key": plaintext},
    )
    assert r.status_code == 200, r.text
    assert r.headers.get("x-moliply-channel") == str(ch_sub)
    assert "Bearer expired-oauth-token" in seen_auth
    assert "Bearer fresh-oauth-token" in seen_auth

    # 2) Simulate ch_sub at full concurrency (1/1) -> next request overflows cleanly to priority-10 API key fallback!
    with SessionLocal() as db:
        sub_obj = db.get(RelayChannel, ch_sub)
        assert sub_obj is not None
        assert ch_router.acquire_channel_slot(sub_obj) is True

    try:
        r2 = client.post(
            "/relay/v1/messages",
            json={"model": "claude-sonnet-4", "messages": [{"role": "user", "content": "overflow"}]},
            headers={"x-api-key": plaintext},
        )
        assert r2.status_code == 200
        assert r2.headers.get("x-moliply-channel") == str(ch_api)
    finally:
        ch_router.release_channel_slot(ch_sub)


def test_commerce_relay_fulfillment_and_refund_revocation(client: TestClient) -> None:
    with SessionLocal() as db:
        prod = Product(
            slug="api-relay-test-pack",
            name="API 中转额度测试包",
            subtitle="自动签发 sk-moliply Key",
            brand="MOLIPLY",
            category=ProductCategory.API,
            delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
            fulfillment_strategy=FulfillmentStrategy.RELAY_API_KEY,
            price=Decimal("72.00"),
            active=True,
        )
        db.add(prod)
        db.flush()

        order = Order(
            order_no="ORD-RELAY-001",
            email="buyer@example.com",
            amount=Decimal("72.00"),
            status=OrderStatus.PAID,
            payment_provider="mock",
        )
        db.add(order)
        db.flush()

        item = OrderItem(
            order_id=order.id,
            product_id=prod.id,
            product_name=prod.name,
            sku_type=SkuType.API_CREDIT_100,
            delivery_type=DeliveryType.ACCOUNT_CREDENTIALS,
            quantity=1,
            unit_price=Decimal("72.00"),
        )
        db.add(item)
        db.commit()

        fulfilled = order_service.fulfill_order(db, order)
        assert fulfilled.status == OrderStatus.DELIVERED
        assert len(fulfilled.items[0].deliveries) == 1
        delivery = fulfilled.items[0].deliveries[0]
        assert delivery.kind == "RELAY_API_KEY"
        payload_text = decrypt_text(delivery.payload_enc)
        assert "API_KEY=sk-moliply-" in payload_text
        issued_key = [line.split("=", 1)[1] for line in payload_text.splitlines() if line.startswith("API_KEY=")][0]

    # Key works immediately
    ok_res = client.get("/relay/v1/me/usage", headers={"Authorization": f"Bearer {issued_key}"})
    assert ok_res.status_code == 200
    assert ok_res.json()["credit_limit_usd"] >= 9.0

    # Refund & revoke disables the RelayApiKey instantaneously
    with SessionLocal() as db:
        rev = order_service.refund_and_revoke_order(db, "ORD-RELAY-001", reason="buyer refund")
        assert rev["revoked_relay_keys"] == 1

    denied = client.get("/relay/v1/me/usage", headers={"Authorization": f"Bearer {issued_key}"})
    assert denied.status_code == 401
