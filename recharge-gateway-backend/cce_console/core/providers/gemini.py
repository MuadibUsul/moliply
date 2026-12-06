"""Google Gemini AI Pro / Ultra provider driver.

Deliberately signs into an *imported existing Google account* rather than
attempting fresh Google account creation (which faces aggressive device/SMS
gates). Once signed in inside the profile's persistent Camoufox identity:
  1. Warms up conversation history on `gemini.google.com/app`
  2. Attaches a VCC card on Google One (`one.google.com`)
  3. Drives the official Gemini CLI / Code-Assist OAuth PKCE flow to capture a
     refreshable `gemini_subscription` grant ready for one-click push into
     `moliply.com` (`owner-subscriptions`).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import random
import re
import secrets
from typing import Any
from urllib.parse import urlencode

import httpx

from core import subscribe, vcc_issuers, warmup
from core.crypto import encrypt_blob
from core.providers import CredentialCaptureOutcome
from core.signup import SignupOutcome

logger = logging.getLogger("cce.providers.gemini")

GOOGLE_SIGNIN_URL = "https://accounts.google.com/ServiceLogin?continue=https%3A%2F%2Fgemini.google.com%2Fapp"
GEMINI_APP_URL = "https://gemini.google.com/app"
GOOGLE_ONE_PLANS_URL = "https://one.google.com/explore-plan/gemini-advanced"

GEMINI_OAUTH_AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
GEMINI_OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
GEMINI_AUTHCODE_REDIRECT = "https://codeassist.google.com/authcode"
GEMINI_CODE_ASSIST_BASE = "https://cloudcode-pa.googleapis.com/v1internal"
GEMINI_SCOPES = (
    "https://www.googleapis.com/auth/cloud-platform "
    "https://www.googleapis.com/auth/userinfo.email "
    "https://www.googleapis.com/auth/userinfo.profile"
)
# Official public Gemini CLI OAuth client ID (overridable via env)
DEFAULT_GEMINI_CLI_CLIENT_ID = os.environ.get(
    "GEMINI_SUBSCRIPTION_CLIENT_ID",
    "681255809395-oo8ft2oprdrnp9e3aqf6av3hmdib135j.apps.googleusercontent.com",
)

GOOGLE_HUMAN_GATES = (
    "2-step verification",
    "verify it's you",
    "verify it’s you",
    "check your phone",
    "confirm your recovery",
    "captcha",
    "unusual traffic",
    "scan the qr",
)

GEMINI_COMPOSERS = (
    'rich-textarea div[contenteditable="true"]',
    'div[contenteditable="true"][aria-label*="prompt"]',
    'div[contenteditable="true"]',
    "textarea",
)


async def _body_snippet(page: Any, limit: int = 2000) -> str:
    try:
        return (await page.inner_text("body"))[:limit]
    except Exception:  # noqa: BLE001
        return ""


class GeminiDriver:
    key = "gemini"
    label = "Gemini AI Pro / Ultra"

    async def signup_or_login(
        self,
        page: Any,
        *,
        email: str,
        password: str,
        gmail_app_password: str,
    ) -> SignupOutcome:
        """Sign into an existing imported Google account (never batch-creates fresh Gmails)."""
        try:
            await page.goto(GEMINI_APP_URL, wait_until="domcontentloaded", timeout=40_000)
        except Exception as exc:  # noqa: BLE001
            return SignupOutcome("retry", f"打开 gemini.google.com 失败：{exc}", email=email, retryable=True)
        await asyncio.sleep(3.0)

        body = await _body_snippet(page)
        if "accounts.google.com" not in page.url and "sign in" not in body.lower()[:300]:
            for sel in GEMINI_COMPOSERS[:2]:
                try:
                    if await page.locator(sel).count():
                        return SignupOutcome("created", "复用已有 Google Gemini 登录态", email=email, password=password, url=page.url)
                except Exception:  # noqa: BLE001
                    pass

        await page.goto(GOOGLE_SIGNIN_URL, wait_until="domcontentloaded", timeout=40_000)
        await asyncio.sleep(2.5)

        filled_email = await subscribe._fill_in_any_frame(
            page,
            ('input[type="email"]', 'input[name="identifier"]', '#identifierId'),
            email,
        )
        if not filled_email:
            return SignupOutcome("needs_human", "未找到 Google 账号输入框，需人工登录", email=email, url=page.url)

        await subscribe._click_in_any_frame(page, (r"^next$", r"^下一步$", r"^continue$"))
        await asyncio.sleep(3.0)

        body = await _body_snippet(page)
        if any(m in body.lower() for m in ("captcha", "couldn't sign you in", "browser or app may not be secure")):
            return SignupOutcome("needs_human", "Google 登录要求人机或安全确认，请人工完成后点继续", email=email, url=page.url)

        filled_pw = await subscribe._fill_in_any_frame(
            page,
            ('input[type="password"]', 'input[name="Passwd"]'),
            password,
        )
        if not filled_pw:
            return SignupOutcome("needs_human", "未出现 Google 密码输入框（可能需输入原账号密码或已触发验证），请人工完成一次登录", email=email, url=page.url)

        await subscribe._click_in_any_frame(page, (r"^next$", r"^下一步$", r"^sign in$"))
        await asyncio.sleep(4.0)

        body = await _body_snippet(page)
        if any(m in body.lower() for m in GOOGLE_HUMAN_GATES):
            return SignupOutcome("needs_human", "Google 触发两步验证/设备确认，请在窗口内确认一次（后续将永久持久化 Cookie）", email=email, url=page.url)

        # Dismiss optional "Not now" recovery prompts
        await subscribe._click_in_any_frame(page, (r"^not now$", r"^skip$", r"^以后再说$"))
        await asyncio.sleep(2.5)

        if "gemini.google.com" in page.url or "myaccount.google.com" in page.url:
            return SignupOutcome("created", "Google 账号登录完成，Cookie 已固化", email=email, password=password, url=page.url)
        return SignupOutcome("needs_human", "Google 登录后停留在确认页，请人工点过后继续", email=email, url=page.url)

    async def run_warmup(self, page: Any, *, round_index: int = 1) -> dict[str, Any]:
        try:
            await page.goto(GEMINI_APP_URL, wait_until="domcontentloaded", timeout=35_000)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": f"打开 Gemini 失败：{exc}"}
        await asyncio.sleep(3.0)
        if "accounts.google.com" in page.url:
            return {"ok": False, "reason": "Google 登录态已失效，需重新验证"}

        prompt_pair = warmup.WARMUP_PROMPTS[(max(1, round_index) - 1) % len(warmup.WARMUP_PROMPTS)]
        for prompt in prompt_pair:
            typed = False
            for sel in GEMINI_COMPOSERS:
                try:
                    loc = page.locator(sel)
                    if await loc.count():
                        await loc.first.click(timeout=5_000)
                        await loc.first.fill(prompt)
                        typed = True
                        break
                except Exception:  # noqa: BLE001
                    continue
            if not typed:
                return {"ok": False, "reason": "未找到 Gemini 输入框"}
            await asyncio.sleep(random.uniform(0.9, 1.9))
            if not await subscribe._click_in_any_frame(page, (r"send message", r"^send$", r"^发送$")):
                await page.keyboard.press("Enter")
            await asyncio.sleep(random.uniform(8.0, 14.0))
        return {"ok": True, "round": round_index}

    async def run_subscribe(
        self,
        page: Any,
        *,
        card: dict[str, Any],
        plan: str = "pro",
        timeout: float = 180.0,
    ) -> subscribe.SubscribeOutcome:
        try:
            await page.goto(GOOGLE_ONE_PLANS_URL, wait_until="domcontentloaded", timeout=40_000)
        except Exception as exc:  # noqa: BLE001
            return subscribe.SubscribeOutcome("needs_human", f"打不开 Google One 升级页：{exc}", url=page.url)
        await asyncio.sleep(3.5)

        if "accounts.google.com" in page.url:
            return subscribe.SubscribeOutcome("needs_human", "会话失效，Google 账号未登录", url=page.url)

        clicked = await subscribe._click_in_any_frame(
            page,
            (r"start trial", r"get offer", r"subscribe", r"upgrade", r"get google one", r"开通", r"订阅"),
        )
        if not clicked:
            return subscribe.SubscribeOutcome("needs_human", "未找到 Google One AI Pro 订阅按钮（可能已订阅或地区限制）", url=page.url)
        await asyncio.sleep(4.0)

        # Google Pay iframe may show "Add credit or debit card" first
        await subscribe._click_in_any_frame(page, (r"add credit or debit card", r"add a card", r"添加信用卡或借记卡"))
        await asyncio.sleep(2.5)

        month, year = await subscribe._split_expiry(str(card.get("exp") or ""))
        gpay_card_selectors = (
            'input[name="cardnumber"]',
            'input[autocomplete="cc-number"]',
            'input[aria-label*="Card number"]',
        )
        if not await subscribe._fill_in_any_frame(page, gpay_card_selectors, str(card.get("pan") or "")):
            return subscribe.SubscribeOutcome("needs_human", "Google Pay 弹窗需人工确认或选择已有付款方式", url=page.url)

        await subscribe._fill_in_any_frame(
            page,
            ('input[name="exp-date"]', 'input[autocomplete="cc-exp"]', 'input[placeholder*="MM/YY"]'),
            f"{month}/{year}",
        )
        await subscribe._fill_in_any_frame(
            page,
            ('input[name="cvc"]', 'input[autocomplete="cc-csc"]', 'input[aria-label*="Security code"]'),
            str(card.get("cvv") or ""),
        )
        avs = vcc_issuers.billing_profile_for_zip(str(card.get("zip") or "97204"), str(card.get("holder") or ""))
        await subscribe._fill_in_any_frame(page, subscribe.NAME_SELECTORS, avs["holder_name"])
        await subscribe._fill_in_any_frame(page, subscribe.ZIP_SELECTORS, avs["zip"])
        await asyncio.sleep(1.0)

        await subscribe._click_in_any_frame(page, (r"save card", r"save", r"subscribe", r"buy", r"保存", r"订阅"))
        await asyncio.sleep(5.0)

        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            if subscribe._is_three_ds(page.url):
                return subscribe.SubscribeOutcome("needs_human", "发卡行要求 3DS 校验，需人工完成", url=page.url)
            body = (await _body_snippet(page, 2000)).lower()
            if any(m in body for m in ("declined", "transaction declined", "unavailable", "verify your payment")):
                return subscribe.SubscribeOutcome("needs_human", f"Google Pay 要求验证或拒付：{body[:120]}", url=page.url)
            if any(m in body for m in ("subscribed", "welcome to google one", "you're all set", "ai premium", "google ai pro")):
                return subscribe.SubscribeOutcome("subscribed", "Gemini Google AI Pro 订阅成功", url=page.url)
            await asyncio.sleep(4.0)

        return subscribe.SubscribeOutcome("needs_human", "Google One 提交后需人工确认最终订阅状态", url=page.url)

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
        """Drive Google Code-Assist PKCE OAuth inside the profile's browser and exchange/seal tokens."""
        profile = await db.get_profile(profile_id)
        if profile is None:
            return CredentialCaptureOutcome(False, "gemini", "profile 不存在")
        proxy_url = f"http://127.0.0.1:{profile['local_proxy_port']}"

        client_id = (os.environ.get("GEMINI_SUBSCRIPTION_CLIENT_ID") or DEFAULT_GEMINI_CLI_CLIENT_ID).strip()
        client_secret = (os.environ.get("GEMINI_SUBSCRIPTION_CLIENT_SECRET") or "").strip()
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
        state_tok = secrets.token_urlsafe(32)
        auth_url = f"{GEMINI_OAUTH_AUTHORIZE}?" + urlencode(
            {
                "client_id": client_id,
                "response_type": "code",
                "redirect_uri": GEMINI_AUTHCODE_REDIRECT,
                "scope": GEMINI_SCOPES,
                "access_type": "offline",
                "prompt": "consent",
                "state": state_tok,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )

        async def _drive_auth_code(active_page: Any) -> str:
            await active_page.goto(auth_url, wait_until="domcontentloaded", timeout=35_000)
            for _ in range(10):
                await asyncio.sleep(2.0)
                if "codeassist.google.com/authcode" in active_page.url:
                    break
                # Click account chooser or Continue / Allow
                if email:
                    await subscribe._click_in_any_frame(active_page, (re.escape(email),))
                await subscribe._click_in_any_frame(
                    active_page, (r"^continue$", r"^allow$", r"^sign in$", r"^继续$", r"^允许$")
                )
            body = await _body_snippet(active_page, 4000)
            match = re.search(r"(4/[0-9A-Za-z_-]{20,256})", f"{active_page.url}\n{body}")
            return match.group(1) if match else ""

        if page is not None:
            auth_code = await _drive_auth_code(page)
        elif context is not None:
            auth_code = await _drive_auth_code(await context.new_page())
        else:
            async with pool.acquire_context(profile_id) as owned_ctx:
                auth_code = await _drive_auth_code(await owned_ctx.new_page())

        if not auth_code:
            return CredentialCaptureOutcome(False, "gemini", "未能在浏览器自动拿到 Gemini CLI 授权码，请检查登录态")

        payload: dict[str, Any] = {
            "provider": "gemini",
            "relay_provider": "gemini",
            "email": email,
            "client_id": client_id,
            "authorization_code": auth_code,
            "code_verifier": verifier,
            "redirect_uri": GEMINI_AUTHCODE_REDIRECT,
            "scope": GEMINI_SCOPES,
        }
        has_refresh = False
        if client_secret:
            try:
                async with httpx.AsyncClient(proxy=proxy_url, timeout=15.0, trust_env=False) as client:
                    resp = await client.post(
                        GEMINI_OAUTH_TOKEN_URL,
                        data={
                            "grant_type": "authorization_code",
                            "code": auth_code,
                            "client_id": client_id,
                            "client_secret": client_secret,
                            "code_verifier": verifier,
                            "redirect_uri": GEMINI_AUTHCODE_REDIRECT,
                        },
                    )
                    if resp.is_success:
                        tok = resp.json()
                        payload["access_token"] = str(tok.get("access_token") or "")
                        payload["refresh_token"] = str(tok.get("refresh_token") or "")
                        payload["expires_in"] = int(tok.get("expires_in") or 3600)
                        has_refresh = bool(payload["refresh_token"])
                        if payload["access_token"]:
                            load = await client.post(
                                f"{GEMINI_CODE_ASSIST_BASE}:loadCodeAssist",
                                headers={"Authorization": f"Bearer {payload['access_token']}"},
                                json={"metadata": {"ideType": "GEMINI_CLI", "pluginType": "GEMINI"}},
                            )
                            if load.is_success:
                                ldata = load.json()
                                proj = ldata.get("cloudaicompanionProject")
                                if isinstance(proj, dict):
                                    proj = proj.get("id") or proj.get("name")
                                if isinstance(proj, str) and proj:
                                    payload["project"] = proj
            except Exception as exc:  # noqa: BLE001
                logger.warning("Gemini token exchange via proxy warning: %s", exc)

        sealed = encrypt_blob(
            json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            associated=profile_id.encode(),
        )
        await db.save_oauth_tokens(profile_id, sealed)
        await db.save_credentials(profile_id, sealed)
        return CredentialCaptureOutcome(
            ok=True,
            provider="gemini",
            message="已完成 Gemini OAuth 换票并入库" if has_refresh else "已捕获 Gemini OAuth 授权码并加密入库",
            has_refresh_token=has_refresh,
        )
