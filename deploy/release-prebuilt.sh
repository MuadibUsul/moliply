#!/usr/bin/env bash
# Zero-compile release on the VPS using prebuilt images loaded via `docker load`.
# Paired with deploy/deploy-local.ps1 so a 4 GB RAM VPS never runs Next.js builds.
set -euo pipefail

BASE="${MOLIPLY_BASE:-/home/deploy/moliply}"
REPO="${MOLIPLY_REPO:-https://github.com/MuadibUsul/moliply.git}"
KEEP="${MOLIPLY_KEEP_RELEASES:-5}"
ENV_FILE="$BASE/.env"
TAG="${1:?usage: release-prebuilt.sh <image-tag>}"

[ -d "$BASE" ] || { echo "missing $BASE" >&2; exit 1; }
[ -f "$ENV_FILE" ] || { echo "missing $ENV_FILE" >&2; exit 1; }

REL="$BASE/releases/$TAG"
PREV="$(readlink -f "$BASE/current" 2>/dev/null || true)"
PREV_TAG="$(cat "$BASE/.current_tag" 2>/dev/null || true)"

compose_for() {
  local dir="$1"
  local tag="$2"
  MOLIPLY_ENV_FILE="$ENV_FILE" MOLIPLY_IMAGE_TAG="$tag" \
    docker compose -f "$dir/deploy/docker-compose.server.yml" --env-file "$ENV_FILE" "${@:3}"
}

rollback() {
  if [ -n "$PREV" ] && [ -d "$PREV" ]; then
    local rb_tag="${PREV_TAG:-latest}"
    echo "==> rolling back to $PREV (image tag: $rb_tag)" >&2
    ln -sfn "$PREV" "$BASE/current"
    compose_for "$PREV" "$rb_tag" up -d --no-build --remove-orphans || true
  fi
}

echo "==> staging $REL (prebuilt tag: $TAG)"
mkdir -p "$BASE/releases"
rm -rf "$REL"
git clone --depth 1 --branch main "$REPO" "$REL"

echo "==> verifying preloaded images exist locally"
for img in "moliply-api:$TAG" "moliply-worker:$TAG" "moliply-web:$TAG"; do
  docker image inspect "$img" >/dev/null 2>&1 || {
    echo "missing preloaded image: $img" >&2
    exit 1
  }
done

echo "==> ensuring db and redis are running"
compose_for "$REL" "$TAG" up -d --no-build db redis

echo "==> running alembic upgrade head BEFORE switching traffic"
compose_for "$REL" "$TAG" run --rm --no-deps api alembic upgrade head

echo "==> switching current -> $TAG"
ln -sfn "$REL" "$BASE/current"

echo "==> starting services with prebuilt images ($TAG)"
if ! compose_for "$REL" "$TAG" up -d --no-build --remove-orphans; then
  rollback
  exit 1
fi

echo "==> waiting for API readiness (/readyz)"
API_OK=0
for _ in $(seq 1 30); do
  if compose_for "$REL" "$TAG" exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=3)" >/dev/null 2>&1; then
    API_OK=1
    break
  fi
  sleep 2
done
if [ "$API_OK" -ne 1 ]; then
  echo "API /readyz did not become healthy in time" >&2
  rollback
  exit 1
fi

echo "$TAG" > "$BASE/.current_tag"

if [ -d /home/deploy/cce/server ]; then
  echo "==> syncing cce_console -> /home/deploy/cce/server"
  cp -r "$REL/recharge-gateway-backend/cce_console/api" \
        "$REL/recharge-gateway-backend/cce_console/core" \
        "$REL/recharge-gateway-backend/cce_console/db" \
        "$REL/recharge-gateway-backend/cce_console/util" \
        /home/deploy/cce/server/
  echo "==> restarting user unit cce-api.service"
  systemctl --user restart cce-api.service || true
fi

echo "==> pruning old releases (keeping $KEEP)"
ls -1dt "$BASE/releases/"* 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm -rf

echo "done (prebuilt): $REL (tag: $TAG)"
