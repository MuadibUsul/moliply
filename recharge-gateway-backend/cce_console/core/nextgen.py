"""Next-Gen CCE Control Plane Architecture (6 Pillars).

1. Logical Seat -> Physical Profile Decoupling & Transparent Hot Failover
2. Zero-Trust Ephemeral Session Leases (1-Key-1-Device) + O(1) Hot Revocation
3. Zero-Content Metadata Telemetry + Token-Bucket Fair-Use Rate Limiting
4. Developer Experience (DX): One-Line Installers, Doctor Diagnostics, 443 WS Fallback
5. Sticky Egress Health Matrix (Primary + Same-Region Backup Egress)
6. Control Plane / Edge Node Federation (Multi-Node Registration & Heartbeat)
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from db.database import Database


class NextGenError(RuntimeError):
    """Domain error for CCE Next-Gen control plane operations."""


class LeaseError(NextGenError):
    """Raised when an ephemeral lease is invalid, expired, evicted, or revoked."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _signing_key() -> bytes:
    seed = (
        os.environ.get("CCE_MASTER_KEY")
        or os.environ.get("CCE_ADMIN_TOKEN")
        or "cce-nextgen-dev-ephemeral-signing-key"
    )
    return hashlib.sha256(f"cce-nextgen-lease:{seed}".encode("utf-8")).digest()


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def device_fingerprint(device_id: str) -> str:
    """Privacy-preserving anonymous 16-hex hardware/device fingerprint."""
    cleaned = (device_id or "").strip()
    if not cleaned:
        raise LeaseError("device_id is required")
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Pillar 2: Zero-Trust Ephemeral Session Leases (1-Key-1-Device) + Hot Revoke
# ---------------------------------------------------------------------------


@dataclass
class ActiveLease:
    card_key: str
    device_hash: str
    jti: str
    issued_at: float
    expires_at: float


_REVOKED_KEYS: set[str] = set()
_ACTIVE_LEASES: dict[str, ActiveLease] = {}
_PRIMARY_EGRESS_FAILURES: dict[str, int] = {}


def revoke_key_instantly(card_key: str) -> None:
    """O(1) in-memory revocation: immediately invalidates active ephemeral leases."""
    key = (card_key or "").strip()
    if not key:
        return
    _REVOKED_KEYS.add(key)
    _ACTIVE_LEASES.pop(key, None)


def unrevoke_key(card_key: str) -> None:
    _REVOKED_KEYS.discard((card_key or "").strip())


def is_key_revoked(card_key: str) -> bool:
    return (card_key or "").strip() in _REVOKED_KEYS


def active_lease_for_key(card_key: str) -> dict[str, Any] | None:
    lease = _ACTIVE_LEASES.get(card_key)
    if lease is None or lease.expires_at <= time.time():
        _ACTIVE_LEASES.pop(card_key, None)
        return None
    return {
        "card_key": lease.card_key,
        "device_hash": lease.device_hash,
        "jti": lease.jti,
        "expires_in_seconds": max(0, int(lease.expires_at - time.time())),
    }


async def issue_ephemeral_lease(
    db: Database,
    *,
    card_key: str,
    device_id: str,
    ttl_seconds: int = 900,
) -> dict[str, Any]:
    """Issue a short-lived HMAC-signed session token bound to one device.

    Enforces 1-Key-1-Device: issuing a lease for a new device atomically evicts
    the previous device's active lease so concurrent account sharing is blocked.
    """
    if is_key_revoked(card_key):
        raise LeaseError("card key has been revoked")

    ttl = max(60, min(int(ttl_seconds), 3600))
    dev_hash = device_fingerprint(device_id)
    now_ts = time.time()
    exp_ts = now_ts + ttl
    jti = secrets.token_urlsafe(12)

    prev = _ACTIVE_LEASES.get(card_key)
    evicted = bool(prev is not None and prev.expires_at > now_ts and prev.device_hash != dev_hash)

    lease = ActiveLease(
        card_key=card_key,
        device_hash=dev_hash,
        jti=jti,
        issued_at=now_ts,
        expires_at=exp_ts,
    )
    _ACTIVE_LEASES[card_key] = lease

    payload = {"k": card_key, "d": dev_hash, "exp": int(exp_ts), "jti": jti}
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_signing_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    token = f"cce_eph_{payload_b64}.{_b64url_encode(sig)}"

    exp_iso = datetime.fromtimestamp(exp_ts, tz=timezone.utc).isoformat()
    await db.execute(
        """
        INSERT INTO ephemeral_leases (card_key, device_hash, jti, expires_at, updated_at)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(card_key) DO UPDATE SET
            device_hash = excluded.device_hash,
            jti = excluded.jti,
            expires_at = excluded.expires_at,
            updated_at = CURRENT_TIMESTAMP
        """,
        (card_key, dev_hash, jti, exp_iso),
    )

    return {
        "ephemeral_token": token,
        "token_type": "ephemeral",
        "device_hash": dev_hash,
        "jti": jti,
        "ttl_seconds": ttl,
        "expires_at": exp_iso,
        "evicted_previous_device": evicted,
    }


def verify_ephemeral_lease(token: str, *, device_id: str | None = None) -> dict[str, Any]:
    """Verify an ephemeral token in O(1) memory without hitting SQLite."""
    raw = (token or "").strip()
    if not raw.startswith("cce_eph_") or "." not in raw:
        raise LeaseError("malformed ephemeral token")
    body = raw[len("cce_eph_") :]
    payload_b64, _, sig_b64 = body.partition(".")
    expected_sig = hmac.new(_signing_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    try:
        given_sig = _b64url_decode(sig_b64)
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise LeaseError("corrupt ephemeral token") from exc

    if not hmac.compare_digest(expected_sig, given_sig):
        raise LeaseError("invalid ephemeral token signature")

    card_key = str(payload.get("k") or "")
    dev_hash = str(payload.get("d") or "")
    jti = str(payload.get("jti") or "")
    exp_ts = float(payload.get("exp") or 0)

    if not card_key or exp_ts <= time.time():
        raise LeaseError("ephemeral lease expired")
    if is_key_revoked(card_key):
        raise LeaseError("card key revoked")

    active = _ACTIVE_LEASES.get(card_key)
    if active is not None:
        if active.jti != jti:
            raise LeaseError("lease evicted by newer device")
        if active.expires_at <= time.time():
            _ACTIVE_LEASES.pop(card_key, None)
            raise LeaseError("ephemeral lease expired")

    if device_id is not None:
        if device_fingerprint(device_id) != dev_hash:
            raise LeaseError("device fingerprint mismatch")

    return {"card_key": card_key, "device_hash": dev_hash, "jti": jti, "exp": exp_ts}


# ---------------------------------------------------------------------------
# Pillar 1: Logical Seat -> Physical Profile Decoupling & Hot Failover
# ---------------------------------------------------------------------------


async def _pick_standby_profile(db: Database, *, exclude_profile_id: str) -> dict[str, Any] | None:
    """Find the healthiest unassigned IDLE profile with sealed credentials."""
    now_iso = _now_iso()
    return await db.fetch_one(
        """
        SELECT p.*
        FROM profiles p
        WHERE p.profile_id <> ?
          AND p.status = 'IDLE'
          AND p.claude_credentials_enc IS NOT NULL
          AND length(p.claude_credentials_enc) > 1
          AND NOT EXISTS (
              SELECT 1 FROM delivery_keys k
              WHERE k.profile_id = p.profile_id
                AND k.is_active = 1
                AND k.expires_at > ?
          )
        ORDER BY p.created_at ASC
        LIMIT 1
        """,
        (exclude_profile_id, now_iso),
    )


async def failover_delivery_key(
    db: Database,
    card_key: str,
    *,
    reason: str = "manual",
    target_profile_id: str | None = None,
) -> dict[str, Any]:
    """Atomically rebind a customer's logical card_key to a healthy physical profile."""
    key_row = await db.fetch_one(
        "SELECT * FROM delivery_keys WHERE card_key = ? AND is_active = 1",
        (card_key,),
    )
    if key_row is None:
        raise NextGenError("active delivery key not found")

    old_profile_id = str(key_row["profile_id"])
    if target_profile_id:
        target = await db.get_profile(target_profile_id)
        if target is None:
            raise NextGenError("target profile not found")
        if target["profile_id"] == old_profile_id:
            raise NextGenError("target profile is already bound to this key")
        if target["status"] not in {"IDLE"}:
            raise NextGenError(f"target profile is not IDLE (status={target['status']})")
    else:
        target = await _pick_standby_profile(db, exclude_profile_id=old_profile_id)
        if target is None:
            raise NextGenError("no healthy standby profile available for failover")

    new_profile_id = str(target["profile_id"])
    switched_at = _now_iso()

    async with db.transaction() as conn:
        await conn.execute(
            "UPDATE delivery_keys SET profile_id = ? WHERE card_key = ?",
            (new_profile_id, card_key),
        )
        await conn.execute(
            """
            INSERT INTO seat_failovers (card_key, from_profile_id, to_profile_id, reason, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (card_key, old_profile_id, new_profile_id, reason[:120], switched_at),
        )

    # Invalidate any cached ephemeral lease so the client transparently refreshes
    # onto the newly bound healthy profile on its next request.
    _ACTIVE_LEASES.pop(card_key, None)

    return {
        "card_key": card_key,
        "from_profile_id": old_profile_id,
        "to_profile_id": new_profile_id,
        "reason": reason,
        "switched_at": switched_at,
    }


async def auto_heal_degraded_seats(db: Database) -> list[dict[str, Any]]:
    """Sweep active customer keys on degraded profiles and hot-swap them automatically."""
    now_iso = _now_iso()
    degraded = await db.fetch_all(
        """
        SELECT k.card_key, k.profile_id, p.status AS profile_status
        FROM delivery_keys k
        JOIN profiles p ON p.profile_id = k.profile_id
        WHERE k.is_active = 1
          AND k.expires_at > ?
          AND p.status IN ('PROXY_DEAD', 'BANNED', 'AUTH_EXPIRED')
        """,
        (now_iso,),
    )
    healed: list[dict[str, Any]] = []
    for row in degraded:
        try:
            event = await failover_delivery_key(
                db,
                str(row["card_key"]),
                reason=f"auto_heal:{row['profile_status']}",
            )
            healed.append(event)
        except NextGenError:
            # No standby profile currently available; leave for next sweep.
            continue
    return healed


async def list_recent_failovers(db: Database, limit: int = 20) -> list[dict[str, Any]]:
    return await db.fetch_all(
        "SELECT * FROM seat_failovers ORDER BY id DESC LIMIT ?",
        (max(1, min(limit, 100)),),
    )


# ---------------------------------------------------------------------------
# Pillar 3: Zero-Content Metadata Telemetry + Token-Bucket Fair-Use Limiter
# ---------------------------------------------------------------------------


@dataclass
class _BucketState:
    tokens: float
    last_refill: float


class FairUseLimiter:
    """Per-card_key token bucket preventing abusive bursts while allowing normal IDE use."""

    def __init__(self, rpm: int | None = None, burst: int | None = None) -> None:
        self.rpm = max(1, int(rpm if rpm is not None else os.environ.get("CCE_FAIR_USE_RPM", "60")))
        self.burst = max(1, int(burst if burst is not None else os.environ.get("CCE_FAIR_USE_BURST", "20")))
        self._buckets: dict[str, _BucketState] = {}
        self.rate_limited_total: int = 0

    def configure(self, *, rpm: int | None = None, burst: int | None = None) -> None:
        if rpm is not None:
            self.rpm = max(1, int(rpm))
        if burst is not None:
            self.burst = max(1, int(burst))

    def consume(self, card_key: str, cost: float = 1.0) -> tuple[bool, float]:
        now = time.monotonic()
        rate_per_sec = self.rpm / 60.0
        bucket = self._buckets.get(card_key)
        if bucket is None:
            bucket = _BucketState(tokens=float(self.burst), last_refill=now)
            self._buckets[card_key] = bucket
        else:
            elapsed = max(0.0, now - bucket.last_refill)
            bucket.tokens = min(float(self.burst), bucket.tokens + elapsed * rate_per_sec)
            bucket.last_refill = now

        if bucket.tokens >= cost:
            bucket.tokens -= cost
            return True, 0.0

        self.rate_limited_total += 1
        needed = cost - bucket.tokens
        retry_after = needed / rate_per_sec if rate_per_sec > 0 else 1.0
        return False, round(retry_after, 2)

    def remaining(self, card_key: str) -> float:
        bucket = self._buckets.get(card_key)
        if bucket is None:
            return float(self.burst)
        elapsed = max(0.0, time.monotonic() - bucket.last_refill)
        return round(min(float(self.burst), bucket.tokens + elapsed * (self.rpm / 60.0)), 2)

    def reset(self) -> None:
        self._buckets.clear()
        self.rate_limited_total = 0


@dataclass
class TelemetrySample:
    ts: float
    card_key: str
    latency_ms: float
    bytes_in: int
    bytes_out: int
    status_code: int


class TelemetryAggregator:
    """Zero-content metadata telemetry: tracks RPM, P95 latency, bytes, error rate."""

    def __init__(self, max_samples: int = 10_000) -> None:
        self._samples: deque[TelemetrySample] = deque(maxlen=max_samples)

    def record(
        self,
        *,
        card_key: str,
        latency_ms: float,
        bytes_in: int = 0,
        bytes_out: int = 0,
        status_code: int = 200,
    ) -> None:
        self._samples.append(
            TelemetrySample(
                ts=time.time(),
                card_key=card_key,
                latency_ms=max(0.0, float(latency_ms)),
                bytes_in=max(0, int(bytes_in)),
                bytes_out=max(0, int(bytes_out)),
                status_code=int(status_code),
            )
        )

    def snapshot(self, *, window_seconds: int = 3600) -> dict[str, Any]:
        now = time.time()
        cutoff = now - window_seconds
        cutoff_1m = now - 60
        cutoff_5m = now - 300

        recent = [s for s in self._samples if s.ts >= cutoff]
        req_1m = sum(1 for s in recent if s.ts >= cutoff_1m)
        req_5m = sum(1 for s in recent if s.ts >= cutoff_5m)
        total = len(recent)
        errors = sum(1 for s in recent if s.status_code >= 400)
        bytes_in = sum(s.bytes_in for s in recent)
        bytes_out = sum(s.bytes_out for s in recent)

        latencies = sorted(s.latency_ms for s in recent)
        p95 = 0.0
        if latencies:
            idx = min(len(latencies) - 1, int(len(latencies) * 0.95))
            p95 = round(latencies[idx], 2)

        per_key: dict[str, dict[str, Any]] = {}
        for s in recent:
            entry = per_key.setdefault(
                s.card_key,
                {"requests": 0, "errors": 0, "bytes_in": 0, "bytes_out": 0},
            )
            entry["requests"] += 1
            if s.status_code >= 400:
                entry["errors"] += 1
            entry["bytes_in"] += s.bytes_in
            entry["bytes_out"] += s.bytes_out

        # Prune expired in-memory leases for accurate active device count.
        active_devices = sum(1 for l in _ACTIVE_LEASES.values() if l.expires_at > now)

        return {
            "window_seconds": window_seconds,
            "requests_total": total,
            "requests_1m": req_1m,
            "requests_5m": req_5m,
            "rpm": round(req_5m / 5.0, 2),
            "p95_latency_ms": p95,
            "error_rate": round((errors / total) if total else 0.0, 4),
            "bytes_in": bytes_in,
            "bytes_out": bytes_out,
            "active_devices": active_devices,
            "rate_limited_total": fair_use_limiter.rate_limited_total,
            "fair_use_rpm": fair_use_limiter.rpm,
            "fair_use_burst": fair_use_limiter.burst,
            "top_keys": [
                {"card_key_prefix": k[:12], **v}
                for k, v in sorted(per_key.items(), key=lambda kv: kv[1]["requests"], reverse=True)[:10]
            ],
        }

    def reset(self) -> None:
        self._samples.clear()


fair_use_limiter = FairUseLimiter()
telemetry = TelemetryAggregator()


# ---------------------------------------------------------------------------
# Pillar 4: DX One-Line Installers, Doctor Diagnostics & 443 WS Fallback
# ---------------------------------------------------------------------------


def render_install_sh(base_url: str) -> str:
    """One-line POSIX installer for macOS & Linux (`curl -fsSL .../install.sh | sh`)."""
    base = base_url.rstrip("/")
    return f"""#!/usr/bin/env sh
set -eu

CCE_BASE="{base}"
INSTALL_DIR="${{CCE_INSTALL_DIR:-$HOME/.claude-box}}"
OS_RAW="$(uname -s)"
ARCH_RAW="$(uname -m)"

case "$OS_RAW" in
  Darwin)
    case "$ARCH_RAW" in
      arm64|aarch64) OS_NAME="darwin-arm64"; BIN_NAME="claude-box-darwin-arm64" ;;
      *) OS_NAME="darwin-x64"; BIN_NAME="claude-box-darwin-x64" ;;
    esac
    ;;
  Linux)
    OS_NAME="linux"
    BIN_NAME="claude-box"
    ;;
  *)
    echo "[claude-box] Unsupported OS: $OS_RAW" >&2
    exit 1
    ;;
esac

if [ -z "${{CCE_KEY:-}}" ] || [ -z "${{CCE_SECRET:-}}" ]; then
  echo "Usage:"
  echo "  CCE_KEY='cce_...' CCE_SECRET='...' curl -fsSL $CCE_BASE/install.sh | sh"
  exit 2
fi

mkdir -p "$INSTALL_DIR"
ZIP_PATH="$INSTALL_DIR/bundle.zip"
echo "[claude-box] Downloading personalized bundle ($OS_NAME)..."
curl -fsSL \\
  -H "Authorization: Bearer $CCE_KEY" \\
  -H "X-Tunnel-Secret: $CCE_SECRET" \\
  "$CCE_BASE/launcher/bundle?os_name=$OS_NAME" \\
  -o "$ZIP_PATH"

unzip -o "$ZIP_PATH" -d "$INSTALL_DIR" >/dev/null
rm -f "$ZIP_PATH"
chmod +x "$INSTALL_DIR/$BIN_NAME"

echo "[claude-box] Installed to $INSTALL_DIR"
echo "[claude-box] Running doctor check..."
curl -fsSL \\
  -H "Authorization: Bearer $CCE_KEY" \\
  -H "X-Tunnel-Secret: $CCE_SECRET" \\
  "$CCE_BASE/launcher/doctor" || true
echo ""
echo "[claude-box] Start now: cd \\"$INSTALL_DIR\\" && ./$BIN_NAME"
"""


def render_install_ps1(base_url: str) -> str:
    """One-line Windows PowerShell installer (`irm .../install.ps1 | iex`)."""
    base = base_url.rstrip("/")
    return f"""$ErrorActionPreference = 'Stop'
$CceBase = '{base}'
$InstallDir = if ($env:CCE_INSTALL_DIR) {{ $env:CCE_INSTALL_DIR }} else {{ Join-Path $env:USERPROFILE '.claude-box' }}

if (-not $env:CCE_KEY -or -not $env:CCE_SECRET) {{
    Write-Host "Usage:" -ForegroundColor Yellow
    Write-Host "  `$env:CCE_KEY='cce_...'; `$env:CCE_SECRET='...'; irm $CceBase/install.ps1 | iex"
    exit 2
}}

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$ZipPath = Join-Path $InstallDir 'bundle.zip'
$Headers = @{{
    Authorization = "Bearer $($env:CCE_KEY)"
    'X-Tunnel-Secret' = $env:CCE_SECRET
}}

Write-Host "[claude-box] Downloading Windows bundle..." -ForegroundColor Cyan
Invoke-WebRequest -Uri "$CceBase/launcher/bundle?os_name=windows" -Headers $Headers -OutFile $ZipPath
Expand-Archive -Path $ZipPath -DestinationPath $InstallDir -Force
Remove-Item -Force $ZipPath

Write-Host "[claude-box] Installed to $InstallDir" -ForegroundColor Green
try {{
    $Doctor = Invoke-RestMethod -Uri "$CceBase/launcher/doctor" -Headers $Headers
    Write-Host ("[claude-box] Doctor OK | transport=" + $Doctor.recommended_transport + " | days_left=" + $Doctor.days_remaining) -ForegroundColor Green
}} catch {{
    Write-Host "[claude-box] Doctor check skipped." -ForegroundColor DarkYellow
}}
Write-Host "[claude-box] Start now: & '$InstallDir\\claude-box-windows-x64.exe'" -ForegroundColor Cyan
"""


async def run_doctor(
    db: Database,
    *,
    key_row: dict[str, Any],
    public_base_url: str,
    tunnel_host: str,
    tunnel_port: int,
) -> dict[str, Any]:
    """Structured client-side diagnostics for `claude-box doctor`."""
    expires_raw = str(key_row.get("expires_at") or "")
    days_remaining = 0
    try:
        exp_dt = datetime.fromisoformat(expires_raw.replace("Z", "+00:00"))
        if exp_dt.tzinfo is None:
            exp_dt = exp_dt.replace(tzinfo=timezone.utc)
        days_remaining = max(0, int((exp_dt - _now()).total_seconds() // 86400))
    except ValueError:
        days_remaining = 0

    ws_base = public_base_url.rstrip("/")
    if ws_base.startswith("https://"):
        ws_base = "wss://" + ws_base[len("https://") :]
    elif ws_base.startswith("http://"):
        ws_base = "ws://" + ws_base[len("http://") :]

    card_key = str(key_row["card_key"])
    profile_status = str(key_row.get("profile_status") or "UNKNOWN")
    standby = await _pick_standby_profile(db, exclude_profile_id=str(key_row["profile_id"]))

    return {
        "ok": profile_status in {"IDLE", "BUSY"},
        "card_key_prefix": card_key[:12],
        "plan_tier": key_row.get("plan_tier"),
        "days_remaining": days_remaining,
        "expires_at": expires_raw,
        "profile_id": key_row.get("profile_id"),
        "profile_status": profile_status,
        "expected_ip": key_row.get("expected_ip"),
        "hot_failover_ready": standby is not None,
        "primary_gateway": f"{tunnel_host}:{tunnel_port}" if tunnel_host else "",
        "fallback_ws_url": f"{ws_base}/tunnel/ws",
        "recommended_transport": "tls-8444" if tunnel_host else "wss-443",
        "active_lease": active_lease_for_key(card_key),
        "rate_limit": {
            "rpm_limit": fair_use_limiter.rpm,
            "burst": fair_use_limiter.burst,
            "remaining_tokens": fair_use_limiter.remaining(card_key),
        },
    }


# ---------------------------------------------------------------------------
# Pillar 5: Sticky Egress Health Matrix (Primary + Same-Region Backup Egress)
# ---------------------------------------------------------------------------


async def add_egress_backup(
    db: Database,
    *,
    profile_id: str,
    proxy_url: str,
    expected_ip: str,
    region: str = "us",
    rtt_ms: float | None = None,
) -> dict[str, Any]:
    if await db.get_profile(profile_id) is None:
        raise NextGenError("profile not found")
    await db.execute(
        """
        INSERT INTO egress_backups (profile_id, proxy_url, expected_ip, region, rtt_ms, is_active)
        VALUES (?, ?, ?, ?, ?, 1)
        """,
        (profile_id, proxy_url.strip(), expected_ip.strip(), region.strip().lower() or "us", rtt_ms),
    )
    row = await db.fetch_one(
        "SELECT * FROM egress_backups WHERE profile_id = ? ORDER BY id DESC LIMIT 1",
        (profile_id,),
    )
    return row or {}


async def list_egress_backups(db: Database, profile_id: str) -> list[dict[str, Any]]:
    return await db.fetch_all(
        "SELECT * FROM egress_backups WHERE profile_id = ? ORDER BY is_active DESC, COALESCE(rtt_ms, 99999) ASC, id ASC",
        (profile_id,),
    )


async def record_egress_probe(
    db: Database,
    *,
    profile_id: str,
    ok: bool,
    rtt_ms: float | None = None,
    failure_threshold: int = 3,
    preferred_region: str | None = None,
) -> dict[str, Any]:
    """Record a primary egress probe; promote a same-region backup after N failures."""
    profile = await db.get_profile(profile_id)
    if profile is None:
        raise NextGenError("profile not found")

    if ok:
        _PRIMARY_EGRESS_FAILURES[profile_id] = 0
        return {
            "profile_id": profile_id,
            "ok": True,
            "consecutive_failures": 0,
            "promoted": False,
            "rtt_ms": rtt_ms,
        }

    failures = _PRIMARY_EGRESS_FAILURES.get(profile_id, 0) + 1
    _PRIMARY_EGRESS_FAILURES[profile_id] = failures

    if failures < max(1, failure_threshold):
        return {
            "profile_id": profile_id,
            "ok": False,
            "consecutive_failures": failures,
            "threshold": failure_threshold,
            "promoted": False,
        }

    # Find best active backup (prefer same region if specified, then lowest RTT).
    backups = await db.fetch_all(
        """
        SELECT * FROM egress_backups
        WHERE profile_id = ? AND is_active = 1
        ORDER BY
            CASE WHEN ? IS NOT NULL AND region = ? THEN 0 ELSE 1 END,
            COALESCE(rtt_ms, 99999) ASC,
            id ASC
        LIMIT 1
        """,
        (profile_id, preferred_region, preferred_region),
    )
    if not backups:
        return {
            "profile_id": profile_id,
            "ok": False,
            "consecutive_failures": failures,
            "promoted": False,
            "detail": "no active backup egress configured",
        }

    chosen = backups[0]
    async with db.transaction() as conn:
        await conn.execute(
            "UPDATE profiles SET upstream_proxy_url = ?, expected_ip = ? WHERE profile_id = ?",
            (chosen["proxy_url"], chosen["expected_ip"], profile_id),
        )
        await conn.execute(
            "UPDATE egress_backups SET is_active = 0, last_checked_at = CURRENT_TIMESTAMP WHERE id = ?",
            (chosen["id"],),
        )
        if profile["status"] == "PROXY_DEAD":
            await conn.execute(
                "UPDATE profiles SET status = 'IDLE' WHERE profile_id = ?",
                (profile_id,),
            )

    _PRIMARY_EGRESS_FAILURES[profile_id] = 0
    return {
        "profile_id": profile_id,
        "ok": False,
        "consecutive_failures": 0,
        "promoted": True,
        "backup_id": chosen["id"],
        "new_proxy_url": chosen["proxy_url"],
        "new_expected_ip": chosen["expected_ip"],
        "region": chosen["region"],
    }


# ---------------------------------------------------------------------------
# Pillar 6: Control Plane / Edge Node Federation
# ---------------------------------------------------------------------------


async def register_edge_node(
    db: Database,
    *,
    node_id: str,
    region: str,
    endpoint: str,
    capacity: int = 50,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now_iso = _now_iso()
    meta_json = json.dumps(meta or {}, ensure_ascii=False)
    await db.execute(
        """
        INSERT INTO edge_nodes (node_id, region, endpoint, capacity, active_profiles, status, last_heartbeat_at, meta_json)
        VALUES (?, ?, ?, ?, 0, 'online', ?, ?)
        ON CONFLICT(node_id) DO UPDATE SET
            region = excluded.region,
            endpoint = excluded.endpoint,
            capacity = excluded.capacity,
            status = 'online',
            last_heartbeat_at = excluded.last_heartbeat_at,
            meta_json = excluded.meta_json
        """,
        (node_id.strip(), region.strip().lower(), endpoint.strip(), max(1, int(capacity)), now_iso, meta_json),
    )
    row = await db.fetch_one("SELECT * FROM edge_nodes WHERE node_id = ?", (node_id.strip(),))
    return row or {}


async def heartbeat_edge_node(
    db: Database,
    *,
    node_id: str,
    active_profiles: int = 0,
    status: str = "online",
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    existing = await db.fetch_one("SELECT * FROM edge_nodes WHERE node_id = ?", (node_id,))
    if existing is None:
        raise NextGenError("edge node not registered")
    now_iso = _now_iso()
    meta_json = json.dumps(meta, ensure_ascii=False) if meta is not None else existing.get("meta_json") or "{}"
    await db.execute(
        """
        UPDATE edge_nodes
        SET active_profiles = ?, status = ?, last_heartbeat_at = ?, meta_json = ?
        WHERE node_id = ?
        """,
        (max(0, int(active_profiles)), status, now_iso, meta_json, node_id),
    )
    row = await db.fetch_one("SELECT * FROM edge_nodes WHERE node_id = ?", (node_id,))
    return row or {}


async def list_edge_nodes(db: Database, *, stale_after_seconds: int = 120) -> dict[str, Any]:
    rows = await db.fetch_all("SELECT * FROM edge_nodes ORDER BY node_id ASC")
    cutoff = _now() - timedelta(seconds=stale_after_seconds)
    items: list[dict[str, Any]] = []
    online_count = 0
    total_capacity = 0
    total_active = 0

    for row in rows:
        item = dict(row)
        hb_raw = str(item.get("last_heartbeat_at") or "")
        effective_status = str(item.get("status") or "offline")
        try:
            hb_dt = datetime.fromisoformat(hb_raw.replace("Z", "+00:00"))
            if hb_dt.tzinfo is None:
                hb_dt = hb_dt.replace(tzinfo=timezone.utc)
            if hb_dt < cutoff:
                effective_status = "offline"
        except ValueError:
            effective_status = "offline"

        item["effective_status"] = effective_status
        try:
            item["meta"] = json.loads(item.get("meta_json") or "{}")
        except ValueError:
            item["meta"] = {}
        item.pop("meta_json", None)

        if effective_status == "online":
            online_count += 1
            total_capacity += int(item.get("capacity") or 0)
            total_active += int(item.get("active_profiles") or 0)
        items.append(item)

    return {
        "nodes": items,
        "summary": {
            "total_nodes": len(items),
            "online_nodes": online_count,
            "total_capacity": total_capacity,
            "total_active_profiles": total_active,
            "available_slots": max(0, total_capacity - total_active),
        },
    }


def reset_runtime_state() -> None:
    """Clear in-memory leases, revocations, rate limits, and telemetry (for tests)."""
    _REVOKED_KEYS.clear()
    _ACTIVE_LEASES.clear()
    _PRIMARY_EGRESS_FAILURES.clear()
    fair_use_limiter.reset()
    telemetry.reset()


async def notify_ops_alert_async(title: str, message: str) -> None:
    """Best-effort async alert push from CCE to Telegram / generic Webhook."""
    tg_token = (os.environ.get("ALERT_TELEGRAM_BOT_TOKEN") or "").strip()
    tg_chat = (os.environ.get("ALERT_TELEGRAM_CHAT_ID") or "").strip()
    webhook = (os.environ.get("ALERT_WEBHOOK_URL") or "").strip()
    if not ((tg_token and tg_chat) or webhook):
        return
    try:
        import httpx

        text = f"⚡ [CCE] {title}\n{message}"
        async with httpx.AsyncClient(timeout=6.0) as client:
            if tg_token and tg_chat:
                await client.post(
                    f"https://api.telegram.org/bot{tg_token}/sendMessage",
                    json={"chat_id": tg_chat, "text": text, "disable_web_page_preview": True},
                )
            if webhook:
                await client.post(
                    webhook,
                    json={"service": "cce", "title": title, "message": message, "text": text},
                )
    except Exception:  # noqa: BLE001
        pass
