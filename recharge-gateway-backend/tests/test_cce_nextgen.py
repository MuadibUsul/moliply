"""Unit & integration tests for all 6 Next-Gen CCE Architecture Pillars."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

CCE_ROOT = Path(__file__).resolve().parents[1] / "cce_console"
if str(CCE_ROOT) not in sys.path:
    sys.path.insert(0, str(CCE_ROOT))


@pytest.fixture()
def cce_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "cce_test.sqlite3"
    monkeypatch.setenv("CCE_DB_PATH", str(db_path))
    monkeypatch.setenv("CCE_ADMIN_TOKEN", "test-admin-token-nextgen")
    monkeypatch.setenv("CCE_MASTER_KEY", "test-master-key-nextgen-32bytes!")
    monkeypatch.setenv("CCE_TUNNEL_HOST", "192.255.140.230")
    monkeypatch.setenv("CCE_TUNNEL_PORT", "8444")
    monkeypatch.setenv("CCE_REAPER_INTERVAL", "0")
    monkeypatch.setenv("CCE_WORKER_INTERVAL", "0")
    monkeypatch.setenv("CCE_TUNNEL_SECRETS", str(tmp_path / "cce.secrets"))

    from api import app as cce_app_mod
    from core import nextgen

    monkeypatch.setattr(cce_app_mod, "DB_PATH", str(db_path))
    monkeypatch.setattr(cce_app_mod, "TUNNEL_HOST", "192.255.140.230")
    monkeypatch.setattr(cce_app_mod, "TUNNEL_PORT", 8444)
    monkeypatch.setattr(cce_app_mod, "REAPER_INTERVAL", 0.0)
    monkeypatch.setattr(cce_app_mod, "WORKER_INTERVAL", 0.0)
    monkeypatch.setattr(cce_app_mod.state, "reaper", None)
    monkeypatch.setattr(cce_app_mod.state, "worker", None)

    nextgen.reset_runtime_state()
    nextgen.fair_use_limiter.configure(rpm=600, burst=50)

    app = cce_app_mod.create_app()
    with TestClient(app) as client:
        yield client, db_path, cce_app_mod, nextgen

    nextgen.reset_runtime_state()


def _admin_headers() -> dict[str, str]:
    return {"x-admin-token": "test-admin-token-nextgen"}


def _seed_profile(db_path: Path, profile_id: str, ip: str, port: int, status: str = "IDLE") -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "INSERT INTO profiles (profile_id, local_proxy_port, upstream_proxy_url, expected_ip,"
            " os_type, noise_seed, fingerprint_json, claude_credentials_enc, status)"
            " VALUES (?, ?, ?, ?, 'macos', 7, '{}', ?, ?)",
            (
                profile_id,
                port,
                f"http://user:pass@{ip}:8000",
                ip,
                b"sealed-demo-credentials-blob",
                status,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def test_pillar1_logical_seat_hot_failover_and_auto_heal(cce_client) -> None:
    client, db_path, cce_app_mod, nextgen = cce_client
    _seed_profile(db_path, "prof_primary", "1.1.1.1", 10101)
    _seed_profile(db_path, "prof_standby1", "2.2.2.2", 10102)
    _seed_profile(db_path, "prof_standby2", "3.3.3.3", 10103)

    key_res = client.post(
        "/admin/keys",
        headers=_admin_headers(),
        json={"profile_id": "prof_primary", "plan_tier": "pro", "valid_days": 30},
    )
    assert key_res.status_code == 201
    card_key = key_res.json()["card_key"]

    # Manual hot failover rebinds card_key -> prof_standby1 without changing card_key
    fo = client.post(
        f"/admin/keys/{card_key}/failover",
        headers=_admin_headers(),
        json={"reason": "operator_swap"},
    )
    assert fo.status_code == 200, fo.text
    body = fo.json()
    assert body["from_profile_id"] == "prof_primary"
    assert body["to_profile_id"] == "prof_standby1"

    # Mark old primary BANNED and prof_standby1 PROXY_DEAD -> auto_heal swaps to prof_standby2
    assert client.post(
        "/admin/profiles/prof_primary/status",
        headers=_admin_headers(),
        json={"status": "BANNED"},
    ).status_code == 200
    st = client.post(
        "/admin/profiles/prof_standby1/status",
        headers=_admin_headers(),
        json={"status": "PROXY_DEAD"},
    )
    assert st.status_code == 200
    assert client.portal is not None
    healed = client.portal.call(nextgen.auto_heal_degraded_seats, cce_app_mod.state.db)
    assert len(healed) == 1
    assert healed[0]["card_key"] == card_key
    assert healed[0]["from_profile_id"] == "prof_standby1"
    assert healed[0]["to_profile_id"] == "prof_standby2"

    # Admin status reports total failovers
    status_res = client.get("/admin/status", headers=_admin_headers())
    assert status_res.status_code == 200
    assert status_res.json()["failovers_total"] == 2


def test_pillar2_ephemeral_lease_single_device_and_hot_revoke(cce_client) -> None:
    client, db_path, _cce_app_mod, nextgen = cce_client
    _seed_profile(db_path, "prof_lease", "4.4.4.4", 10104)

    key_res = client.post(
        "/admin/keys",
        headers=_admin_headers(),
        json={"profile_id": "prof_lease", "plan_tier": "pro", "valid_days": 30},
    )
    card_key = key_res.json()["card_key"]
    secret = key_res.json()["tunnel_secret"]
    launcher_headers = {"Authorization": f"Bearer {card_key}", "X-Tunnel-Secret": secret}

    # Device A leases an ephemeral token
    l1 = client.post("/launcher/lease", headers=launcher_headers, json={"device_id": "macbook-pro-A"})
    assert l1.status_code == 200, l1.text
    tok_a = l1.json()["ephemeral_token"]
    assert l1.json()["evicted_previous_device"] is False
    claims_a = nextgen.verify_ephemeral_lease(tok_a, device_id="macbook-pro-A")
    assert claims_a["card_key"] == card_key

    # Device B leases with the same key -> evicts Device A immediately
    l2 = client.post("/launcher/lease", headers=launcher_headers, json={"device_id": "thinkpad-B"})
    assert l2.status_code == 200, l2.text
    tok_b = l2.json()["ephemeral_token"]
    assert l2.json()["evicted_previous_device"] is True

    with pytest.raises(nextgen.LeaseError, match="evicted"):
        nextgen.verify_ephemeral_lease(tok_a, device_id="macbook-pro-A")

    # Device B token is valid until instant revocation
    assert nextgen.verify_ephemeral_lease(tok_b, device_id="thinkpad-B")["card_key"] == card_key

    # Instant hot revocation rejects Device B token & future launcher calls in O(1)
    rev = client.post(f"/admin/keys/{card_key}/revoke", headers=_admin_headers())
    assert rev.status_code == 200
    with pytest.raises(nextgen.LeaseError, match="revoked"):
        nextgen.verify_ephemeral_lease(tok_b, device_id="thinkpad-B")

    l3 = client.post("/launcher/lease", headers=launcher_headers, json={"device_id": "thinkpad-B"})
    assert l3.status_code == 403


def test_pillar3_zero_content_telemetry_and_fair_use_rate_limit(cce_client) -> None:
    client, db_path, _cce_app_mod, nextgen = cce_client
    _seed_profile(db_path, "prof_rl", "5.5.5.5", 10105)
    nextgen.fair_use_limiter.configure(rpm=60, burst=2)

    key_res = client.post(
        "/admin/keys",
        headers=_admin_headers(),
        json={"profile_id": "prof_rl", "plan_tier": "pro", "valid_days": 30},
    )
    card_key = key_res.json()["card_key"]
    secret = key_res.json()["tunnel_secret"]
    headers = {"Authorization": f"Bearer {card_key}", "X-Tunnel-Secret": secret}

    assert client.get("/launcher/doctor", headers=headers).status_code == 200
    assert client.get("/launcher/doctor", headers=headers).status_code == 200
    # 3rd immediate burst request hits 429 fair-use limit
    r3 = client.get("/launcher/doctor", headers=headers)
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers

    tel = client.get("/admin/telemetry", headers=_admin_headers())
    assert tel.status_code == 200
    snap = tel.json()["telemetry"]
    assert snap["requests_total"] >= 3
    assert snap["rate_limited_total"] >= 1


def test_pillar4_dx_installers_doctor_and_443_ws_fallback(cce_client) -> None:
    client, db_path, _cce_app_mod, _nextgen = cce_client
    _seed_profile(db_path, "prof_dx", "6.6.6.6", 10106)

    sh = client.get("/install.sh")
    assert sh.status_code == 200
    assert "#!/usr/bin/env sh" in sh.text
    assert "/launcher/bundle" in sh.text

    ps1 = client.get("/install.ps1")
    assert ps1.status_code == 200
    assert "Invoke-WebRequest" in ps1.text
    assert "/launcher/doctor" in ps1.text

    key_res = client.post(
        "/admin/keys",
        headers=_admin_headers(),
        json={"profile_id": "prof_dx", "plan_tier": "pro", "valid_days": 30},
    )
    card_key = key_res.json()["card_key"]
    secret = key_res.json()["tunnel_secret"]
    headers = {"Authorization": f"Bearer {card_key}", "X-Tunnel-Secret": secret}

    doc = client.get("/launcher/doctor", headers=headers)
    assert doc.status_code == 200
    d = doc.json()
    assert d["ok"] is True
    assert d["primary_gateway"] == "192.255.140.230:8444"
    assert d["fallback_ws_url"].endswith("/tunnel/ws")

    # Obtain ephemeral lease and connect over 443 WebSocket fallback
    lease = client.post("/launcher/lease", headers=headers, json={"device_id": "dev-ws-1"}).json()
    with client.websocket_connect(f"/tunnel/ws?token={lease['ephemeral_token']}&device_id=dev-ws-1") as ws:
        ready = ws.receive_json()
        assert ready["type"] == "ready"
        assert ready["transport"] == "wss-443"
        assert ready["profile_id"] == "prof_dx"
        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong["type"] == "pong"


def test_pillar5_sticky_egress_backup_promotion(cce_client) -> None:
    client, db_path, _cce_app_mod, _nextgen = cce_client
    _seed_profile(db_path, "prof_egress", "7.7.7.7", 10107)

    # Register two backups in us-west with different RTTs
    b1 = client.post(
        "/admin/egress/prof_egress/backup",
        headers=_admin_headers(),
        json={"proxy_url": "http://u:p@7.7.7.8:8000", "expected_ip": "7.7.7.8", "region": "us-west", "rtt_ms": 140.0},
    )
    b2 = client.post(
        "/admin/egress/prof_egress/backup",
        headers=_admin_headers(),
        json={"proxy_url": "http://u:p@7.7.7.9:8000", "expected_ip": "7.7.7.9", "region": "us-west", "rtt_ms": 42.0},
    )
    assert b1.status_code == 201 and b2.status_code == 201

    # Failures 1 & 2 stay sticky on primary
    p1 = client.post("/admin/egress/prof_egress/probe", headers=_admin_headers(), json={"ok": False, "preferred_region": "us-west"})
    p2 = client.post("/admin/egress/prof_egress/probe", headers=_admin_headers(), json={"ok": False, "preferred_region": "us-west"})
    assert p1.json()["promoted"] is False
    assert p2.json()["promoted"] is False

    # 3rd consecutive failure promotes the lowest-RTT same-region backup (7.7.7.9)
    p3 = client.post("/admin/egress/prof_egress/probe", headers=_admin_headers(), json={"ok": False, "preferred_region": "us-west"})
    assert p3.status_code == 200
    assert p3.json()["promoted"] is True
    assert p3.json()["new_expected_ip"] == "7.7.7.9"

    # Profile in DB now points to the promoted backup
    prof = client.get("/admin/profiles/prof_egress", headers=_admin_headers()).json()
    assert prof["expected_ip"] == "7.7.7.9"


def test_pillar6_edge_node_federation(cce_client) -> None:
    client, _db_path, _cce_app_mod, _nextgen = cce_client

    r1 = client.post(
        "/admin/nodes/register",
        headers=_admin_headers(),
        json={"node_id": "edge-us-lax-01", "region": "us-west", "endpoint": "https://lax.moliply.shop", "capacity": 80},
    )
    assert r1.status_code == 201

    hb = client.post(
        "/admin/nodes/edge-us-lax-01/heartbeat",
        headers=_admin_headers(),
        json={"active_profiles": 23, "status": "online"},
    )
    assert hb.status_code == 200

    nodes = client.get("/admin/nodes", headers=_admin_headers()).json()
    assert nodes["summary"]["total_nodes"] == 1
    assert nodes["summary"]["online_nodes"] == 1
    assert nodes["summary"]["available_slots"] == 57
