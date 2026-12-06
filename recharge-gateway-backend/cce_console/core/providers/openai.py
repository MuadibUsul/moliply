"""OpenAI ChatGPT Plus / Pro provider driver.

Shares CCE's Camoufox fingerprint isolation, Sing-box residential egress,
Gmail OTP reader, and AVS-matched Stripe VCC card binding. Any anti-bot /
2FA / 3DS gate halts cleanly in ``needs_human`` for operator completion.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import logging
import os
import random
import re
from typing import Any

from core import subscribe, vcc_issuers, warmup
from core.crypto import encrypt_blob
from core.mail_reader import PROVIDER_SENDERS, GmailReader, MailError
from core.providers import CredentialCaptureOutcome
from core.signup import SignupOutcome

logger = logging.getLogger("cce.providers.openai")

CHATGPT_HOME_URL = "https://chatgpt.com/"
CHATGPT_PRICING_URL = "https://chatgpt.com/#pricing"
CHATGPT_SESSION_URL = "https://chatgpt.com/api/auth/session"
CHATGPT_BILLING_URL = "https://chatgpt.com/#settings/Subscription"

GATE_MARKERS = (
    "challenge",
    "arkose",
    "funcaptcha",
    "turnstile",
    "verify you are human",
    "two-factor",
    "authenticator",
)

COMPOSER_SELECTORS = (
    "#prompt-textarea",
    'div[contenteditable="true"]#prompt-textarea',
    'textarea[placeholder*="Message"]',
    'textarea[placeholder*="Ask anything"]',
    'div[contenteditable="true"]',
)

SEND_BUTTON_SELECTORS = (
    'button[data-testid="send-button"]',
    'button[aria-label*="Send"]',
)


def _has_human_gate(url: str, body: str = "") -> bool:
    haystack = f"{url} {body}".lower()
    return any(marker in haystack for marker in GATE_MARKERS)


async def _body_snippet(page: Any, limit: int = 1800) -> str:
    try:
        return (await page.inner_text("body"))[:limit]
    except Exception:  # noqa: BLE001
        return ""


class OpenAIDriver:
    key = "openai"
    label = "ChatGPT Plus / Pro"

    async def signup_or_login(
        self,
        page: Any,
        *,
        email: str,
        password: str,
        gmail_app_password: str,
    ) -> SignupOutcome:
        started_at = datetime.now(timezone.utc).replace(tzinfo=None)
        try:
            await page.goto(CHATGPT_HOME_URL, wait_until="domcontentloaded", timeout=45_000)
        except Exception as exc:  # noqa: BLE001
            return SignupOutcome("retry", f"打开 chatgpt.com 超时：{exc}", email=email, retryable=True)

        await asyncio.sleep(3.0)
        body = await _body_snippet(page)
        if _has_human_gate(page.url, body):
            return SignupOutcome("needs_human", "ChatGPT 触发人机/安全校验，请人工完成后点继续", email=email, url=page.url)

        # Check if already signed in inside persistent Camoufox profile
        for sel in COMPOSER_SELECTORS[:2]:
            try:
                if await page.locator(sel).count() and "log in" not in body.lower()[:400]:
                    return SignupOutcome("created", "复用已有 ChatGPT 登录会话", email=email, password=password, url=page.url)
            except Exception:  # noqa: BLE001
                pass

        # Click Sign up or Log in
        clicked_entry = await subscribe._click_in_any_frame(
            page, (r"^sign up$", r"sign up for free", r"^log in$", r"continue with email")
        )
        if not clicked_entry:
            return SignupOutcome("needs_human", "未找到 ChatGPT 登录/注册按钮，请人工确认页面状态", email=email, url=page.url)
        await asyncio.sleep(2.5)

        body = await _body_snippet(page)
        if _has_human_gate(page.url, body):
            return SignupOutcome("needs_human", "进入登录页时触发风控挑战，需人工完成", email=email, url=page.url)

        # Fill email
        filled_email = await subscribe._fill_in_any_frame(
            page,
            ('input[type="email"]', 'input[name="email"]', 'input[name="username"]', 'input[autocomplete="username"]'),
            email,
        )
        if not filled_email:
            return SignupOutcome("needs_human", "未找到 ChatGPT 邮箱输入框，需人工处理", email=email, url=page.url)

        await subscribe._click_in_any_frame(page, (r"^continue$", r"^next$"))
        await asyncio.sleep(2.5)

        # Fill password
        filled_pw = await subscribe._fill_in_any_frame(
            page,
            ('input[type="password"]', 'input[name="password"]', 'input[autocomplete*="password"]'),
            password,
        )
        if filled_pw:
            await subscribe._click_in_any_frame(page, (r"^continue$", r"^log in$", r"^sign up$"))
            await asyncio.sleep(3.5)

        body = await _body_snippet(page)
        if _has_human_gate(page.url, body):
            return SignupOutcome("needs_human", "提交密码后触发安全验证，需人工完成", email=email, url=page.url)

        # Handle 6-digit email OTP if prompted
        if any(k in body.lower() for k in ("check your inbox", "enter code", "verification code", "we sent a code")):
            if not gmail_app_password:
                return SignupOutcome("needs_human", "需要邮箱验证码，但未提供 Gmail 应用专用密码", email=email, url=page.url)
            reader = GmailReader(email, gmail_app_password, sender_filters=PROVIDER_SENDERS["openai"])
            try:
                found = await asyncio.to_thread(reader.wait_for_code, started_at, 120, 4.0)
            except MailError as exc:
                return SignupOutcome("needs_human", f"读取 OpenAI 邮箱验证码失败：{exc}", email=email, url=page.url)
            if not found:
                return SignupOutcome("needs_human", "等待 OpenAI 邮箱验证码超时，请人工填入", email=email, url=page.url)

            await subscribe._fill_in_any_frame(
                page,
                ('input[name="code"]', 'input[autocomplete="one-time-code"]', 'input[inputmode="numeric"]'),
                found.code,
            )
            await subscribe._click_in_any_frame(page, (r"^continue$", r"^verify$"))
            await asyncio.sleep(4.0)

        # Handle profile onboarding (Full name / Birthday) if new account
        body = await _body_snippet(page)
        if "tell us about you" in body.lower() or "birthday" in body.lower():
            await subscribe._fill_in_any_frame(page, ('input[name="name"]', 'input[placeholder*="Full name"]'), "Alex Carter")
            await subscribe._fill_in_any_frame(page, ('input[placeholder*="MM/DD/YYYY"]', 'input[name="birthday"]'), "05/14/1994")
            await subscribe._click_in_any_frame(page, (r"^continue$", r"^agree$", r"^done$"))
            await asyncio.sleep(3.0)

        if "chatgpt.com" in page.url and "auth" not in page.url.lower():
            return SignupOutcome("created", "ChatGPT 账号已就绪", email=email, password=password, url=page.url)
        return SignupOutcome("needs_human", "ChatGPT 注册/登录停在待确认页面，请人工收尾", email=email, url=page.url)

    async def run_warmup(self, page: Any, *, round_index: int = 1) -> dict[str, Any]:
        try:
            await page.goto(CHATGPT_HOME_URL, wait_until="domcontentloaded", timeout=35_000)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "reason": f"打开 ChatGPT 失败：{exc}"}
        await asyncio.sleep(2.5)
        body = await _body_snippet(page, 800)
        if "log in" in body.lower() and "sign up" in body.lower() and "/auth/" in page.url:
            return {"ok": False, "reason": "ChatGPT 登录态已失效，请人工补登"}

        prompt_pair = warmup.WARMUP_PROMPTS[(max(1, round_index) - 1) % len(warmup.WARMUP_PROMPTS)]
        for prompt in prompt_pair:
            typed = False
            for sel in COMPOSER_SELECTORS:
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
                return {"ok": False, "reason": "未找到 ChatGPT 对话输入框"}
            await asyncio.sleep(random.uniform(0.8, 1.8))
            sent = False
            for btn in SEND_BUTTON_SELECTORS:
                try:
                    b_loc = page.locator(btn)
                    if await b_loc.count():
                        await b_loc.first.click(timeout=5_000)
                        sent = True
                        break
                except Exception:  # noqa: BLE001
                    continue
            if not sent:
                await page.keyboard.press("Enter")
            await asyncio.sleep(random.uniform(8.0, 14.0))
        return {"ok": True, "round": round_index}

    async def run_subscribe(
        self,
        page: Any,
        *,
        card: dict[str, Any],
        plan: str = "plus",
        timeout: float = 180.0,
    ) -> subscribe.SubscribeOutcome:
        tier = "pro" if "pro" in (plan or "").lower() and "plus" not in (plan or "").lower() else "plus"
        # Note: default CCE plan string is "pro", which maps to ChatGPT Plus ($20) unless explicitly "gpt_pro" / "pro_200"
        if plan in {"pro", ""}:
            tier = "plus"
        elif plan in {"max_5x", "max_20x", "gpt_pro", "pro_200"}:
            tier = "pro"

        try:
            await page.goto(CHATGPT_PRICING_URL, wait_until="domcontentloaded", timeout=40_000)
        except Exception as exc:  # noqa: BLE001
            return subscribe.SubscribeOutcome("needs_human", f"打不开 ChatGPT 升级页：{exc}", url=page.url)
        await asyncio.sleep(3.0)

        labels = (
            (r"get pro", r"upgrade to pro")
            if tier == "pro"
            else (r"get plus", r"upgrade to plus", r"upgrade plan", r"upgrade")
        )
        if not await subscribe._click_in_any_frame(page, labels):
            return subscribe.SubscribeOutcome("needs_human", f"未找到 ChatGPT {tier.upper()} 升级按钮", url=page.url)
        await asyncio.sleep(4.0)

        if subscribe._is_three_ds(page.url):
            return subscribe.SubscribeOutcome("needs_human", "进入 3DS 验证，请人工处理", url=page.url)

        month, year = await subscribe._split_expiry(str(card.get("exp") or ""))
        if not await subscribe._fill_in_any_frame(page, subscribe.CARD_NUMBER_SELECTORS, str(card.get("pan") or "")):
            return subscribe.SubscribeOutcome("needs_human", "ChatGPT Stripe 结账页未找到卡号框", url=page.url)
        await subscribe._fill_in_any_frame(page, subscribe.EXPIRY_SELECTORS, f"{month}/{year}")
        await subscribe._fill_in_any_frame(page, subscribe.CVC_SELECTORS, str(card.get("cvv") or ""))

        avs = vcc_issuers.billing_profile_for_zip(str(card.get("zip") or "97204"), str(card.get("holder") or ""))
        await subscribe._fill_in_any_frame(page, subscribe.NAME_SELECTORS, avs["holder_name"])
        await subscribe._fill_in_any_frame(page, subscribe.LINE1_SELECTORS, avs["line1"])
        await subscribe._fill_in_any_frame(page, subscribe.CITY_SELECTORS, avs["city"])
        await subscribe._fill_in_any_frame(page, subscribe.ZIP_SELECTORS, avs["zip"])
        await asyncio.sleep(0.8)

        await subscribe._click_in_any_frame(page, subscribe.CHECKOUT_LABELS)
        await asyncio.sleep(4.0)

        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            if subscribe._is_three_ds(page.url):
                return subscribe.SubscribeOutcome("needs_human", "发卡行触发 3DS 校验，需人工输入验证码", url=page.url)
            body = (await _body_snippet(page, 2000)).lower()
            if any(m in body for m in ("declined", "card was declined", "insufficient funds")):
                return subscribe.SubscribeOutcome("failed", f"卡片被拒：{body[:120]}", url=page.url)
            if any(m in body for m in ("payment received", "welcome to plus", "welcome to pro", "you're subscribed", "subscription active")):
                return subscribe.SubscribeOutcome("subscribed", f"ChatGPT {tier.upper()} 订阅成功", url=page.url)
            await asyncio.sleep(4.0)
        return subscribe.SubscribeOutcome("needs_human", "提交支付后未检测到明确成功标识，请人工核实", url=page.url)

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
        async def _capture_from_page(active_page: Any) -> CredentialCaptureOutcome:
            await active_page.goto(CHATGPT_SESSION_URL, wait_until="domcontentloaded", timeout=25_000)
            raw = await active_page.inner_text("body")
            try:
                data = json.loads(raw)
            except ValueError:
                return CredentialCaptureOutcome(False, "openai", "未能从 /api/auth/session 解析 JSON 会话")
            access_token = str(data.get("accessToken") or "").strip()
            refresh_token = str(data.get("refreshToken") or "").strip()
            if not access_token:
                return CredentialCaptureOutcome(False, "openai", "当前浏览器会话无有效 ChatGPT accessToken")
            payload = {
                "provider": "openai",
                "relay_provider": "openai",
                "email": email,
                "access_token": access_token,
                "refresh_token": refresh_token,
                "expires_at": str(data.get("expires") or ""),
                "scope": "openid offline_access resource.invoke chatgpt.tokens.use.direct",
            }
            sealed = encrypt_blob(
                json.dumps(payload, separators=(",", ":")).encode("utf-8"),
                associated=profile_id.encode(),
            )
            await db.save_oauth_tokens(profile_id, sealed)
            # Also mark claude_credentials_enc sentinel so generic ready-stock queries recognize credential presence
            await db.save_credentials(profile_id, sealed)
            return CredentialCaptureOutcome(
                ok=True,
                provider="openai",
                message="已提取并加密保存 ChatGPT 会话凭证",
                has_refresh_token=bool(refresh_token),
            )

        if page is not None:
            return await _capture_from_page(page)
        if context is not None:
            new_p = await context.new_page()
            return await _capture_from_page(new_p)
        async with pool.acquire_context(profile_id) as owned_ctx:
            new_p = await owned_ctx.new_page()
            return await _capture_from_page(new_p)
