"""Universal multi-provider account drivers (Claude / OpenAI ChatGPT / Google Gemini).

Unifies the four provider-specific stages behind one clean contract while
keeping 100% of the anti-detect browser, Sing-box residential egress, VCC card
pool, and state-machine infrastructure shared:

  1. ``signup_or_login`` — create or sign into the target account inside the
     profile's persistent Camoufox identity (pausing cleanly in ``needs_human``
     whenever a CAPTCHA, 2FA, or device check appears).
  2. ``run_warmup`` — natural, human-paced conversation rounds across 2-3 days.
  3. ``run_subscribe`` — attach an AVS-matched VCC card to activate the paid tier.
  4. ``capture_credentials`` — seal CLI / OAuth tokens (`oauth_tokens_enc`) so
     the account can be pushed directly into `moliply.com` (`owner-subscriptions`)
     alongside its pinned residential proxy.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

SUPPORTED_PROVIDERS: tuple[str, ...] = ("claude", "openai", "gemini")

PROVIDER_ALIASES: dict[str, str] = {
    "claude": "claude",
    "anthropic": "claude",
    "openai": "openai",
    "chatgpt": "openai",
    "gpt": "openai",
    "gemini": "gemini",
    "google": "gemini",
}

RELAY_PROVIDER_KEY: dict[str, str] = {
    "claude": "anthropic",
    "openai": "openai",
    "gemini": "gemini",
}

PROVIDER_LABELS: dict[str, str] = {
    "claude": "Claude Pro / Max",
    "openai": "ChatGPT Plus / Pro",
    "gemini": "Gemini AI Pro / Ultra",
}


def normalize_provider(raw: str | None) -> str:
    key = (raw or "claude").strip().lower()
    resolved = PROVIDER_ALIASES.get(key)
    if resolved is None:
        raise ValueError(f"unsupported provider: {raw!r} (expected claude, openai, or gemini)")
    return resolved


@dataclass
class CredentialCaptureOutcome:
    ok: bool
    provider: str
    message: str = ""
    has_refresh_token: bool = False


class ProviderDriver(Protocol):
    key: str
    label: str

    async def signup_or_login(
        self,
        page: Any,
        *,
        email: str,
        password: str,
        gmail_app_password: str,
    ) -> Any: ...

    async def run_warmup(self, page: Any, *, round_index: int = 1) -> dict[str, Any]: ...

    async def run_subscribe(
        self,
        page: Any,
        *,
        card: dict[str, Any],
        plan: str = "pro",
    ) -> Any: ...

    async def capture_credentials(
        self,
        db: Any,
        pool: Any,
        profile_id: str,
        *,
        email: str,
        page: Any | None = None,
        context: Any | None = None,
    ) -> CredentialCaptureOutcome: ...


def get_driver(provider: str | None) -> ProviderDriver:
    norm = normalize_provider(provider)
    if norm == "claude":
        from core.providers.claude import ClaudeDriver

        return ClaudeDriver()
    if norm == "openai":
        from core.providers.openai import OpenAIDriver

        return OpenAIDriver()
    from core.providers.gemini import GeminiDriver

    return GeminiDriver()


__all__ = [
    "CredentialCaptureOutcome",
    "PROVIDER_LABELS",
    "RELAY_PROVIDER_KEY",
    "SUPPORTED_PROVIDERS",
    "ProviderDriver",
    "get_driver",
    "normalize_provider",
]
