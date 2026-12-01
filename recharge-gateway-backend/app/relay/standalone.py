"""Standalone ASGI entrypoint for horizontally scaling `api.moliply.shop`.

By default `app.relay.endpoints.router` runs inside `moliply-api` (0 MB extra
container overhead on a 4 GB VPS). When concurrent SSE traffic scales up, run
this entrypoint in a dedicated container or edge node with zero code changes:

    uvicorn app.relay.standalone:app --host 0.0.0.0 --port 8090
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_db
from app.relay.adapters import close_all_clients
from app.relay.endpoints import router as relay_router


@asynccontextmanager
async def _lifespan(_: FastAPI):
    init_db()
    yield
    await close_all_clients()


app = FastAPI(title="MOLIPLY AI Relay Data Plane", lifespan=_lifespan)
# Mount at root when standalone so `/v1/messages` works without Caddy rewrite.
app.include_router(relay_router, prefix="")
