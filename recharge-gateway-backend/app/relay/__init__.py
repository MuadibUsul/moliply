"""Self-hosted transparent AI API relay gateway (`api.moliply.shop`).

Designed as a cohesive, zero-mutation pass-through data plane that supports
both commercial API key upstreams and OAuth/subscription reverse-proxy pools
while reusing MOLIPLY's PostgreSQL, Redis, AES-256-GCM crypto, commerce
fulfillment, refund-and-revoke, and Telegram/Webhook ops alerts.
"""

from __future__ import annotations
