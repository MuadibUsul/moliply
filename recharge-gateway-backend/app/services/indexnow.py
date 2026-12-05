"""Non-blocking IndexNow ping helper for instant Bing / ChatGPT Search indexing."""

from __future__ import annotations

import logging
import threading
from urllib.parse import urlparse

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


def ping_urls(paths: list[str]) -> None:
    """Fire-and-forget IndexNow submission when ``INDEXNOW_KEY`` is configured."""
    key = (settings.indexnow_key or "").strip()
    if not key or not paths:
        return

    base = (settings.public_store_url or "https://moliply.shop").rstrip("/")
    host = urlparse(base).netloc
    if not host:
        return

    url_list = [f"{base}/{p.lstrip('/')}" for p in paths if p]
    payload = {
        "host": host,
        "key": key,
        "keyLocation": f"{base}/indexnow.txt",
        "urlList": url_list[:20],
    }

    def _send() -> None:
        try:
            with httpx.Client(timeout=4.0) as client:
                client.post("https://api.indexnow.org/indexnow", json=payload)
        except Exception:  # noqa: BLE001 - best-effort SEO ping
            logger.debug("IndexNow ping failed", exc_info=False)

    threading.Thread(target=_send, daemon=True).start()
