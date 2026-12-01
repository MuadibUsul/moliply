"""Unit tests for the unified Telegram + Webhook Ops Alert Dispatcher."""

from __future__ import annotations

import pytest

from app.services import alerts


class _DummyResp:
    def __init__(self, status_code: int = 200) -> None:
        self.status_code = status_code


def test_alert_channels_status_and_fanout(monkeypatch: pytest.MonkeyPatch) -> None:
    alerts.reset_dedup_cache()
    monkeypatch.delenv("ALERT_TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("ALERT_TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("ALERT_WEBHOOK_URL", raising=False)

    assert alerts.alert_channels_status()["any_configured"] is False
    empty = alerts.send_ops_alert("Test", "No channels")
    assert empty["sent"] is False
    assert empty["reason"] == "no_channels_configured"

    monkeypatch.setenv("ALERT_TELEGRAM_BOT_TOKEN", "123456:FAKE_TOKEN")
    monkeypatch.setenv("ALERT_TELEGRAM_CHAT_ID", "-100999888")
    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://hooks.example.com/ops")

    status = alerts.alert_channels_status()
    assert status["telegram_configured"] is True
    assert status["webhook_configured"] is True

    calls: list[tuple[str, dict]] = []

    def _fake_post(url: str, json: dict, timeout: float = 6.0):  # noqa: A002
        calls.append((url, json))
        return _DummyResp(200)

    monkeypatch.setattr(alerts.httpx, "post", _fake_post)

    res = alerts.send_ops_alert(
        "热备池见底",
        "当前可用 Pro 账号为 0",
        severity="warning",
        dedup_key="pool:empty",
        cooldown_seconds=60,
        metadata={"ready_pro": 0},
    )
    assert res["sent"] is True
    assert res["channels"]["telegram"]["ok"] is True
    assert res["channels"]["webhook"]["ok"] is True
    assert len(calls) == 2
    assert "api.telegram.org/bot123456:FAKE_TOKEN/sendMessage" in calls[0][0]
    assert calls[1][0] == "https://hooks.example.com/ops"

    # Second alert with same dedup_key within cooldown is suppressed
    res2 = alerts.send_ops_alert(
        "热备池见底",
        "再次触发",
        severity="warning",
        dedup_key="pool:empty",
        cooldown_seconds=60,
    )
    assert res2["sent"] is False
    assert res2["suppressed"] is True
    assert len(calls) == 2
