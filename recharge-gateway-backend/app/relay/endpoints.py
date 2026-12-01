"""FastAPI data-plane endpoints for api.moliply.shop (mounted at /relay).

Supports:
- Anthropic native: POST /v1/messages, POST /v1/messages/count_tokens
- OpenAI native:    POST /v1/chat/completions, POST /v1/responses, POST /v1/embeddings, GET /v1/models
- Gemini native:    POST /v1beta/models/{model_and_action:path}
- Customer self-service: GET /v1/me/usage
- Health check:     GET /healthz
"""

from __future__ import annotations

import json
import logging
import time
from decimal import Decimal
from pathlib import Path
from typing import Any, AsyncIterator

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models import RelayApiKey, RelayChannel, RelayUsageLog
from app.relay import accounting, adapters, credentials, pricing, router as ch_router

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/relay", tags=["relay"])

_RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504, 529})
_MAX_CHANNEL_ATTEMPTS = 3


def _extract_client_key(request: Request) -> str:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth.split(" ", 1)[1].strip()
    x_api_key = request.headers.get("x-api-key") or ""
    if x_api_key.strip():
        return x_api_key.strip()
    x_goog = request.headers.get("x-goog-api-key") or ""
    if x_goog.strip():
        return x_goog.strip()
    q_key = request.query_params.get("key") or ""
    return q_key.strip()


def _parse_retry_after(headers: httpx.Headers) -> int | None:
    raw = headers.get("retry-after")
    if not raw:
        return None
    try:
        return max(5, min(int(float(raw)), 600))
    except ValueError:
        return None


def _build_upstream_url(base_url: str, upstream_path: str, query: str = "") -> str:
    base = base_url.rstrip("/")
    path = "/" + upstream_path.lstrip("/")
    # Avoid duplicating `/v1` if operator entered `https://api.openai.com/v1`.
    if base.endswith("/v1") and path.startswith("/v1/"):
        path = path[3:]
    elif base.endswith("/v1beta") and path.startswith("/v1beta/"):
        path = path[7:]
    return f"{base}{path}" + (f"?{query}" if query else "")


def _record_usage_log(
    *,
    api_key_id: int,
    channel_id: int | None,
    protocol: str,
    model: str,
    is_stream: bool,
    status_code: int,
    usage: adapters.UsageSummary,
    cost_usd: Decimal,
    upstream_cost_usd: Decimal,
    ttft_ms: int,
    total_ms: int,
    error_code: str = "",
) -> None:
    with SessionLocal() as db:
        db.add(
            RelayUsageLog(
                api_key_id=api_key_id,
                channel_id=channel_id,
                protocol=protocol,
                model=model[:96],
                is_stream=is_stream,
                status_code=status_code,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_creation_tokens=usage.cache_creation_tokens,
                cache_read_tokens=usage.cache_read_tokens,
                cost_usd=cost_usd,
                upstream_cost_usd=upstream_cost_usd,
                ttft_ms=ttft_ms,
                total_ms=total_ms,
                error_code=error_code[:64],
            )
        )
        db.commit()


async def _proxy_request(
    request: Request,
    db: Session,
    *,
    protocol: str,
    upstream_path: str,
    model_hint: str = "",
    is_stream_hint: bool = False,
) -> Response:
    started = time.monotonic()
    plaintext = _extract_client_key(request)
    api_key = accounting.authenticate_key(db, plaintext)
    if api_key is None:
        return JSONResponse(
            adapters.protocol_error_response(protocol, 401, "Invalid or revoked MOLIPLY API key", "authentication_error"),
            status_code=401,
        )

    allowed_protocols = api_key.allowed_protocols or ["anthropic", "openai", "gemini"]
    if protocol not in allowed_protocols:
        return JSONResponse(
            adapters.protocol_error_response(protocol, 403, f"Key is not permitted for protocol '{protocol}'", "permission_error"),
            status_code=403,
        )

    rpm_ok, retry_after = accounting.check_key_rpm(api_key.id, api_key.rpm_limit)
    if not rpm_ok:
        return JSONResponse(
            adapters.protocol_error_response(protocol, 429, f"Rate limit exceeded; retry after {retry_after}s", "rate_limit_error"),
            status_code=429,
            headers={"Retry-After": str(max(1, int(retry_after)))},
        )

    raw_body = await request.body()
    _, detected_model, detected_stream = adapters.maybe_remap_model(raw_body, None)
    model = detected_model or model_hint or "unknown"
    is_stream = detected_stream or is_stream_hint

    reserve_usd = accounting.DEFAULT_RESERVE_USD
    if not accounting.reserve_credit(db, api_key.id, reserve_usd):
        return JSONResponse(
            adapters.protocol_error_response(protocol, 402, "Insufficient API credit balance", "insufficient_quota"),
            status_code=402,
        )

    tried_ids: list[int] = []
    last_error = "No healthy upstream channel available"
    last_status = 503

    for _attempt in range(_MAX_CHANNEL_ATTEMPTS):
        channel = ch_router.select_channel(
            db,
            protocol=protocol,
            model=model,
            api_key_id=api_key.id,
            exclude_ids=tried_ids,
        )
        if channel is None:
            break
        tried_ids.append(channel.id)
        channel_id = channel.id
        cost_mult = Decimal(channel.cost_multiplier)
        body_to_send, effective_model, _ = adapters.maybe_remap_model(raw_body, channel.model_map_json)
        effective_model = effective_model or model

        try:
            cred = await credentials.resolve_channel_credential(db, channel)
        except credentials.CredentialError as exc:
            ch_router.release_channel_slot(channel_id)
            last_error = str(exc)
            last_status = 503
            continue

        url = _build_upstream_url(channel.base_url, upstream_path, request.url.query)
        headers = adapters.build_upstream_headers(dict(request.headers), cred)
        client = adapters.get_upstream_client(channel_id, cred.proxy_url)

        # Single-flight retry on 401 for refreshable OAuth subscription channels.
        for auth_try in range(2):
            try:
                if is_stream:
                    req = client.build_request(request.method, url, headers=headers, content=body_to_send)
                    upstream_resp = await client.send(req, stream=True)
                else:
                    upstream_resp = await client.request(request.method, url, headers=headers, content=body_to_send)
            except httpx.HTTPError as exc:
                ch_router.release_channel_slot(channel_id)
                ch_router.record_channel_failure(db, channel_id, reason=f"network_error: {exc}")
                last_error = f"Upstream network error: {exc}"
                last_status = 502
                upstream_resp = None
                break

            if upstream_resp.status_code == 401 and cred.refreshable and auth_try == 0:
                await upstream_resp.aclose()
                try:
                    cred = await credentials.resolve_channel_credential(db, channel, force_refresh=True)
                    headers = adapters.build_upstream_headers(dict(request.headers), cred)
                    continue
                except credentials.CredentialError as exc:
                    ch_router.release_channel_slot(channel_id)
                    last_error = str(exc)
                    last_status = 503
                    upstream_resp = None
                    break

            if upstream_resp.status_code in _RETRYABLE_STATUSES:
                retry_hdr = _parse_retry_after(upstream_resp.headers)
                err_status = upstream_resp.status_code
                await upstream_resp.aclose()
                ch_router.release_channel_slot(channel_id)
                ch_router.record_channel_failure(
                    db,
                    channel_id,
                    reason=f"http_{err_status}",
                    retry_after_seconds=retry_hdr,
                )
                last_error = f"Upstream returned HTTP {err_status}"
                last_status = err_status
                upstream_resp = None
                break

            # Upstream succeeded or returned a definitive 4xx client error -> stream/return to client!
            if is_stream:
                resp_headers = {
                    k: v
                    for k, v in upstream_resp.headers.items()
                    if k.lower() not in {"content-length", "transfer-encoding", "connection"}
                }
                resp_headers["x-moliply-channel"] = str(channel_id)

                async def _stream_gen(
                    resp: httpx.Response = upstream_resp,
                    cid: int = channel_id,
                    eff_model: str = effective_model,
                    cm: Decimal = cost_mult,
                    key_id: int = api_key.id,
                ) -> AsyncIterator[bytes]:
                    usage = adapters.UsageSummary()
                    ttft_ms = 0
                    buf = ""
                    try:
                        async for chunk in resp.aiter_bytes():
                            if ttft_ms == 0:
                                ttft_ms = int((time.monotonic() - started) * 1000)
                            buf += chunk.decode("utf-8", errors="ignore")
                            while "\n" in buf:
                                line, buf = buf.split("\n", 1)
                                adapters.update_usage_from_sse_line(protocol, line, usage)
                            yield chunk
                        if buf:
                            adapters.update_usage_from_sse_line(protocol, buf, usage)
                    finally:
                        await resp.aclose()
                        ch_router.release_channel_slot(cid)
                        total_ms = int((time.monotonic() - started) * 1000)
                        retail_cost, upstream_cost = pricing.calculate_costs(
                            model=eff_model,
                            input_tokens=usage.input_tokens,
                            output_tokens=usage.output_tokens,
                            cache_creation_tokens=usage.cache_creation_tokens,
                            cache_read_tokens=usage.cache_read_tokens,
                            upstream_cost_multiplier=cm,
                        )
                        with SessionLocal() as settle_db:
                            accounting.settle_credit(
                                settle_db,
                                key_id,
                                reserved_usd=reserve_usd,
                                actual_cost_usd=retail_cost,
                            )
                            if resp.status_code < 400:
                                ch_router.record_channel_success(settle_db, cid)
                        _record_usage_log(
                            api_key_id=key_id,
                            channel_id=cid,
                            protocol=protocol,
                            model=eff_model,
                            is_stream=True,
                            status_code=resp.status_code,
                            usage=usage,
                            cost_usd=retail_cost,
                            upstream_cost_usd=upstream_cost,
                            ttft_ms=ttft_ms,
                            total_ms=total_ms,
                        )

                return StreamingResponse(
                    _stream_gen(),
                    status_code=upstream_resp.status_code,
                    media_type=upstream_resp.headers.get("content-type", "text/event-stream"),
                    headers=resp_headers,
                )

            # Non-streaming response
            content = upstream_resp.content
            status_code = upstream_resp.status_code
            media_type = upstream_resp.headers.get("content-type", "application/json")
            ch_router.release_channel_slot(channel_id)
            total_ms = int((time.monotonic() - started) * 1000)

            usage = adapters.UsageSummary()
            if status_code < 400:
                ch_router.record_channel_success(db, channel_id)
                try:
                    usage = adapters.extract_usage_from_json(protocol, json.loads(content))
                except ValueError:
                    pass

            retail_cost, upstream_cost = pricing.calculate_costs(
                model=effective_model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_creation_tokens=usage.cache_creation_tokens,
                cache_read_tokens=usage.cache_read_tokens,
                upstream_cost_multiplier=cost_mult,
                db=db,
            )
            accounting.settle_credit(db, api_key.id, reserved_usd=reserve_usd, actual_cost_usd=retail_cost)
            _record_usage_log(
                api_key_id=api_key.id,
                channel_id=channel_id,
                protocol=protocol,
                model=effective_model,
                is_stream=False,
                status_code=status_code,
                usage=usage,
                cost_usd=retail_cost,
                upstream_cost_usd=upstream_cost,
                ttft_ms=total_ms,
                total_ms=total_ms,
                error_code="" if status_code < 400 else f"http_{status_code}",
            )
            return Response(
                content=content,
                status_code=status_code,
                media_type=media_type,
                headers={"x-moliply-channel": str(channel_id)},
            )

    # All candidate channels exhausted -> release reservation & log error.
    accounting.settle_credit(db, api_key.id, reserved_usd=reserve_usd, actual_cost_usd=Decimal("0"))
    _record_usage_log(
        api_key_id=api_key.id,
        channel_id=tried_ids[-1] if tried_ids else None,
        protocol=protocol,
        model=model,
        is_stream=is_stream,
        status_code=last_status,
        usage=adapters.UsageSummary(),
        cost_usd=Decimal("0"),
        upstream_cost_usd=Decimal("0"),
        ttft_ms=0,
        total_ms=int((time.monotonic() - started) * 1000),
        error_code="upstream_exhausted",
    )
    return JSONResponse(
        adapters.protocol_error_response(protocol, last_status, last_error, "upstream_error"),
        status_code=last_status,
    )


CONSOLE_HTML_PATH = Path(__file__).with_name("console.html")


@router.get("/", response_class=HTMLResponse)
async def relay_portal_home() -> HTMLResponse:
    """Standalone web console for `https://api.moliply.shop/`."""
    return HTMLResponse(CONSOLE_HTML_PATH.read_text(encoding="utf-8"))


_MODEL_META: dict[str, dict[str, Any]] = {
    "claude-opus-4": {"provider": "Anthropic", "context": 200000, "tags": ["Flagship", "Reasoning", "Tools", "Cache 0.1x"], "desc": "最强深度推理与复杂代码架构模型"},
    "claude-sonnet-4": {"provider": "Anthropic", "context": 200000, "tags": ["Coding #1", "Vision", "Tools", "Cache 0.1x"], "desc": "Claude Code 与 Cursor 首选主力编程模型"},
    "claude-3-7-sonnet": {"provider": "Anthropic", "context": 200000, "tags": ["Thinking", "Vision", "Cache 0.1x"], "desc": "支持混合思考模式的均衡编程与分析模型"},
    "claude-3-5-sonnet": {"provider": "Anthropic", "context": 200000, "tags": ["Fast", "Vision", "Cache 0.1x"], "desc": "经典高性价比代码与长文本助手"},
    "claude-3-5-haiku": {"provider": "Anthropic", "context": 200000, "tags": ["Ultra-Fast", "Low-Cost", "Cache 0.1x"], "desc": "毫秒级首字响应的轻量高并发模型"},
    "gpt-4o": {"provider": "OpenAI", "context": 128000, "tags": ["Multimodal", "Vision", "Tools"], "desc": "全能多模态对话与结构化输出主力"},
    "gpt-4o-mini": {"provider": "OpenAI", "context": 128000, "tags": ["Ultra-Fast", "Low-Cost"], "desc": "极低成本高并发摘要、翻译与分类模型"},
    "gpt-4.1": {"provider": "OpenAI", "context": 1000000, "tags": ["1M Context", "Coding", "Tools"], "desc": "百万上下文精准指令遵循与代码工程模型"},
    "gpt-4.1-mini": {"provider": "OpenAI", "context": 1000000, "tags": ["1M Context", "Low-Cost"], "desc": "百万上下文轻量高性价比版本"},
    "o3": {"provider": "OpenAI", "context": 200000, "tags": ["Deep Reasoning", "Math", "Coding"], "desc": "深度链式推理旗舰模型，适合难题与科研"},
    "o3-mini": {"provider": "OpenAI", "context": 200000, "tags": ["Reasoning", "Fast"], "desc": "高性价比 STEM 与代码推理模型"},
    "o4-mini": {"provider": "OpenAI", "context": 200000, "tags": ["Reasoning", "Vision", "Fast"], "desc": "新一代轻量多模态推理模型"},
    "gemini-2.5-pro": {"provider": "Google", "context": 1000000, "tags": ["1M Context", "Reasoning", "Vision"], "desc": "百万上下文多模态推理与长代码库分析旗舰"},
    "gemini-2.5-flash": {"provider": "Google", "context": 1000000, "tags": ["1M Context", "Ultra-Fast", "Low-Cost"], "desc": "极速超低价百万上下文多模态模型"},
}


@router.get("/v1/pricing")
async def relay_public_pricing(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Public model directory & pricing table (USD per 1M tokens) for api.moliply.shop."""
    specs = pricing._load_prices(db)
    models_out = []
    for s in sorted(specs, key=lambda x: (x.protocol, x.model_pattern)):
        meta = _MODEL_META.get(s.model_pattern, {})
        models_out.append(
            {
                "model": s.model_pattern,
                "protocol": s.protocol,
                "provider": meta.get("provider") or s.protocol.title(),
                "context_length": meta.get("context", 128000),
                "tags": meta.get("tags", []),
                "description": meta.get("desc", "原生零畸变透传兼容模型"),
                "input_per_1m": float((s.input_per_1m * s.retail_multiplier).quantize(Decimal("0.0001"))),
                "output_per_1m": float((s.output_per_1m * s.retail_multiplier).quantize(Decimal("0.0001"))),
                "cache_write_per_1m": float((s.cache_write_per_1m * s.retail_multiplier).quantize(Decimal("0.0001"))),
                "cache_read_per_1m": float((s.cache_read_per_1m * s.retail_multiplier).quantize(Decimal("0.0001"))),
            }
        )
    return {
        "currency": "USD",
        "unit": "per_1m_tokens",
        "models": models_out,
    }


@router.get("/healthz")
async def relay_healthz() -> dict[str, Any]:
    return {"ok": True, "service": "moliply-relay"}


@router.get("/v1/models")
async def relay_list_models(request: Request, db: Session = Depends(get_db)) -> Response:
    api_key = accounting.authenticate_key(db, _extract_client_key(request))
    if api_key is None:
        return JSONResponse(
            adapters.protocol_error_response("openai", 401, "Invalid API key", "authentication_error"),
            status_code=401,
        )
    channels = db.query(RelayChannel).filter(RelayChannel.status == "ACTIVE").all()
    models: set[str] = set()
    for ch in channels:
        for m in ch.models_json or []:
            if "*" not in str(m):
                models.add(str(m))
    if not models:
        models = {p.model_pattern for p in pricing.DEFAULT_PRICES}
    return JSONResponse(
        {
            "object": "list",
            "data": [{"id": m, "object": "model", "owned_by": "moliply"} for m in sorted(models)],
        }
    )


@router.get("/v1/me/usage")
async def relay_self_usage(request: Request, db: Session = Depends(get_db)) -> Response:
    api_key = accounting.authenticate_key(db, _extract_client_key(request))
    if api_key is None:
        return JSONResponse(
            adapters.protocol_error_response("openai", 401, "Invalid API key", "authentication_error"),
            status_code=401,
        )
    agg = (
        db.query(
            func.count(RelayUsageLog.id),
            func.coalesce(func.sum(RelayUsageLog.input_tokens), 0),
            func.coalesce(func.sum(RelayUsageLog.output_tokens), 0),
            func.coalesce(func.sum(RelayUsageLog.cache_read_tokens), 0),
        )
        .filter(RelayUsageLog.api_key_id == api_key.id)
        .first()
    )
    remaining = max(Decimal("0"), Decimal(api_key.credit_limit_usd) - Decimal(api_key.used_usd))
    return JSONResponse(
        {
            "key_prefix": api_key.key_prefix,
            "status": api_key.status,
            "credit_limit_usd": float(api_key.credit_limit_usd),
            "used_usd": float(api_key.used_usd),
            "remaining_usd": float(remaining),
            "rpm_limit": api_key.rpm_limit,
            "requests_total": int(agg[0] or 0) if agg else 0,
            "input_tokens_total": int(agg[1] or 0) if agg else 0,
            "output_tokens_total": int(agg[2] or 0) if agg else 0,
            "cache_read_tokens_total": int(agg[3] or 0) if agg else 0,
        }
    )


@router.post("/v1/messages")
async def anthropic_messages(request: Request, db: Session = Depends(get_db)) -> Response:
    return await _proxy_request(request, db, protocol="anthropic", upstream_path="/v1/messages")


@router.post("/v1/messages/count_tokens")
async def anthropic_count_tokens(request: Request, db: Session = Depends(get_db)) -> Response:
    return await _proxy_request(request, db, protocol="anthropic", upstream_path="/v1/messages/count_tokens")


@router.post("/v1/chat/completions")
async def openai_chat_completions(request: Request, db: Session = Depends(get_db)) -> Response:
    return await _proxy_request(request, db, protocol="openai", upstream_path="/v1/chat/completions")


@router.post("/v1/responses")
async def openai_responses(request: Request, db: Session = Depends(get_db)) -> Response:
    return await _proxy_request(request, db, protocol="openai", upstream_path="/v1/responses")


@router.post("/v1/embeddings")
async def openai_embeddings(request: Request, db: Session = Depends(get_db)) -> Response:
    return await _proxy_request(request, db, protocol="openai", upstream_path="/v1/embeddings")


@router.post("/v1beta/models/{model_and_action:path}")
async def gemini_generate(model_and_action: str, request: Request, db: Session = Depends(get_db)) -> Response:
    model_name = model_and_action.split(":", 1)[0]
    is_stream = "stream" in model_and_action.lower()
    return await _proxy_request(
        request,
        db,
        protocol="gemini",
        upstream_path=f"/v1beta/models/{model_and_action}",
        model_hint=model_name,
        is_stream_hint=is_stream,
    )
