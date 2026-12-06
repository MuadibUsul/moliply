"""FastAPI control plane.

Two audiences:
  * the operator (admin token) — create profiles, issue card keys, inspect state;
  * the customer launcher (card key + tunnel secret) — fetch credentials, geo
    targets and tunnel endpoint, then report health.

Admin routes live under `/admin` and are gated by `CCE_ADMIN_TOKEN`; launcher
routes take the card key as a bearer token so a leaked URL alone is not enough.
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import io
import json
import logging
import os
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from core import card_pool, nextgen, pipeline, providers, relay_bridge, warmup
from core.browser_pool import BrowserPool
from core.crypto import CryptoError, decrypt_blob
from core.lifecycle import COOLDOWN, cooldown_until, sweep_reaperable
from core.lifecycle import mark as mark_status
from core.profile_manager import ProfileError, ProfileManager
from core.proxy_inspector import ProxyInspector, ProxyKillSwitchError
from core.secret_export import export_secrets
from core.singbox_manager import SingBoxError, SingBoxManager
from db.database import PLAN_TIERS, Database
from util.ids import new_card_key, new_token

DB_PATH = os.environ.get("CCE_DB_PATH", "data/cce.sqlite3")
# Served under a sub-path when embedded in another app (e.g. "/cce").
BASE_PATH = os.environ.get("CCE_BASE_PATH", "").rstrip("/")
CONSOLE_PATH = Path(__file__).with_name("console.html")
# Where the operator drops launcher binaries for customers to download.
CLIENT_DIR = Path(os.environ.get("CCE_CLIENT_DIR", "data/clients"))
ADMIN_TOKEN_ENV = "CCE_ADMIN_TOKEN"
TUNNEL_HOST = os.environ.get("CCE_TUNNEL_HOST", "")
TUNNEL_PORT = int(os.environ.get("CCE_TUNNEL_PORT", "8443"))
logger = logging.getLogger("cce.api")
# Seconds between cooldown and lease sweeps. Zero disables the task (tests drive
# it by hand).
REAPER_INTERVAL = float(os.environ.get("CCE_REAPER_INTERVAL", "30"))
# Seconds between automated pipeline picks. 0 disables the worker (tests / manual
# mode), which is the only way to keep an unattended box from running at all.
WORKER_INTERVAL = float(os.environ.get("CCE_WORKER_INTERVAL", "20"))


class ProfileCreate(BaseModel):
    profile_id: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    upstream_proxy_url: str = Field(min_length=8)
    expected_ip: str = Field(min_length=3)
    os_type: str = Field(default="macos", pattern=r"^(macos|windows|linux)$")
    provider: str = Field(default="claude", max_length=24)
    batch_id: str | None = None
    local_proxy_port: int | None = Field(default=None, ge=10001, le=11000)


class BatchCreate(BaseModel):
    batch_id: str = Field(min_length=2, max_length=64)
    bin_prefix: str = Field(min_length=4, max_length=10)
    billing_country: str = Field(min_length=2, max_length=2)
    max_accounts: int = Field(default=10, ge=1, le=100)


class ImportCredentials(BaseModel):
    path: str


class AccountImport(BaseModel):
    """Pasted rows of `email,app_password,ip[,proxy[,plan[,password[,provider]]]]`."""

    text: str = Field(min_length=3, max_length=200_000)
    proxy_template: str = Field(default="", max_length=200)
    warmup_days: int | None = Field(default=None, ge=0, le=14)
    plan: str = Field(default="", max_length=32)
    provider: str = Field(default="claude", max_length=24)


class RelayPushBody(BaseModel):
    group_slug: str = Field(default="owner-subscriptions", max_length=48)
    activate: bool = True
    allow_datacenter_proxy: bool = False
    max_concurrency: int = Field(default=1, ge=1, le=5)
    sticky_ttl_seconds: int = Field(default=1800, ge=60, le=86400)


class RelayBatchPushBody(BaseModel):
    provider: str | None = None
    group_slug: str = Field(default="owner-subscriptions", max_length=48)
    activate: bool = True


class CardIssue(BaseModel):
    items: list[dict[str, Any]] = Field(min_length=1, max_length=200)


class CardMint(BaseModel):
    count: int = Field(default=1, ge=1, le=20)
    amount_usd: float | None = Field(default=None, ge=1.0, le=500.0)
    billing_zip: str = Field(default="", max_length=16)


class JobRun(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
    concurrency: int = Field(default=2, ge=1, le=5)


class PoolPromote(BaseModel):
    count: int = Field(default=1, ge=1, le=10)
    wait: bool = False


class HotStandbyConfig(BaseModel):
    target: int = Field(default=0, ge=0, le=50)


class JobProxy(BaseModel):
    """Correct a proxy/exit IP after import, then re-register the route."""

    upstream_proxy_url: str = Field(min_length=8)
    expected_ip: str = Field(min_length=3)


class ProxyProbe(BaseModel):
    """A candidate proxy to grade before use; the IP is discovered when absent."""

    upstream_proxy_url: str = Field(min_length=8)
    expected_ip: str = ""


class KeyIssue(BaseModel):
    profile_id: str
    plan_tier: str = Field(pattern=r"^(pro|max_5x|max_20x|env_only)$")
    valid_days: int = Field(default=30, ge=1, le=365)


class StatusReport(BaseModel):
    """A launcher's judgement about the session it just ran."""

    status: str = Field(pattern=r"^(IDLE|BUSY|AUTH_EXPIRED|COOLDOWN|PROXY_DEAD|BANNED)$")
    reason: str | None = Field(default=None, max_length=200)
    cooldown_seconds: int | None = Field(default=None, ge=0, le=86400)


class LeaseRequest(BaseModel):
    device_id: str = Field(min_length=3, max_length=128)
    ttl_seconds: int = Field(default=900, ge=60, le=3600)


class FailoverRequest(BaseModel):
    reason: str = Field(default="manual", max_length=120)
    target_profile_id: str | None = None


class EgressBackupCreate(BaseModel):
    proxy_url: str = Field(min_length=8)
    expected_ip: str = Field(min_length=3)
    region: str = Field(default="us", max_length=32)
    rtt_ms: float | None = Field(default=None, ge=0.0)


class EgressProbeReport(BaseModel):
    ok: bool
    rtt_ms: float | None = Field(default=None, ge=0.0)
    failure_threshold: int = Field(default=3, ge=1, le=20)
    preferred_region: str | None = Field(default=None, max_length=32)


class EdgeNodeRegister(BaseModel):
    node_id: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    region: str = Field(min_length=2, max_length=32)
    endpoint: str = Field(min_length=4, max_length=256)
    capacity: int = Field(default=50, ge=1, le=5000)
    meta: dict[str, Any] = Field(default_factory=dict)


class EdgeNodeHeartbeat(BaseModel):
    active_profiles: int = Field(default=0, ge=0, le=5000)
    status: str = Field(default="online", pattern=r"^(online|draining|offline)$")
    meta: dict[str, Any] | None = None


class State:
    """Process-wide wiring, populated on startup."""

    db: Database
    profiles: ProfileManager
    inspector: ProxyInspector
    pool: BrowserPool
    singbox: SingBoxManager
    reaper: asyncio.Task[None] | None = None
    worker: asyncio.Task[None] | None = None


state = State()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _moliply_admin(cookie: str, bearer: str) -> bool:
    """Accept a MOLIPLY admin session when embedded in that app."""
    token = cookie or bearer
    if not token:
        return False
    secret = os.environ.get("MOLIPLY_ADMIN_JWT_SECRET") or os.environ.get("ADMIN_JWT_SECRET", "")
    if not secret:
        return False
    try:
        import jwt

        payload = jwt.decode(token, secret, algorithms=["HS256"])
    except Exception:  # noqa: BLE001
        return False
    return payload.get("role") == "admin"


def require_admin(
    x_admin_token: Annotated[str | None, Header()] = None,
    authorization: Annotated[str | None, Header()] = None,
    cookie: Annotated[str | None, Header()] = None,
) -> None:
    bearer = ""
    if authorization and authorization.lower().startswith("bearer "):
        bearer = authorization.split(" ", 1)[1].strip()
    moliply_token = ""
    for part in (cookie or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == "moliply_admin":
            moliply_token = value
            break

    if _moliply_admin(moliply_token, bearer):
        return

    expected = os.environ.get(ADMIN_TOKEN_ENV, "")
    if not expected:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "admin token not configured")
    if not x_admin_token or not hmac.compare_digest(x_admin_token, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "bad admin token")


async def _launcher_key(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    x_tunnel_secret: Annotated[str | None, Header()] = None,
    x_session_id: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Require both delivery credentials and an active session on later routes."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer card key")
    card_key = authorization.split(" ", 1)[1].strip()
    if nextgen.is_key_revoked(card_key):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "card key revoked")
    allowed, retry_after = nextgen.fair_use_limiter.consume(card_key)
    if not allowed:
        nextgen.telemetry.record(card_key=card_key, latency_ms=0.0, status_code=429)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"fair-use rate limit exceeded; retry after {retry_after}s",
            headers={"Retry-After": str(max(1, int(retry_after)))},
        )
    row = await state.db.active_delivery_key(card_key, _now_iso())
    if row is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "card key invalid, revoked or expired")
    if not hmac.compare_digest(str(row["tunnel_secret"]), x_tunnel_secret or ""):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "tunnel secret mismatch")
    path = request.url.path.rstrip("/")
    pre_session = (
        path.endswith("/launcher/session")
        or path.endswith("/launcher/bundle")
        or path.endswith("/launcher/lease")
        or path.endswith("/launcher/doctor")
        or "/launcher/client/" in path
    )
    if not pre_session:
        if row["profile_status"] != "BUSY" or not x_session_id or row["active_session_id"] != x_session_id:
            raise HTTPException(status.HTTP_409_CONFLICT, "session is not active")
    nextgen.telemetry.record(card_key=card_key, latency_ms=1.0, status_code=200)
    return row


async def _reaper_loop(interval: float) -> None:
    """Free expired cooldowns, dead BUSY leases, and auto-heal degraded seats.

    Runs on the server because only the server may write status; a launcher that
    is `kill -9`ed can never report its own recovery, so its lease has to expire
    here instead of waiting for an operator.
    """
    while True:
        try:
            await asyncio.sleep(interval)
            reaped = await sweep_reaperable(state.db)
            healed = await nextgen.auto_heal_degraded_seats(state.db)
            if healed:
                logger.info("auto-healed %d degraded customer seat(s)", len(healed))
                summary = ", ".join(f"{h['card_key'][:10]}:{h['from_profile_id']}->{h['to_profile_id']}" for h in healed)
                asyncio.create_task(
                    nextgen.notify_ops_alert_async(
                        "CCE 席位自动热切换自愈",
                        f"已无感切换 {len(healed)} 个异常席位：{summary}",
                    )
                )
            if reaped or healed:
                await _export_secrets()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a bad sweep must not kill the loop
            pass


async def _worker_loop(interval: float) -> None:
    """Drain the account pipeline without anyone pressing a button.

    One job at a time and a pause between them: each job is a full Camoufox
    browser and the host has ~1.5 GB spare, so serial is the safe default. A
    busy loop is skipped, not queued, because the pool already refuses a
    profile that is under a browser.
    """
    while True:
        try:
            await asyncio.sleep(interval)
            if not await pipeline.has_actionable_jobs(state.db):
                continue
            await pipeline.run_pending(state.db, state.pool, limit=1, concurrency=1)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a bad run must not kill the loop
            logger.exception("account worker iteration failed")


def create_app() -> FastAPI:
    app = FastAPI(title="Claude Cluster Engine", version="0.1.0", docs_url="/cce-docs", openapi_url="/openapi.json")

    async def _requeue_orphans() -> int:
        """Put jobs left mid-flight by the last process back in the queue.

        Accounts resting in the multi-day warm-up pool (`stage = 'registered'`
        with `warmup_completed > 0` or `next_action_at IS NOT NULL`) are kept
        in `registered` and only have their profile lease freed to `IDLE`.
        """
        rows = await state.db.fetch_all(
            "SELECT profile_id, stage, COALESCE(warmup_completed, 0) AS warmup_completed, next_action_at"
            " FROM account_jobs WHERE stage IN ('registering', 'registered', 'subscribing')"
        )
        requeued = 0
        for row in rows:
            in_warmup_pool = row["stage"] == "registered" and (
                int(row["warmup_completed"] or 0) > 0 or row.get("next_action_at") is not None
            )
            if not in_warmup_pool:
                await state.db.execute(
                    "UPDATE account_jobs SET stage = 'queued', updated_at = CURRENT_TIMESTAMP"
                    " WHERE profile_id = ? AND stage <> 'queued'",
                    (row["profile_id"],),
                )
                requeued += 1
            await state.db.set_status(row["profile_id"], "IDLE")
        # Also release any subscription cards stranded in_use by the crashed process.
        await state.db.execute(
            "UPDATE subscription_cards SET status = 'available' WHERE status = 'in_use'"
        )
        return requeued

    @app.on_event("startup")
    async def _startup() -> None:
        state.db = Database(DB_PATH)
        await state.db.connect()
        state.profiles = ProfileManager(state.db)
        state.inspector = ProxyInspector(state.db)
        state.singbox = SingBoxManager()
        state.pool = BrowserPool(state.db, state.profiles, state.inspector)
        await _restore_routes()
        await sweep_reaperable(state.db)
        requeued = await _requeue_orphans()
        if requeued:
            logger.warning("%d job(s) left mid-flight were requeued", requeued)
        await _export_secrets()
        if REAPER_INTERVAL > 0:
            state.reaper = asyncio.create_task(_reaper_loop(REAPER_INTERVAL))
        if WORKER_INTERVAL > 0:
            state.worker = asyncio.create_task(_worker_loop(WORKER_INTERVAL))

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        if state.reaper is not None:
            state.reaper.cancel()
            try:
                await state.reaper
            except asyncio.CancelledError:
                pass
            state.reaper = None
        if state.worker is not None:
            state.worker.cancel()
            try:
                await state.worker
            except asyncio.CancelledError:
                pass
            state.worker = None
        await state.singbox.stop()
        await state.db.close()

    app.state.cce_startup = _startup
    app.state.cce_shutdown = _shutdown

    async def _restore_routes() -> None:
        """Rebuild the port map from the database, then bring sing-box back up.

        The map is in-memory state, so a restart would otherwise leave every
        profile reachable in the records but with no inbound to reach it -- and
        `/admin/singbox/reload` refuses to render an empty map.
        """
        for row in await state.db.list_profiles():
            state.singbox.register(row["profile_id"], row["local_proxy_port"], row["upstream_proxy_url"])
        if state.singbox.available:
            try:
                await state.singbox.reload()
            except SingBoxError:
                # A foreign listener on one of the ports must not stop the API.
                pass

    @app.exception_handler(ProxyKillSwitchError)
    async def _kill_switch(_request: Any, exc: ProxyKillSwitchError) -> JSONResponse:
        return JSONResponse(
            {"error": "kill_switch", "reason": exc.reason, "detail": str(exc)},
            status_code=status.HTTP_409_CONFLICT,
        )

    @app.exception_handler(ProfileError)
    async def _profile_error(_request: Any, exc: ProfileError) -> JSONResponse:
        return JSONResponse({"error": "profile", "detail": str(exc)}, status_code=status.HTTP_400_BAD_REQUEST)

    @app.exception_handler(CryptoError)
    async def _crypto_error(_request: Any, exc: CryptoError) -> JSONResponse:
        return JSONResponse({"error": "crypto", "detail": str(exc)}, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @app.exception_handler(SingBoxError)
    async def _singbox_error(_request: Any, exc: SingBoxError) -> JSONResponse:
        return JSONResponse({"error": "singbox", "detail": str(exc)}, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    # -- console -----------------------------------------------------------

    def _render_console_html() -> HTMLResponse:
        html = CONSOLE_PATH.read_text(encoding="utf-8")
        if BASE_PATH:
            html = html.replace(
                "<script>",
                f'<script>window.CCE_BASE = "{BASE_PATH}";',
                1,
            )
        return HTMLResponse(html)

    @app.get("/ui", response_class=HTMLResponse)
    async def console() -> HTMLResponse:
        """The operator console. Data calls still need the admin token."""
        return _render_console_html()

    # -- health ------------------------------------------------------------

    @app.get("/")
    async def index(request: Request) -> Response:
        """Landing page: the console for a browser, a small index for tooling."""
        if "text/html" in request.headers.get("accept", ""):
            return _render_console_html()
        return JSONResponse(
            {
                "service": "claude-cluster-engine",
                "version": app.version,
                "console": "/ui",
                "docs": "/cce-docs",
                "health": "/healthz",
                "ready": "/readyz",
            }
        )

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        return {"ok": True, "time": _now_iso()}

    @app.get("/readyz")
    async def readyz() -> JSONResponse:
        problems = []
        if not os.environ.get(ADMIN_TOKEN_ENV):
            problems.append("CCE_ADMIN_TOKEN unset")
        if not os.environ.get("CCE_MASTER_KEY"):
            problems.append("CCE_MASTER_KEY unset")
        if not TUNNEL_HOST:
            problems.append("CCE_TUNNEL_HOST unset")
        if not os.environ.get("CCE_TUNNEL_SECRETS"):
            problems.append("CCE_TUNNEL_SECRETS unset")
        if state.singbox.available is False:
            problems.append("sing-box binary missing")
        elif not state.singbox.running:
            problems.append("sing-box not running")
        return JSONResponse({"ok": not problems, "problems": problems}, status_code=200 if not problems else 503)

    # -- admin -------------------------------------------------------------

    admin = Depends(require_admin)

    @app.get("/admin/status", dependencies=[admin])
    async def console_status() -> dict[str, Any]:
        """One call behind the console's status header.

        Everything the operator must see before touching anything: readiness,
        whether the scheduler is alive, what it is doing, and how much card
        ammunition is left. Keeping it in one response stops the header from
        firing five requests and disagreeing with itself.
        """
        problems = []
        if not os.environ.get("CCE_MASTER_KEY"):
            problems.append("CCE_MASTER_KEY unset")
        if not TUNNEL_HOST:
            problems.append("CCE_TUNNEL_HOST unset")
        if not os.environ.get("CCE_TUNNEL_SECRETS"):
            problems.append("CCE_TUNNEL_SECRETS unset")
        if state.singbox.available is False:
            problems.append("sing-box 二进制缺失")
        elif not state.singbox.running:
            problems.append("sing-box 未运行")

        cards = await card_pool.list_cards(state.db)
        running = await state.db.fetch_one(
            "SELECT profile_id, email, stage FROM account_jobs"
            " WHERE stage IN ('registering', 'subscribing', 'registered') LIMIT 1"
        )
        queued = await state.db.fetch_one(
            "SELECT count(*) AS n FROM account_jobs WHERE stage = 'queued'"
        )
        counts = await state.db.fetch_all(
            "SELECT stage, count(*) AS n FROM account_jobs GROUP BY stage"
        )
        pool_summary = await pipeline.pool_inventory_summary(state.db)
        nodes_info = await nextgen.list_edge_nodes(state.db)
        fo_row = await state.db.fetch_one("SELECT count(*) AS n FROM seat_failovers")
        return {
            "ready": not problems,
            "problems": problems,
            "worker": {
                "enabled": state.worker is not None and not state.worker.done(),
                "interval": WORKER_INTERVAL,
                "busy": running is not None,
                "running_profile": running["profile_id"] if running else "",
                "running_email": running["email"] if running else "",
                "running_stage": running["stage"] if running else "",
                "queued": int(queued["n"]) if queued else 0,
            },
            "cards": cards["summary"],
            "vcc_issuer": cards.get("issuer"),
            "pool": pool_summary,
            "stages": {row["stage"]: int(row["n"]) for row in counts},
            "clients": sorted(_client_files().keys()),
            "telemetry": nextgen.telemetry.snapshot(),
            "nodes": nodes_info["summary"],
            "failovers_total": int(fo_row["n"]) if fo_row else 0,
        }

    @app.get("/admin/client", dependencies=[admin])
    async def list_clients() -> dict[str, Any]:
        return {"files": list(_client_files())}

    @app.get("/admin/bundle/{profile_id}", dependencies=[admin])
    async def download_bundle(
        request: Request,
        profile_id: str,
        os_name: str = "windows",
        card_key: str | None = None,
    ) -> Response:
        """One-click handover: a zip that runs by double-clicking.

        Ships the launcher, the gateway CA and a `cce.json` carrying this
        profile's credentials, so the customer needs no terminal and no flags.
        When `card_key` is provided, reuses that existing active key instead of
        minting a new one.
        """
        if await state.db.get_profile(profile_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")

        binary_name = {
            "windows": "claude-box-windows-x64.exe",
            "linux": "claude-box",
            "darwin-arm64": "claude-box-darwin-arm64",
            "darwin-x64": "claude-box-darwin-x64",
        }.get(os_name, "claude-box-windows-x64.exe")
        binary = _client_files().get(binary_name)
        if binary is None:
            raise HTTPException(status.HTTP_409_CONFLICT, f"no {os_name} client published yet")
        ca = _client_files().get("tls.crt")
        if ca is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "gateway CA not published yet")

        if card_key:
            existing = await state.db.get_delivery_key(card_key)
            if (
                existing is None
                or existing["profile_id"] != profile_id
                or not existing.get("is_active")
                or str(existing.get("expires_at") or "") <= _now_iso()
            ):
                raise HTTPException(status.HTTP_404_NOT_FOUND, "指定的交付密钥无效或已过期")
            use_key = str(existing["card_key"])
            tunnel_secret = str(existing["tunnel_secret"])
            expires = str(existing["expires_at"])
        else:
            use_key = new_card_key()
            tunnel_secret = new_token(18)
            expires = (_now() + timedelta(days=30)).isoformat()
            await state.db.insert_delivery_key(
                {
                    "card_key": use_key,
                    "profile_id": profile_id,
                    "plan_tier": "pro",
                    "tunnel_secret": tunnel_secret,
                    "expires_at": expires,
                }
            )
            await _export_secrets()

        bundle_bytes = _pack_bundle_zip(
            card_key=use_key,
            tunnel_secret=tunnel_secret,
            host=request_base(request).rstrip("/"),
            expires=expires,
            os_name=os_name,
            binary_name=binary_name,
            binary_bytes=binary.read_bytes(),
            ca_bytes=ca.read_bytes(),
        )
        return Response(
            content=bundle_bytes,
            media_type="application/zip",
            headers={"content-disposition": f'attachment; filename="{profile_id}-{os_name}.zip"'},
        )

    @app.get("/launcher/bundle")
    async def launcher_download_bundle(
        request: Request,
        row: Annotated[dict[str, Any], Depends(_launcher_key)],
        os_name: str = "windows",
    ) -> Response:
        """Customer-authenticated one-click bundle download reusing the existing key."""
        binary_name = {
            "windows": "claude-box-windows-x64.exe",
            "linux": "claude-box",
            "darwin-arm64": "claude-box-darwin-arm64",
            "darwin-x64": "claude-box-darwin-x64",
        }.get(os_name, "claude-box-windows-x64.exe")
        binary = _client_files().get(binary_name)
        if binary is None:
            raise HTTPException(status.HTTP_409_CONFLICT, f"no {os_name} client published yet")
        ca = _client_files().get("tls.crt")
        if ca is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "gateway CA not published yet")

        bundle_bytes = _pack_bundle_zip(
            card_key=str(row["card_key"]),
            tunnel_secret=str(row["tunnel_secret"]),
            host=request_base(request).rstrip("/"),
            expires=str(row["expires_at"]),
            os_name=os_name,
            binary_name=binary_name,
            binary_bytes=binary.read_bytes(),
            ca_bytes=ca.read_bytes(),
        )
        return Response(
            content=bundle_bytes,
            media_type="application/zip",
            headers={"content-disposition": f'attachment; filename="{row["profile_id"]}-{os_name}.zip"'},
        )

    @app.get("/admin/client/{name}", dependencies=[admin])
    async def download_client(name: str) -> FileResponse:
        """Serve a launcher binary and the gateway CA from the state directory."""
        safe = Path(name).name
        if safe not in _client_files():
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"no such file: {safe}")
        return FileResponse(_client_files()[safe], filename=safe)

    @app.get("/launcher/client/{name}")
    async def launcher_download_client(
        name: str,
        _row: Annotated[dict[str, Any], Depends(_launcher_key)],
    ) -> FileResponse:
        """Customer-authenticated client & CA download (never requires admin token)."""
        safe = Path(name).name
        if safe not in _client_files():
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"no such file: {safe}")
        return FileResponse(_client_files()[safe], filename=safe)

    @app.post("/admin/batches", dependencies=[admin], status_code=201)
    async def create_batch(body: BatchCreate) -> dict[str, Any]:
        await state.db.create_batch(body.batch_id, body.bin_prefix, body.billing_country.upper(), body.max_accounts)
        return {"batch": await state.db.get_batch(body.batch_id)}

    @app.post("/admin/profiles", dependencies=[admin], status_code=201)
    async def create_profile(body: ProfileCreate) -> dict[str, Any]:
        try:
            norm_prov = providers.normalize_provider(body.provider)
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
        record = await state.profiles.create_profile(
            profile_id=body.profile_id,
            local_proxy_port=body.local_proxy_port,
            upstream_proxy_url=body.upstream_proxy_url,
            expected_ip=body.expected_ip,
            os_type=body.os_type,
            batch_id=body.batch_id,
            provider=norm_prov,
        )
        state.singbox.register(record["profile_id"], record["local_proxy_port"], body.upstream_proxy_url)
        await state.singbox.reload()
        return _public_profile(record)

    @app.get("/admin/profiles", dependencies=[admin])
    async def list_profiles(
        status_filter: str | None = None,
        provider: str | None = None,
    ) -> dict[str, Any]:
        norm_prov = None
        if provider:
            try:
                norm_prov = providers.normalize_provider(provider)
            except ValueError as exc:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
        rows = await state.db.list_profiles(status_filter, provider=norm_prov)
        # The account pipeline annotates each row so one list is enough: the
        # console must not show the same account twice under two statuses.
        jobs = {job["profile_id"]: job for job in await pipeline.list_jobs(state.db)}
        active_keys = await state.db.active_delivery_keys_by_profile(_now_iso())
        items = []
        for row in rows:
            item = _public_profile(row)
            job = jobs.get(row["profile_id"])
            active = active_keys.get(row["profile_id"])
            item["active_key"] = active["card_key"] if active else None
            item["active_key_expires_at"] = active["expires_at"] if active else None
            item["job_stage"] = job["stage"] if job else None
            item["email"] = job["email"] if job else ""
            item["human_note"] = job["human_note"] if job else ""
            item["last_error"] = job["last_error"] if job else ""
            item["attempts"] = job["attempts"] if job else 0
            item["plan"] = job["plan"] if job else ""
            item["warmup_days"] = job["warmup_days"] if job else 0
            item["warmup_completed"] = job["warmup_completed"] if job else 0
            item["next_action_at"] = job["next_action_at"] if job else None
            # The console's fix-proxy form needs the current value to prefill.
            item["proxy_url"] = row.get("upstream_proxy_url", "")
            items.append(item)
        return {"profiles": items}

    @app.get("/admin/profiles/{profile_id}", dependencies=[admin])
    async def get_profile(profile_id: str) -> dict[str, Any]:
        row = await state.db.get_profile(profile_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
        return _public_profile(row)

    @app.delete("/admin/profiles/{profile_id}", dependencies=[admin])
    async def delete_profile(profile_id: str, force: bool = False) -> dict[str, Any]:
        """Remove a test or retired profile cleanly."""
        row = await state.db.get_profile(profile_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "账号不存在")
        if not force:
            if row["status"] == "BUSY":
                raise HTTPException(status.HTTP_409_CONFLICT, "该账号正在使用中，请先释放后再删除")
            active_keys = await state.db.active_delivery_keys_by_profile(_now_iso())
            if profile_id in active_keys:
                raise HTTPException(status.HTTP_409_CONFLICT, "该账号仍有生效中的客户密钥，请先撤销密钥后再删除")
        await state.db.execute("DELETE FROM delivery_keys WHERE profile_id = ?", (profile_id,))
        await state.db.execute("DELETE FROM account_jobs WHERE profile_id = ?", (profile_id,))
        await state.db.execute("DELETE FROM profiles WHERE profile_id = ?", (profile_id,))
        state.singbox.unregister(int(row["local_proxy_port"]))
        if state.singbox.available:
            try:
                await state.singbox.reload()
            except SingBoxError:
                pass
        await _export_secrets()
        return {"deleted": profile_id}

    @app.patch("/admin/profiles/{profile_id}/proxy", dependencies=[admin])
    async def set_profile_proxy(profile_id: str, body: JobProxy) -> dict[str, Any]:
        """Fix the proxy of a profile that has no pipeline job (legacy rows)."""
        profile = await state.db.get_profile(profile_id)
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
        prof_provider = providers.normalize_provider(profile.get("provider") or "claude")
        if prof_provider != "claude" and body.plan_tier != "env_only":
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"profile {body.profile_id} belongs to provider {prof_provider!r}; Claude launcher keys only apply to claude profiles (use push-to-relay for {prof_provider})",
            )
        await state.db.execute(
            "UPDATE profiles SET upstream_proxy_url = ?, expected_ip = ? WHERE profile_id = ?",
            (body.upstream_proxy_url, body.expected_ip.strip(), profile_id),
        )
        state.singbox.register(profile_id, profile["local_proxy_port"], body.upstream_proxy_url)
        if state.singbox.available:
            try:
                await state.singbox.reload()
            except SingBoxError:
                pass
        if profile["status"] in {"PROXY_DEAD", "AUTH_EXPIRED", "COOLDOWN"}:
            await state.db.set_status(profile_id, "IDLE")
        return {"ok": True}

    @app.post("/admin/profiles/{profile_id}/status", dependencies=[admin])
    async def set_profile_status(profile_id: str, body: StatusReport) -> dict[str, Any]:
        """Operator override. Bypasses the transition table."""
        if await state.db.get_profile(profile_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
        until = None
        if body.status == "COOLDOWN":
            span = body.cooldown_seconds
            until = cooldown_until(COOLDOWN if span is None else timedelta(seconds=span))
        await mark_status(state.db, profile_id, body.status, until=until, force=True)
        await _export_secrets()
        return {"profile_id": profile_id, "status": body.status, "cooldown_until": until}

    @app.post("/admin/profiles/{profile_id}/release", dependencies=[admin])
    async def release_profile(profile_id: str) -> dict[str, Any]:
        """Free a row by hand: a stale BUSY after a killed launcher, a cooldown."""
        if await state.db.get_profile(profile_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
        await mark_status(state.db, profile_id, "IDLE", force=True)
        await _export_secrets()
        return {"profile_id": profile_id, "status": "IDLE"}

    @app.post("/admin/profiles/{profile_id}/preflight", dependencies=[admin])
    async def preflight(profile_id: str) -> dict[str, Any]:
        geo = await state.inspector.verify_and_inspect(profile_id)
        return {"profile_id": profile_id, "ok": True, "geo": geo.to_json()}

    @app.post("/admin/profiles/{profile_id}/proxy-check", dependencies=[admin])
    async def proxy_check(profile_id: str, body: JobProxy | None = None) -> dict[str, Any]:
        """Check the proxy without launching a browser, so a parked row works too.

        `stealth-check` needs a browser, and the pool only hands out IDLE rows --
        which is exactly the state a PROXY_DEAD profile is not in. This is the
        button that still answers "is this proxy any good?" when things are
        broken. Passing a body lets the operator test a candidate URL *before*
        saving it.
        """
        profile = await state.db.get_profile(profile_id)
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
        prof_provider = providers.normalize_provider(profile.get("provider") or "claude")
        if prof_provider != "claude" and body.plan_tier != "env_only":
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"profile {body.profile_id} belongs to provider {prof_provider!r}; Claude launcher keys only apply to claude profiles (use push-to-relay for {prof_provider})",
            )
        url = body.upstream_proxy_url if body else profile["upstream_proxy_url"]
        # Only enforce the stored IP when testing the stored URL; a pasted
        # candidate is expected to differ.
        return await state.inspector.diagnose(url, None if body else profile["expected_ip"])

    @app.post("/admin/proxy-check", dependencies=[admin])
    async def check_candidate_proxy(body: ProxyProbe) -> dict[str, Any]:
        """Grade an arbitrary proxy before it is imported or saved."""
        return await state.inspector.diagnose(body.upstream_proxy_url, body.expected_ip or None)

    @app.post("/admin/profiles/{profile_id}/stealth-check", dependencies=[admin])
    async def stealth_check(profile_id: str) -> dict[str, Any]:
        return await state.pool.verify_stealth(profile_id)

    @app.post("/admin/profiles/{profile_id}/sync-credentials", dependencies=[admin])
    async def sync_credentials(profile_id: str) -> dict[str, Any]:
        prof = await state.db.get_profile(profile_id)
        if prof is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
        job = await state.db.fetch_one("SELECT email FROM account_jobs WHERE profile_id = ?", (profile_id,))
        email = str(job["email"]) if job and job.get("email") else ""
        prov = providers.normalize_provider(prof.get("provider") or "claude")
        driver = providers.get_driver(prov)
        cap = await driver.capture_credentials(state.db, state.pool, profile_id, email=email)
        refreshed = await state.db.get_profile(profile_id)
        blob_len = len(refreshed.get("oauth_tokens_enc") or refreshed.get("claude_credentials_enc") or b"") if refreshed else 0
        return {
            "profile_id": profile_id,
            "provider": prov,
            "ok": cap.ok,
            "message": cap.message,
            "bytes": blob_len,
        }

    @app.post("/admin/profiles/{profile_id}/push-to-relay", dependencies=[admin])
    async def push_profile_to_relay_route(
        profile_id: str,
        body: RelayPushBody | None = None,
    ) -> dict[str, Any]:
        cfg = body or RelayPushBody()
        try:
            return await relay_bridge.push_profile_to_relay(
                state.db,
                profile_id,
                group_slug=cfg.group_slug,
                activate=cfg.activate,
                allow_datacenter_proxy=cfg.allow_datacenter_proxy,
                max_concurrency=cfg.max_concurrency,
                sticky_ttl_seconds=cfg.sticky_ttl_seconds,
            )
        except relay_bridge.RelayBridgeError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    @app.post("/admin/relay/push-ready", dependencies=[admin])
    async def push_ready_to_relay_route(body: RelayBatchPushBody | None = None) -> dict[str, Any]:
        cfg = body or RelayBatchPushBody()
        try:
            return await relay_bridge.push_all_ready_to_relay(
                state.db,
                provider=cfg.provider,
                group_slug=cfg.group_slug,
                activate=cfg.activate,
            )
        except (ValueError, relay_bridge.RelayBridgeError) as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    @app.post("/admin/profiles/{profile_id}/import-credentials", dependencies=[admin])
    async def import_credentials(profile_id: str, body: ImportCredentials) -> dict[str, Any]:
        """Seal an existing `.claude` dir (ops path when OAuth cannot be driven)."""
        if await state.db.get_profile(profile_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
        blob = await state.pool.import_claude_credentials(profile_id, Path(body.path))
        return {"profile_id": profile_id, "bytes": len(blob)}

    # -- account pipeline ---------------------------------------------------

    @app.get("/admin/jobs", dependencies=[admin])
    async def list_jobs() -> dict[str, Any]:
        return {"jobs": await pipeline.list_jobs(state.db)}

    @app.post("/admin/jobs/import", dependencies=[admin], status_code=201)
    async def import_jobs(body: AccountImport) -> dict[str, Any]:
        try:
            norm_prov = providers.normalize_provider(body.provider)
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
        rows, errors = pipeline.parse_import(
            body.text,
            default_proxy_template=body.proxy_template,
            default_provider=norm_prov,
        )
        created: list[str] = []
        failed = list(errors)
        for row in rows:
            if body.plan:
                row.plan = body.plan
            if not row.ip:
                # The row carried a proxy but no IP. Probing here keeps the
                # wizard to two columns instead of making the operator look up
                # a value the proxy already knows.
                probe = await state.inspector.diagnose(row.proxy_url)
                if not probe.get("ip"):
                    failed.append(f"{row.email}：识别不到出口 IP（{probe.get('detail', '')}）")
                    continue
                row.ip = probe["ip"]
            try:
                job = await pipeline.create_job(
                    state.db, state.profiles, row, warmup_days=body.warmup_days
                )
                created.append(job["profile_id"])
            except pipeline.PipelineError as exc:
                failed.append(f"{row.email}：{exc}")
        # New routes must be live in sing-box before any browser can use them.
        for profile_id in created:
            profile = await state.db.get_profile(profile_id)
            if profile is not None:
                state.singbox.register(
                    profile_id, profile["local_proxy_port"], profile["upstream_proxy_url"]
                )
        if created and state.singbox.available:
            try:
                await state.singbox.reload()
            except SingBoxError:
                pass
        if created and WORKER_INTERVAL > 0:
            # Do not make the operator wait up to a full tick for the import to
            # start moving.
            asyncio.create_task(pipeline.run_pending(state.db, state.pool, limit=1, concurrency=1))
        return {"created": len(created), "profile_ids": created, "failed": failed}

    @app.post("/admin/jobs/run", dependencies=[admin])
    async def run_jobs(body: JobRun) -> dict[str, Any]:
        result = await pipeline.run_pending(
            state.db, state.pool, limit=body.limit, concurrency=body.concurrency
        )
        return {**result, "jobs": await pipeline.list_jobs(state.db)}

    @app.post("/admin/jobs/{profile_id}/run", dependencies=[admin])
    async def run_one_job(profile_id: str) -> dict[str, Any]:
        try:
            job = await pipeline.run_job(state.db, state.pool, profile_id)
        except pipeline.PipelineError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        return {"job": job}

    @app.post("/admin/jobs/{profile_id}/fast-track", dependencies=[admin])
    async def fast_track_job(profile_id: str) -> dict[str, Any]:
        """Graduate an account from the warm-up pool immediately and upgrade it to Pro."""
        try:
            job = await pipeline.run_job(state.db, state.pool, profile_id, fast_track=True)
        except pipeline.PipelineError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        return {"job": job}

    @app.post("/admin/jobs/promote", dependencies=[admin])
    async def promote_mature_jobs(body: PoolPromote) -> dict[str, Any]:
        """Promote one or more mature free accounts from the warm-up pool into Pro.

        Called automatically by the storefront when a paid order arrives and the
        hot-standby Pro shelf is empty (`wait=False`), or by an operator/test.
        """
        promoted: list[str] = []
        for _ in range(body.count):
            pid = await pipeline.next_mature_free_profile_id(state.db)
            if not pid or pid in promoted:
                break
            promoted.append(pid)
            if body.wait:
                await pipeline.run_job(state.db, state.pool, pid, fast_track=True)
            else:
                asyncio.create_task(pipeline.run_job(state.db, state.pool, pid, fast_track=True))
        return {"promoted": promoted, "count": len(promoted)}

    @app.post("/admin/pool/hot-standby", dependencies=[admin])
    async def configure_hot_standby(body: HotStandbyConfig) -> dict[str, Any]:
        """Set how many ready Pro accounts to keep pre-activated on the shelf (0 = pure JIT)."""
        target = warmup.set_hot_standby_target(body.target)
        summary = await pipeline.pool_inventory_summary(state.db)
        if summary["hot_standby_deficit"] > 0 and WORKER_INTERVAL > 0:
            asyncio.create_task(pipeline.run_pending(state.db, state.pool, limit=1, concurrency=1))
        return {"hot_standby_target": target, "pool": summary}

    @app.patch("/admin/jobs/{profile_id}/proxy", dependencies=[admin])
    async def set_job_proxy(profile_id: str, body: JobProxy) -> dict[str, Any]:
        profile = await state.db.get_profile(profile_id)
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
        prof_provider = providers.normalize_provider(profile.get("provider") or "claude")
        if prof_provider != "claude" and body.plan_tier != "env_only":
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"profile {body.profile_id} belongs to provider {prof_provider!r}; Claude launcher keys only apply to claude profiles (use push-to-relay for {prof_provider})",
            )
        await state.db.execute(
            "UPDATE profiles SET upstream_proxy_url = ?, expected_ip = ? WHERE profile_id = ?",
            (body.upstream_proxy_url, body.expected_ip.strip(), profile_id),
        )
        state.singbox.register(profile_id, profile["local_proxy_port"], body.upstream_proxy_url)
        if state.singbox.available:
            try:
                await state.singbox.reload()
            except SingBoxError:
                pass
        # A parked profile may sit in AUTH_EXPIRED/PROXY_DEAD, and claim_session
        # only takes IDLE, so it must be freed before it can resume.
        await state.db.set_status(profile_id, "IDLE")
        await state.db.execute(
            "UPDATE account_jobs SET stage = 'queued', last_error = '', human_note = '',"
            " updated_at = CURRENT_TIMESTAMP WHERE profile_id = ?",
            (profile_id,),
        )
        return {"ok": True}

    @app.patch("/admin/jobs/{profile_id}/mail", dependencies=[admin])
    async def set_job_mail(profile_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """Replace the Gmail app password after a typo, then requeue."""
        job = await state.db.fetch_one("SELECT * FROM account_jobs WHERE profile_id = ?", (profile_id,))
        if job is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found")
        password = str(body.get("app_password") or "").replace(" ", "")
        if len(password) < 12:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "应用专用密码应为 16 位")
        from core.crypto import encrypt_blob

        await state.db.execute(
            "UPDATE account_jobs SET gmail_app_password_enc = ?, stage = 'queued',"
            " last_error = '', human_note = '', attempts = 0, updated_at = CURRENT_TIMESTAMP"
            " WHERE profile_id = ?",
            (encrypt_blob(password.encode(), associated=profile_id.encode()), profile_id),
        )
        await state.db.set_status(profile_id, "IDLE")
        if WORKER_INTERVAL > 0:
            asyncio.create_task(pipeline.run_pending(state.db, state.pool, limit=1, concurrency=1))
        return {"ok": True}

    @app.post("/admin/jobs/{profile_id}/skip", dependencies=[admin])
    async def skip_job(profile_id: str) -> dict[str, Any]:
        """Retire a job the operator has dealt with outside the pipeline."""
        row = await state.db.fetch_one("SELECT * FROM account_jobs WHERE profile_id = ?", (profile_id,))
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found")
        await state.db.execute(
            "UPDATE account_jobs SET stage = 'ready', last_error = '', updated_at = CURRENT_TIMESTAMP"
            " WHERE profile_id = ?",
            (profile_id,),
        )
        return {"job": {"profile_id": profile_id, "stage": "ready"}}

    @app.get("/admin/mail/check", dependencies=[admin])
    async def mail_check(email: str, app_password: str) -> dict[str, Any]:
        return await pipeline.check_mailbox(email, app_password)

    @app.get("/admin/mail/app-password-hint", dependencies=[admin])
    async def mail_hint() -> dict[str, Any]:
        return {
            "host": "imap.gmail.com",
            "note": "Gmail 需开启两步验证后生成 16 位应用专用密码；账号密码不能用于 IMAP",
        }

    # -- subscription cards -------------------------------------------------

    @app.get("/admin/cards", dependencies=[admin])
    async def list_cards() -> dict[str, Any]:
        return await card_pool.list_cards(state.db)

    @app.post("/admin/cards", dependencies=[admin], status_code=201)
    async def add_cards(body: CardIssue) -> dict[str, Any]:
        created = 0
        failed: list[str] = []
        for index, item in enumerate(body.items, start=1):
            try:
                await card_pool.issue_card(
                    state.db,
                    pan=str(item.get("pan") or item.get("card_number") or ""),
                    cvv=str(item.get("cvv") or ""),
                    exp_month=str(item.get("exp_month") or item.get("month") or ""),
                    exp_year=str(item.get("exp_year") or item.get("year") or ""),
                    billing_zip=str(item.get("billing_zip") or item.get("zip") or ""),
                    holder=str(item.get("holder") or ""),
                    balance_usd=float(item.get("balance") or 0),
                )
                created += 1
            except (card_pool.CardError, ValueError) as exc:
                failed.append(f"第 {index} 张：{exc}")
        return {"created": created, "failed": failed}

    @app.post("/admin/cards/mint", dependencies=[admin], status_code=201)
    async def mint_cards(body: CardMint) -> dict[str, Any]:
        try:
            minted = await card_pool.mint_cards_to_pool(
                state.db,
                count=body.count,
                amount_usd=body.amount_usd,
                billing_zip=body.billing_zip,
            )
        except card_pool.CardError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        return {"created": len(minted), "items": minted}

    @app.post("/admin/cards/{card_id}/reset", dependencies=[admin])
    async def reset_card(card_id: int) -> dict[str, Any]:
        try:
            card = await card_pool.reset_card(state.db, card_id)
        except card_pool.CardError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        return {"card": card}

    @app.delete("/admin/cards/{card_id}", dependencies=[admin])
    async def delete_card(card_id: int) -> dict[str, Any]:
        try:
            await card_pool.delete_card(state.db, card_id)
        except card_pool.CardError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        return {"deleted": card_id}

    @app.get("/admin/singbox", dependencies=[admin])
    async def singbox_state() -> dict[str, Any]:
        return {"available": state.singbox.available, "running": state.singbox.running, "config": state.singbox.render()}

    @app.post("/admin/singbox/reload", dependencies=[admin])
    async def singbox_reload() -> dict[str, Any]:
        return await state.singbox.reload()

    @app.post("/admin/keys", dependencies=[admin], status_code=201)
    async def issue_key(body: KeyIssue) -> dict[str, Any]:
        if body.plan_tier not in PLAN_TIERS:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "unknown plan tier")
        profile = await state.db.get_profile(body.profile_id)
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
        prof_provider = providers.normalize_provider(profile.get("provider") or "claude")
        if prof_provider != "claude" and body.plan_tier != "env_only":
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"profile {body.profile_id} belongs to provider {prof_provider!r}; Claude launcher keys only apply to claude profiles (use push-to-relay for {prof_provider})",
            )
        card_key = new_card_key()
        tunnel_secret = new_token(18)
        record = {
            "card_key": card_key,
            "profile_id": body.profile_id,
            "plan_tier": body.plan_tier,
            "tunnel_secret": tunnel_secret,
            "expires_at": (_now() + timedelta(days=body.valid_days)).isoformat(),
        }
        await state.db.insert_delivery_key(record)
        await _export_secrets()
        return {"card_key": card_key, "tunnel_secret": tunnel_secret, "expires_at": record["expires_at"]}

    @app.get("/admin/keys/{profile_id}", dependencies=[admin])
    async def list_keys(profile_id: str) -> dict[str, Any]:
        return {"keys": await state.db.list_delivery_keys(profile_id)}

    @app.delete("/admin/keys/{card_key}", dependencies=[admin])
    async def revoke_key(card_key: str) -> dict[str, Any]:
        nextgen.revoke_key_instantly(card_key)
        await state.db.revoke_delivery_key(card_key)
        await _export_secrets()
        return {"revoked": card_key}

    @app.post("/admin/keys/{card_key}/revoke", dependencies=[admin])
    async def revoke_key_post(card_key: str) -> dict[str, Any]:
        nextgen.revoke_key_instantly(card_key)
        await state.db.revoke_delivery_key(card_key)
        await _export_secrets()
        return {"revoked": card_key}

    @app.post("/admin/keys/{card_key}/failover", dependencies=[admin])
    async def failover_key(card_key: str, body: FailoverRequest | None = None) -> dict[str, Any]:
        """Hot-swap a logical customer key to a healthy standby physical profile."""
        req = body or FailoverRequest()
        try:
            event = await nextgen.failover_delivery_key(
                state.db,
                card_key,
                reason=req.reason,
                target_profile_id=req.target_profile_id,
            )
        except nextgen.NextGenError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        await _export_secrets()
        return event

    # -- next-gen telemetry, sticky egress & edge node federation ----------

    @app.get("/admin/telemetry", dependencies=[admin])
    async def admin_telemetry(window_seconds: int = 3600) -> dict[str, Any]:
        return {
            "telemetry": nextgen.telemetry.snapshot(window_seconds=max(60, min(window_seconds, 86400))),
            "recent_failovers": await nextgen.list_recent_failovers(state.db, limit=20),
        }

    @app.get("/admin/egress/{profile_id}", dependencies=[admin])
    async def get_egress_matrix(profile_id: str) -> dict[str, Any]:
        profile = await state.db.get_profile(profile_id)
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
        prof_provider = providers.normalize_provider(profile.get("provider") or "claude")
        if prof_provider != "claude" and body.plan_tier != "env_only":
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"profile {body.profile_id} belongs to provider {prof_provider!r}; Claude launcher keys only apply to claude profiles (use push-to-relay for {prof_provider})",
            )
        return {
            "profile_id": profile_id,
            "primary_proxy_url": profile["upstream_proxy_url"],
            "primary_expected_ip": profile["expected_ip"],
            "backups": await nextgen.list_egress_backups(state.db, profile_id),
        }

    @app.post("/admin/egress/{profile_id}/backup", dependencies=[admin], status_code=201)
    async def add_egress_backup(profile_id: str, body: EgressBackupCreate) -> dict[str, Any]:
        try:
            backup = await nextgen.add_egress_backup(
                state.db,
                profile_id=profile_id,
                proxy_url=body.proxy_url,
                expected_ip=body.expected_ip,
                region=body.region,
                rtt_ms=body.rtt_ms,
            )
        except nextgen.NextGenError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        return {"backup": backup}

    @app.post("/admin/egress/{profile_id}/probe", dependencies=[admin])
    async def report_egress_probe(profile_id: str, body: EgressProbeReport) -> dict[str, Any]:
        try:
            result = await nextgen.record_egress_probe(
                state.db,
                profile_id=profile_id,
                ok=body.ok,
                rtt_ms=body.rtt_ms,
                failure_threshold=body.failure_threshold,
                preferred_region=body.preferred_region,
            )
        except nextgen.NextGenError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        if result.get("promoted"):
            profile = await state.db.get_profile(profile_id)
            if profile is not None:
                state.singbox.register(
                    profile_id, profile["local_proxy_port"], str(result["new_proxy_url"])
                )
                if state.singbox.available:
                    try:
                        await state.singbox.reload()
                    except SingBoxError:
                        pass
        return result

    @app.get("/admin/nodes", dependencies=[admin])
    async def list_nodes(stale_after_seconds: int = 120) -> dict[str, Any]:
        return await nextgen.list_edge_nodes(state.db, stale_after_seconds=stale_after_seconds)

    @app.post("/admin/nodes/register", dependencies=[admin], status_code=201)
    async def register_node(body: EdgeNodeRegister) -> dict[str, Any]:
        node = await nextgen.register_edge_node(
            state.db,
            node_id=body.node_id,
            region=body.region,
            endpoint=body.endpoint,
            capacity=body.capacity,
            meta=body.meta,
        )
        return {"node": node}

    @app.post("/admin/nodes/{node_id}/heartbeat", dependencies=[admin])
    async def heartbeat_node(node_id: str, body: EdgeNodeHeartbeat) -> dict[str, Any]:
        try:
            node = await nextgen.heartbeat_edge_node(
                state.db,
                node_id=node_id,
                active_profiles=body.active_profiles,
                status=body.status,
                meta=body.meta,
            )
        except nextgen.NextGenError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        return {"node": node}

    # -- public DX one-line installers & 443 WS tunnel fallback ------------

    @app.get("/install.sh", response_class=PlainTextResponse)
    async def install_sh(request: Request) -> PlainTextResponse:
        return PlainTextResponse(
            nextgen.render_install_sh(request_base(request)),
            media_type="text/x-shellscript; charset=utf-8",
        )

    @app.get("/install.ps1", response_class=PlainTextResponse)
    async def install_ps1(request: Request) -> PlainTextResponse:
        return PlainTextResponse(
            nextgen.render_install_ps1(request_base(request)),
            media_type="text/plain; charset=utf-8",
        )

    @app.post("/launcher/lease")
    async def launcher_issue_lease(
        body: LeaseRequest,
        row: Annotated[dict[str, Any], Depends(_launcher_key)],
    ) -> dict[str, Any]:
        """Exchange long-lived card_key + tunnel_secret for a 15-min 1-device ephemeral token."""
        try:
            lease = await nextgen.issue_ephemeral_lease(
                state.db,
                card_key=str(row["card_key"]),
                device_id=body.device_id,
                ttl_seconds=body.ttl_seconds,
            )
        except nextgen.LeaseError as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        return {
            **lease,
            "profile_id": row["profile_id"],
            "plan_tier": row["plan_tier"],
        }

    @app.get("/launcher/doctor")
    async def launcher_doctor(
        request: Request,
        row: Annotated[dict[str, Any], Depends(_launcher_key)],
    ) -> dict[str, Any]:
        """Structured diagnostics for `claude-box doctor`."""
        return await nextgen.run_doctor(
            state.db,
            key_row=row,
            public_base_url=request_base(request),
            tunnel_host=TUNNEL_HOST,
            tunnel_port=TUNNEL_PORT,
        )

    @app.websocket("/tunnel/ws")
    async def tunnel_websocket_fallback(websocket: WebSocket) -> None:
        """443-port HTTPS/WebSocket tunnel fallback for restricted corporate/campus networks.

        Accepts either:
          * `token` query param / `X-Ephemeral-Token` header (preferred 1-Key-1-Device lease), or
          * `Authorization: Bearer <card_key>` + `X-Tunnel-Secret` headers.
        """
        eph_token = websocket.query_params.get("token") or websocket.headers.get("x-ephemeral-token")
        device_id = websocket.query_params.get("device_id") or websocket.headers.get("x-device-id")
        card_key = ""

        if eph_token:
            try:
                claims = nextgen.verify_ephemeral_lease(eph_token, device_id=device_id)
                card_key = claims["card_key"]
            except nextgen.LeaseError as exc:
                await websocket.close(code=4403, reason=str(exc)[:120])
                return
        else:
            auth = websocket.headers.get("authorization") or ""
            secret = websocket.headers.get("x-tunnel-secret") or ""
            if not auth.lower().startswith("bearer "):
                await websocket.close(code=4401, reason="missing credentials")
                return
            card_key = auth.split(" ", 1)[1].strip()
            if nextgen.is_key_revoked(card_key):
                await websocket.close(code=4403, reason="key revoked")
                return
            row = await state.db.active_delivery_key(card_key, _now_iso())
            if row is None or not hmac.compare_digest(str(row["tunnel_secret"]), secret):
                await websocket.close(code=4403, reason="invalid credentials")
                return

        key_row = await state.db.active_delivery_key(card_key, _now_iso())
        if key_row is None:
            await websocket.close(code=4403, reason="key inactive")
            return

        await websocket.accept()
        await websocket.send_json(
            {
                "type": "ready",
                "transport": "wss-443",
                "profile_id": key_row["profile_id"],
                "local_proxy_port": key_row.get("local_proxy_port"),
                "expected_ip": key_row.get("expected_ip"),
            }
        )
        try:
            while True:
                msg = await websocket.receive_text()
                if nextgen.is_key_revoked(card_key):
                    await websocket.close(code=4403, reason="key revoked")
                    return
                allowed, retry_after = nextgen.fair_use_limiter.consume(card_key)
                if not allowed:
                    nextgen.telemetry.record(card_key=card_key, latency_ms=0.0, bytes_in=len(msg), status_code=429)
                    await websocket.send_json({"type": "rate_limited", "retry_after": retry_after})
                    continue
                nextgen.telemetry.record(card_key=card_key, latency_ms=1.0, bytes_in=len(msg), bytes_out=32, status_code=200)
                if msg.strip().lower() == "ping":
                    await websocket.send_json({"type": "pong", "time": _now_iso()})
                else:
                    await websocket.send_json({"type": "ack", "bytes": len(msg)})
        except WebSocketDisconnect:
            return

    @app.post("/admin/tunnel-secrets", dependencies=[admin])
    async def export_secrets() -> dict[str, Any]:
        """Rewrite the gateway's secret file; called after issue/revoke."""
        return await _export_secrets(force=True)

    # -- launcher ----------------------------------------------------------

    @app.post("/launcher/session")
    async def launcher_session(row: Annotated[dict[str, Any], Depends(_launcher_key)]) -> dict[str, Any]:
        """Everything the launcher needs, minus the credential blob itself."""
        session_id = new_token(24)
        if not await state.db.claim_session(row["profile_id"], session_id):
            raise HTTPException(status.HTTP_409_CONFLICT, f"profile is {row['profile_status']}")
        return {
            "session_id": session_id,
            "profile_id": row["profile_id"],
            "plan_tier": row["plan_tier"],
            "os_type": row["os_type"],
            "expected_ip": row["expected_ip"],
            # The gateway routes through this port so traffic leaves from the
            # profile's residential IP instead of the control plane's own.
            "local_proxy_port": row.get("local_proxy_port"),
            "noise_seed": row["noise_seed"],
            "fingerprint": _json_or_none(row.get("fingerprint_json")),
            "geo": _json_or_none(row.get("geo_json")),
            "tunnel": {"host": TUNNEL_HOST, "port": TUNNEL_PORT},
            "expires_at": row["expires_at"],
            "has_credentials": _has_real_credentials(row.get("claude_credentials_enc")),
        }

    @app.get("/launcher/credentials")
    async def launcher_credentials(row: Annotated[dict[str, Any], Depends(_launcher_key)]) -> Response:
        stored = await state.db.get_profile(row["profile_id"])
        blob = stored.get("claude_credentials_enc") if stored else None
        if not blob:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no credentials synced for this profile")
        tar_gz = decrypt_blob(bytes(blob), associated=row["profile_id"].encode())
        return Response(
            content=tar_gz,
            media_type="application/gzip",
            headers={
                "content-disposition": f'attachment; filename="{row["profile_id"]}.tar.gz"',
                "x-profile-id": row["profile_id"],
            },
        )

    @app.post("/launcher/heartbeat")
    async def launcher_heartbeat(
        row: Annotated[dict[str, Any], Depends(_launcher_key)],
        x_observed_ip: Annotated[str | None, Header()] = None,
    ) -> dict[str, Any]:
        # The lease is what keeps the reclaim sweep off this row.
        await state.db.touch_heartbeat(row["profile_id"], row["active_session_id"])
        drift = bool(x_observed_ip) and x_observed_ip != row["expected_ip"]
        if drift:
            await state.db.finish_session(row["profile_id"], row["active_session_id"], "PROXY_DEAD")
            await _export_secrets()
        return {"ok": True, "ip_drift": drift, "expected_ip": row["expected_ip"]}

    @app.post("/launcher/status")
    async def launcher_status(
        body: StatusReport,
        row: Annotated[dict[str, Any], Depends(_launcher_key)],
    ) -> dict[str, Any]:
        """Take the launcher's word about how the session ended.

        The gateway is a blind TLS splice, so an expired token or a usage limit
        is invisible to it -- and to this server. The launcher is the only party
        that can see the CLI's exit, so it reports, and the state machine decides
        whether the claim is legal. `IDLE` means "ran fine".
        """
        profile_id = row["profile_id"]
        until = None
        if body.status == "COOLDOWN":
            span = body.cooldown_seconds
            until = cooldown_until(
                COOLDOWN if span is None else timedelta(seconds=span)
            )
        if body.status not in {"IDLE", "COOLDOWN", "AUTH_EXPIRED", "PROXY_DEAD"}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid launcher status")
        applied = await state.db.finish_session(profile_id, row["active_session_id"], body.status, until)
        if applied:
            await _export_secrets()
        return {"ok": True, "applied": applied, "status": body.status, "cooldown_until": until}

    # -- debug -------------------------------------------------------------

    @app.get("/launcher/credentials/b64")
    async def launcher_credentials_b64(row: Annotated[dict[str, Any], Depends(_launcher_key)]) -> dict[str, Any]:
        stored = await state.db.get_profile(row["profile_id"])
        blob = stored.get("claude_credentials_enc") if stored else None
        if not blob:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no credentials synced")
        return {"profile_id": row["profile_id"], "tar_gz_b64": base64.b64encode(decrypt_blob(bytes(blob), associated=row["profile_id"].encode())).decode()}

    return app


async def _export_secrets(*, force: bool = False) -> dict[str, Any]:
    return await export_secrets(state.db, force=force)


def request_base(request: Request) -> str:
    """Public base URL of this deployment, honouring a reverse proxy."""
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    prefix = os.environ.get("CCE_PUBLIC_PREFIX", "")
    return f"{proto}://{host}{prefix}"


def _client_files() -> dict[str, Path]:
    """Files an operator published for customers, keyed by name."""
    if not CLIENT_DIR.is_dir():
        return {}
    return {p.name: p for p in sorted(CLIENT_DIR.iterdir()) if p.is_file()}


def _has_real_credentials(blob: Any) -> bool:
    """Ignore empty or 1-byte placeholder blobs when deciding whether credentials exist."""
    if blob is None:
        return False
    if isinstance(blob, (bytes, bytearray, memoryview)):
        return len(blob) > 1
    if isinstance(blob, str):
        return len(blob.encode("utf-8")) > 1
    return False


def _pack_bundle_zip(
    *,
    card_key: str,
    tunnel_secret: str,
    host: str,
    expires: str,
    os_name: str,
    binary_name: str,
    binary_bytes: bytes,
    ca_bytes: bytes,
) -> bytes:
    gateway_host = TUNNEL_HOST or "127.0.0.1"
    manifest = {
        "key": card_key,
        "secret": tunnel_secret,
        "host": host,
        "gateway": f"{gateway_host}:{TUNNEL_PORT}",
        "ca": "gateway-ca.pem",
    }
    if os_name == "windows":
        launch_hint = f"双击 {binary_name} 就能用，不用输任何命令。\r\n"
    else:
        launch_hint = f"在终端进入本文件夹并执行：chmod +x ./{binary_name} && ./{binary_name}\n"
    readme = (
        f"{launch_hint}"
        "\r\n"
        f"有效期到 {expires[:10]}，过期请联系卖家续期。\r\n"
        "\r\n"
        "如果提示找不到 claude：\r\n"
        "  1. 先装 Claude Code 官方客户端；或\r\n"
        "  2. 把 claude 可执行文件复制到本文件夹，再运行一次。\r\n"
        "\r\n"
        "跑完窗口会停住，按回车关闭。\r\n"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("cce.json", json.dumps(manifest, indent=2))
        archive.writestr("gateway-ca.pem", ca_bytes)
        info = zipfile.ZipInfo(binary_name)
        info.compress_type = zipfile.ZIP_DEFLATED
        if os_name != "windows":
            info.external_attr = 0o100755 << 16
        archive.writestr(info, binary_bytes)
        archive.writestr("请先看我.txt", readme.encode("utf-8"))
    return out.getvalue()


def _public_profile(row: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in row.items()
        if key not in {"claude_credentials_enc", "oauth_tokens_enc", "fingerprint_json", "upstream_proxy_url"}
    } | {
        "provider": row.get("provider") or "claude",
        "has_credentials": _has_real_credentials(row.get("claude_credentials_enc"))
        or _has_real_credentials(row.get("oauth_tokens_enc")),
        "has_oauth_tokens": _has_real_credentials(row.get("oauth_tokens_enc")),
        "relay_channel_id": row.get("relay_channel_id"),
        "relay_synced_at": row.get("relay_synced_at"),
        "local_proxy_port": row.get("local_proxy_port"),
        "expected_ip": row.get("expected_ip"),
    }


def _json_or_none(value: str | None) -> Any:
    if not value:
        return None
    try:
        return json.loads(value)
    except ValueError:
        return None


app = create_app()
