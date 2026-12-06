"""Tests for the Universal Multi-Provider CCE Engine (Claude / OpenAI / Gemini),
anti-ban datacenter ASN guards, one-email-three-providers isolation, and
CCE -> moliply.com Relay subscription bridge.
"""

from __future__ import annotations

import asyncio
import base64
from datetime import datetime, timezone
from email.message import EmailMessage
import io
import json
import sys
import tarfile
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

CCE_ROOT = Path(__file__).resolve().parents[1] / "cce_console"
if str(CCE_ROOT) not in sys.path:
    sys.path.insert(0, str(CCE_ROOT))

from core import crypto, mail_reader, pipeline, providers, relay_bridge  # noqa: E402
from core.providers.claude import extract_claude_oauth_from_archive  # noqa: E402
from core.proxy_inspector import ProxyGeoInfo, is_datacenter_or_dirty_isp  # noqa: E402
from db.database import Database  # noqa: E402

KEY = base64.b64encode(b"m" * 32).decode()


@pytest.fixture(autouse=True)
def _env_keys(monkeypatch):
    monkeypatch.setenv("CCE_MASTER_KEY", KEY)
    monkeypatch.setenv("CCE_ADMIN_TOKEN", "test-cce-admin")
    monkeypatch.setenv("RELAY_INTERNAL_SECRET", "test-relay-internal-secret")
    monkeypatch.setenv("CCE_RELAY_BASE_URL", "https://moliply.com")


@pytest.fixture()
def db(tmp_path):
    database = Database(tmp_path / "cce_universal.sqlite3")
    asyncio.run(database.connect())
    yield database
    asyncio.run(database.close())


class _FakeProfiles:
    def __init__(self, database: Database) -> None:
        self._db = database
        self._port = 10100

    async def create_profile(
        self,
        profile_id: str,
        local_proxy_port: int | None = None,
        upstream_proxy_url: str = "",
        expected_ip: str = "",
        os_type: str = "macos",
        batch_id: str | None = None,
        provider: str = "claude",
    ) -> dict[str, Any]:
        self._port += 1
        rec = {
            "profile_id": profile_id,
            "provider": provider,
            "batch_id": batch_id,
            "local_proxy_port": local_proxy_port or self._port,
            "upstream_proxy_url": upstream_proxy_url,
            "expected_ip": expected_ip or "198.51.100.10",
            "os_type": os_type,
            "noise_seed": 42,
            "fingerprint_json": "{}",
        }
        await self._db.insert_profile(rec)
        row = await self._db.get_profile(profile_id)
        assert row is not None
        return row


def _make_claude_archive(profile_id: str, refresh_token: str = "rt-ant-123") -> bytes:
    buf = io.BytesIO()
    creds_json = json.dumps(
        {
            "claudeAiOauth": {
                "accessToken": "at-ant-456",
                "refreshToken": refresh_token,
                "expiresAt": int((datetime.now(timezone.utc).timestamp() + 7200) * 1000),
                "scopes": ["user:inference", "user:profile"],
            }
        }
    ).encode("utf-8")
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        info = tarfile.TarInfo(name=".claude/.credentials.json")
        info.size = len(creds_json)
        tar.addfile(info, io.BytesIO(creds_json))
    return crypto.encrypt_blob(buf.getvalue(), associated=profile_id.encode())


def test_one_email_one_ip_triple_play_and_stock_isolation(db):
    fake_profiles = _FakeProfiles(db)
    raw = "alice@gmail.com,abcd efgh ijkl mnop,198.51.100.25,socks5://u:p@198.51.100.25:1080,pro"

    for prov, expected_pid in (("claude", "alice"), ("openai", "alice-openai"), ("gemini", "alice-gemini")):
        rows, errors = pipeline.parse_import(raw, default_provider=prov)
        assert not errors
        created = asyncio.run(pipeline.create_job(db, fake_profiles, rows[0], warmup_days=2))
        assert created["profile_id"] == expected_pid
        assert created["provider"] == prov

    # Duplicate on same provider must still be rejected
    dup_rows, _ = pipeline.parse_import(raw, default_provider="openai")
    with pytest.raises(pipeline.PipelineError, match="已在流程中"):
        asyncio.run(pipeline.create_job(db, fake_profiles, dup_rows[0]))

    # Mark openai & gemini ready with oauth_tokens_enc, claude still queued:
    # .shop's default Claude summary (`ready_pro`) MUST stay 0!
    for pid, prov in (("alice-openai", "openai"), ("alice-gemini", "gemini")):
        tok = crypto.encrypt_blob(
            json.dumps({"provider": prov, "access_token": f"at-{prov}", "refresh_token": f"rt-{prov}"}).encode(),
            associated=pid.encode(),
        )
        asyncio.run(db.save_oauth_tokens(pid, tok))
        asyncio.run(db.execute("UPDATE account_jobs SET stage = 'ready' WHERE profile_id = ?", (pid,)))

    summary = asyncio.run(pipeline.pool_inventory_summary(db))
    assert summary["ready_pro"] == 0
    assert summary["by_provider"]["claude"]["ready_pro"] == 0
    assert summary["by_provider"]["openai"]["ready_pro"] == 1
    assert summary["by_provider"]["gemini"]["ready_pro"] == 1


def test_datacenter_asn_guard_blocks_resold_vps_even_when_is_hosting_false():
    clean_geo = ProxyGeoInfo(
        ip="73.162.10.5",
        country_code="US",
        timezone="America/Los_Angeles",
        latitude=37.77,
        longitude=-122.41,
        locale="en-US",
        isp="Comcast Cable Communications, LLC",
        asn="AS7922 Comcast Cable",
        is_hosting=False,
    )
    dirty, _ = is_datacenter_or_dirty_isp(clean_geo)
    assert dirty is False

    stealth_vps = ProxyGeoInfo(
        ip="45.76.12.9",
        country_code="US",
        timezone="America/New_York",
        latitude=40.71,
        longitude=-74.00,
        locale="en-US",
        isp="Choopa, LLC",
        asn="AS20473 The Constant Company / Vultr",
        is_hosting=False,
    )
    dirty2, reason2 = is_datacenter_or_dirty_isp(stealth_vps)
    assert dirty2 is True
    assert "vultr" in reason2.lower() or "choopa" in reason2.lower()


def test_extract_claude_oauth_and_push_to_relay_enforces_proxy_and_syncs(db, monkeypatch):
    fake_profiles = _FakeProfiles(db)
    rows, _ = pipeline.parse_import(
        "pro1@gmail.com,abcd efgh ijkl mnop,73.15.20.9,socks5://res:pw@73.15.20.9:1080,pro",
        default_provider="claude",
    )
    created = asyncio.run(pipeline.create_job(db, fake_profiles, rows[0], warmup_days=0))
    pid = created["profile_id"]
    archive = _make_claude_archive(pid, refresh_token="rt-claude-live-999")
    asyncio.run(db.save_credentials(pid, archive))

    # 1) Dirty datacenter geo blocks push_profile_to_relay
    asyncio.run(
        db.save_geo(
            pid,
            json.dumps({"ip": "73.15.20.9", "isp": "DigitalOcean, LLC", "asn": "AS14061", "is_hosting": False}),
        )
    )
    with pytest.raises(relay_bridge.RelayBridgeError, match="防封拦截"):
        asyncio.run(relay_bridge.push_profile_to_relay(db, pid))

    # 2) Clean residential ISP geo succeeds and sends proxy + max_concurrency=1
    asyncio.run(
        db.save_geo(
            pid,
            json.dumps({"ip": "73.15.20.9", "isp": "AT&T Internet", "asn": "AS7018", "is_hosting": False}),
        )
    )
    captured_req: dict[str, Any] = {}

    class _MockAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, *, json: dict[str, Any], headers: dict[str, str]):
            captured_req["url"] = url
            captured_req["json"] = json
            captured_req["headers"] = headers
            return httpx.Response(
                200,
                json={"ok": True, "channel_id": 88, "provider": "anthropic", "status": "ACTIVE"},
            )

    monkeypatch.setattr(relay_bridge.httpx, "AsyncClient", _MockAsyncClient)
    res = asyncio.run(relay_bridge.push_profile_to_relay(db, pid))
    assert res["channel_id"] == 88
    assert captured_req["url"] == "https://moliply.com/internal/cce/sync-subscription"
    assert captured_req["headers"]["X-Relay-Internal-Secret"] == "test-relay-internal-secret"
    assert captured_req["json"]["provider"] == "anthropic"
    assert captured_req["json"]["refresh_token"] == "rt-claude-live-999"
    assert captured_req["json"]["proxy_url"] == "socks5://res:pw@73.15.20.9:1080"
    assert captured_req["json"]["max_concurrency"] == 1
    assert captured_req["json"]["sticky_ttl_seconds"] == 1800

    prof = asyncio.run(db.get_profile(pid))
    assert prof is not None
    assert prof["relay_channel_id"] == 88
    assert prof["relay_synced_at"]


def test_mail_reader_provider_sender_filters():
    msg = EmailMessage()
    msg["From"] = "OpenAI <noreply@tm.openai.com>"
    msg["Subject"] = "Your ChatGPT code is 482910"
    msg.set_content("Enter verification code 482910 to continue.")
    raw = msg.as_bytes()
    now = datetime.utcnow()

    # Default Anthropic filter ignores OpenAI mail
    assert mail_reader.extract_code(raw, since=now, now=now) is None
    # OpenAI filter extracts 482910
    found = mail_reader.extract_code(
        raw, since=now, now=now, sender_filters=mail_reader.PROVIDER_SENDERS["openai"]
    )
    assert found is not None
    assert found.code == "482910"


def test_claude_launcher_key_rejects_non_claude_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("CCE_DB_PATH", str(tmp_path / "api_test.sqlite3"))
    monkeypatch.setenv("CCE_WORKER_INTERVAL", "0")
    monkeypatch.setenv("CCE_REAPER_INTERVAL", "0")
    from core import profile_manager

    monkeypatch.setattr(profile_manager, "installed_verstr", lambda: "135.0")
    from api.app import create_app

    with TestClient(create_app()) as client:
        headers = {"X-Admin-Token": "test-cce-admin"}
        r = client.post(
            "/admin/profiles",
            headers=headers,
            json={
                "profile_id": "gem-acct-1",
                "upstream_proxy_url": "socks5://u:p@198.51.100.77:1080",
                "expected_ip": "198.51.100.77",
                "os_type": "macos",
                "provider": "gemini",
            },
        )
        assert r.status_code == 201
        assert r.json()["provider"] == "gemini"

        bad_key = client.post(
            "/admin/keys",
            headers=headers,
            json={"profile_id": "gem-acct-1", "plan_tier": "pro", "valid_days": 30},
        )
        assert bad_key.status_code == 400
        assert "gemini" in bad_key.json()["detail"]
