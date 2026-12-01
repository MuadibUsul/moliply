"""Unit & integration tests for explicit registration, Google/GitHub OAuth2, and my-relay-keys."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.relay import accounting
from app.services import oauth


def test_explicit_email_register_and_duplicate_guard(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": "newuser@example.com", "password": "StrongPassword123"},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["email"] == "newuser@example.com"
    assert body["token"]

    # Duplicate email returns 409
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "newuser@example.com", "password": "StrongPassword123"},
    )
    assert dup.status_code == 409

    # Disposable email blocked
    disp = client.post(
        "/api/v1/auth/register",
        json={"email": "temp@mailinator.com", "password": "StrongPassword123"},
    )
    assert disp.status_code == 400


def test_oauth_providers_and_google_github_flow(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("GITHUB_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GITHUB_OAUTH_CLIENT_SECRET", raising=False)

    p0 = client.get("/api/v1/auth/providers").json()
    assert p0["google"] is False
    assert p0["github"] is False
    assert p0["email_register"] is True

    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "g-client-id")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "g-client-secret")
    monkeypatch.setenv("GITHUB_OAUTH_CLIENT_ID", "gh-client-id")
    monkeypatch.setenv("GITHUB_OAUTH_CLIENT_SECRET", "gh-client-secret")

    p1 = client.get("/api/v1/auth/providers").json()
    assert p1["google"] is True
    assert p1["github"] is True

    # Open-redirect protection on `next`
    start_g = client.get("/api/v1/auth/oauth/google/start?next=//evil.com", follow_redirects=False)
    assert start_g.status_code == 302
    loc = start_g.headers["location"]
    assert loc.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    state_g = parse_qs(urlparse(loc).query)["state"][0]
    assert oauth.verify_state(state_g, "google")["next"] == "/orders"

    # Mock Google token + userinfo exchange
    orig_client = httpx.Client

    def _google_handler(req: httpx.Request) -> httpx.Response:
        if "oauth2.googleapis.com/token" in str(req.url):
            return httpx.Response(200, json={"access_token": "g-access-tok"})
        if "openidconnect.googleapis.com/v1/userinfo" in str(req.url):
            return httpx.Response(200, json={"email": "alice@gmail.com", "email_verified": True})
        return httpx.Response(404)

    monkeypatch.setattr(
        "app.services.oauth.httpx.Client",
        lambda **kwargs: orig_client(transport=httpx.MockTransport(_google_handler)),
    )

    cb_g = client.get(
        f"/api/v1/auth/oauth/google/callback?code=authcode123&state={state_g}",
        follow_redirects=False,
    )
    assert cb_g.status_code == 302
    frag = urlparse(cb_g.headers["location"]).fragment
    frag_qs = parse_qs(frag)
    assert "oauth_token" in frag_qs
    assert frag_qs["oauth_email"][0] == "alice@gmail.com"
    jwt_token = frag_qs["oauth_token"][0]

    # Issue a relay key for alice@gmail.com and verify /api/v1/auth/my-relay-keys returns it
    with SessionLocal() as db:
        accounting.issue_relay_key(db, credit_limit_usd=25.0, owner_email="alice@gmail.com", label="Google User Key")
        db.commit()

    my_keys = client.get("/api/v1/auth/my-relay-keys", headers={"Authorization": f"Bearer {jwt_token}"})
    assert my_keys.status_code == 200
    assert len(my_keys.json()["keys"]) == 1
    assert my_keys.json()["keys"][0]["credit_limit_usd"] == 25.0

    # Mock GitHub flow
    start_gh = client.get("/api/v1/auth/oauth/github/start?next=/checkout", follow_redirects=False)
    assert start_gh.status_code == 302
    state_gh = parse_qs(urlparse(start_gh.headers["location"]).query)["state"][0]

    def _gh_handler(req: httpx.Request) -> httpx.Response:
        if "github.com/login/oauth/access_token" in str(req.url):
            return httpx.Response(200, json={"access_token": "gh-access-tok"})
        if "api.github.com/user/emails" in str(req.url):
            return httpx.Response(
                200,
                json=[
                    {"email": "unverified@gh.dev", "primary": False, "verified": False},
                    {"email": "dev@github.example", "primary": True, "verified": True},
                ],
            )
        return httpx.Response(404)

    monkeypatch.setattr(
        "app.services.oauth.httpx.Client",
        lambda **kwargs: orig_client(transport=httpx.MockTransport(_gh_handler)),
    )

    cb_gh = client.get(
        f"/api/v1/auth/oauth/github/callback?code=ghcode&state={state_gh}",
        follow_redirects=False,
    )
    assert cb_gh.status_code == 302
    assert "/checkout#" in cb_gh.headers["location"]
    assert "dev%40github.example" in cb_gh.headers["location"]

    # Tampered state redirects with oauth_error
    bad_cb = client.get("/api/v1/auth/oauth/github/callback?code=x&state=tampered.sig", follow_redirects=False)
    assert bad_cb.status_code == 302
    assert "oauth_error=" in bad_cb.headers["location"]
