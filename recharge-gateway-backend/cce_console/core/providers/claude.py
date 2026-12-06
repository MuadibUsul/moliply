"""Anthropic Claude provider driver (wraps battle-tested CCE modules + extracts OAuth tokens)."""

from __future__ import annotations

import io
import json
import tarfile
from typing import Any

from core.crypto import decrypt_blob, encrypt_blob
from core.providers import CredentialCaptureOutcome


def extract_claude_oauth_from_archive(archive_blob: bytes, *, profile_id: str) -> dict[str, Any] | None:
    """Decrypt a sealed `.claude` tar.gz blob and extract `claudeAiOauth` tokens if present."""
    raw_tar = decrypt_blob(archive_blob, associated=profile_id.encode())
    with tarfile.open(fileobj=io.BytesIO(raw_tar), mode="r:gz") as tar:
        for member in tar.getmembers():
            if not member.isfile():
                continue
            if member.name.endswith(".credentials.json") or member.name.endswith(".claude.json"):
                extracted = tar.extractfile(member)
                if extracted is None:
                    continue
                try:
                    data = json.loads(extracted.read().decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    continue
                oauth = data.get("claudeAiOauth") if isinstance(data, dict) else None
                if isinstance(oauth, dict) and oauth.get("refreshToken"):
                    expires_at_ms = oauth.get("expiresAt")
                    scopes = oauth.get("scopes")
                    scope_str = " ".join(scopes) if isinstance(scopes, list) else str(scopes or "user:inference user:profile")
                    return {
                        "provider": "claude",
                        "relay_provider": "anthropic",
                        "access_token": str(oauth.get("accessToken") or ""),
                        "refresh_token": str(oauth.get("refreshToken") or ""),
                        "expires_at_ms": expires_at_ms,
                        "scope": scope_str,
                    }
    return None


class ClaudeDriver:
    key = "claude"
    label = "Claude Pro / Max"

    async def signup_or_login(
        self,
        page: Any,
        *,
        email: str,
        password: str,
        gmail_app_password: str,
    ) -> Any:
        from core import signup

        return await signup.run_signup(
            page,
            email=email,
            password=password,
            gmail_app_password=gmail_app_password,
        )

    async def run_warmup(self, page: Any, *, round_index: int = 1) -> dict[str, Any]:
        from core import warmup

        return await warmup.run_warmup_session(page, round_index=round_index)

    async def run_subscribe(
        self,
        page: Any,
        *,
        card: dict[str, Any],
        plan: str = "pro",
    ) -> Any:
        from core import subscribe

        return await subscribe.run_subscribe(page, card=card, plan=plan)

    async def capture_credentials(
        self,
        db: Any,
        pool: Any,
        profile_id: str,
        *,
        email: str,
        page: Any | None = None,
        context: Any | None = None,
    ) -> CredentialCaptureOutcome:
        try:
            blob = await pool.sync_claude_cli_credentials(profile_id, email=email, context=context)
        except TypeError:
            blob = await pool.sync_claude_cli_credentials(profile_id, email=email)

        has_refresh = False
        try:
            oauth_dict = extract_claude_oauth_from_archive(blob, profile_id=profile_id)
            if oauth_dict is not None:
                oauth_dict["email"] = email
                sealed = encrypt_blob(
                    json.dumps(oauth_dict, separators=(",", ":")).encode("utf-8"),
                    associated=profile_id.encode(),
                )
                await db.save_oauth_tokens(profile_id, sealed)
                has_refresh = True
        except Exception:  # noqa: BLE001
            pass

        return CredentialCaptureOutcome(
            ok=True,
            provider="claude",
            message="已归档 Claude CLI 凭证并提取 OAuth Token" if has_refresh else "已归档 Claude CLI 凭证",
            has_refresh_token=has_refresh,
        )
