#!/usr/bin/env bash
# Fast 3-second production smoke test covering Storefront, Status, CCE, and api.moliply.shop.
set -euo pipefail

STORE="${1:-https://moliply.shop}"
RELAY="${2:-https://api.moliply.shop}"

check() {
  local label="$1"
  local url="$2"
  local expected="${3:-200}"
  local code
  code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 8 "$url")"
  if [ "$code" != "$expected" ]; then
    echo "[FAIL] $label -> HTTP $code (expected $expected) [$url]" >&2
    exit 1
  fi
  echo "[OK]   $label -> HTTP $code"
}

check "Storefront Home"       "$STORE/"                       200
check "Storefront Status"     "$STORE/status"                 200
check "Store API Products"    "$STORE/api/v1/store/products"  200
check "Store API Status"      "$STORE/api/v1/store/status"    200
check "CCE Health"            "$STORE/cce/healthz"            200
check "CCE One-Line Install"  "$STORE/cce/install.sh"         200
check "Relay Portal Home"     "$RELAY/"                       200
check "Relay Health"          "$RELAY/healthz"                200
check "Relay Pricing Table"   "$RELAY/v1/pricing"             200
check "Relay Auth Guard"      "$RELAY/v1/models"              401

echo "All 10 production checks passed."
