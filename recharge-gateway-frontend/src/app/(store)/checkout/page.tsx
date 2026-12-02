"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CreditCard,
  Eye,
  EyeOff,
  KeyRound,
  Minus,
  Plus,
  RefreshCw,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Tag,
  Trash2,
} from "lucide-react";
import { Suspense, useEffect, useMemo, useState } from "react";
import { BrandTile } from "@/components/BrandTile";
import { useCart, type CartItem } from "@/lib/cart";
import { api, getUserEmail, setUserEmail, setUserToken } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import type { BrandInfo, OrderCreateResult, Product } from "@/lib/types";

type CouponResult = { valid: boolean; code: string; discount: number; message: string };
type PaymentMethod = "wechat" | "alipay" | "stripe" | "crypto";
type RelayDeliveryMode = "auto_topup" | "new_key";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function PaymentMark({ method }: { method: PaymentMethod }) {
  if (method === "crypto") {
    return (
      <span className="pay-mark flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-amber-300 to-orange-500 text-lg font-bold text-slate-950">
        ₿
      </span>
    );
  }
  if (method === "stripe") {
    return (
      <span className="pay-mark flex h-9 w-9 items-center justify-center rounded-xl bg-[#635BFF] text-white">
        <CreditCard size={17} />
      </span>
    );
  }
  if (method === "wechat") {
    return (
      <span className="pay-mark flex h-9 w-9 items-center justify-center rounded-xl bg-[#07C160] text-sm font-bold text-white">
        微
      </span>
    );
  }
  return (
    <span className="pay-mark flex h-9 w-9 items-center justify-center rounded-xl bg-[#1677FF] text-sm font-bold text-white">
      支
    </span>
  );
}

function CheckoutContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { items, hydrated, clear, removeItem, setQuantity } = useCart();
  const [directItem, setDirectItem] = useState<CartItem | null>(null);
  const [directLoading, setDirectLoading] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPasswordField, setShowPasswordField] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [refCode, setRefCode] = useState("");
  const [couponInput, setCouponInput] = useState("");
  const [coupon, setCoupon] = useState<CouponResult | null>(null);
  const [couponLoading, setCouponLoading] = useState(false);
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("wechat");
  const [stripeEnabled, setStripeEnabled] = useState(true);
  const [stripeRate, setStripeRate] = useState(7.25);
  const [cryptoEnabled, setCryptoEnabled] = useState(false);
  const [cryptoCoins, setCryptoCoins] = useState<string[]>([]);
  const [relayDeliveryMode, setRelayDeliveryMode] = useState<RelayDeliveryMode>("auto_topup");
  const [agreed, setAgreed] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const directProductId = searchParams.get("product");
  const directVariantId = searchParams.get("variant");
  const rawDirectQty = Number(searchParams.get("qty"));
  const directQty = Number.isFinite(rawDirectQty) && rawDirectQty > 0
    ? Math.min(5, Math.max(1, Math.trunc(rawDirectQty)))
    : 1;

  useEffect(() => {
    api<BrandInfo>("/api/v1/brand")
      .then((data) => {
        setCryptoEnabled(data.crypto_enabled);
        setCryptoCoins(data.crypto_coins || []);
        if (data.stripe_enabled !== undefined) setStripeEnabled(data.stripe_enabled);
        if (data.stripe_cny_per_usd && data.stripe_cny_per_usd > 0) setStripeRate(data.stripe_cny_per_usd);
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    const savedEmail = getUserEmail();
    if (savedEmail) setEmail(savedEmail);
    const urlRef = searchParams.get("ref") || "";
    try {
      if (urlRef) {
        window.localStorage.setItem("moliply_ref_code", urlRef.trim().toUpperCase());
        setRefCode(urlRef.trim().toUpperCase());
      } else {
        const storedRef = window.localStorage.getItem("moliply_ref_code") || "";
        if (storedRef) setRefCode(storedRef);
      }
    } catch {
      if (urlRef) setRefCode(urlRef.trim().toUpperCase());
    }
  }, [searchParams]);

  useEffect(() => {
    if (!directProductId) {
      setDirectItem(null);
      return;
    }
    let cancelled = false;
    setDirectLoading(true);
    api<{ product: Product }>(`/api/v1/store/products/${encodeURIComponent(directProductId)}`)
      .then(({ product }) => {
        if (cancelled) return;
        const variants = product.variants;
        const selected =
          variants.find((item) => String(item.id) === String(directVariantId)) || variants[0] || null;
        setDirectItem({
          productId: product.id,
          slug: product.slug,
          name: product.name,
          subtitle: product.subtitle,
          variantId: selected?.id ?? null,
          specLabel: selected?.label ?? "",
          price: selected?.price ?? product.price,
          originalPrice: selected?.original_price ?? product.original_price,
          logoKey: product.logo_key,
          brand: product.brand,
          deliveryType: product.delivery_type,
          quantity: directQty,
        });
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => {
        if (!cancelled) setDirectLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [directProductId, directVariantId, directQty]);

  const displayItems = useMemo(() => (directItem ? [directItem] : items), [directItem, items]);
  const hasRelayApiItem = useMemo(
    () => displayItems.some((item) => item.slug?.startsWith("api-relay") || item.logoKey === "api"),
    [displayItems],
  );
  const subtotal = useMemo(
    () => displayItems.reduce((sum, item) => sum + item.price * item.quantity, 0),
    [displayItems],
  );
  const discount = coupon?.discount || 0;
  const total = Math.max(0.01, subtotal - discount);
  const estUsd = Math.max(0.5, total / stripeRate).toFixed(2);
  const isLoading =
    (!hydrated && !directItem) ||
    directLoading ||
    (Boolean(directProductId) && !directItem && !error);

  const availableMethods = useMemo<PaymentMethod[]>(() => {
    const list: PaymentMethod[] = ["wechat", "alipay"];
    if (stripeEnabled) list.push("stripe");
    if (cryptoEnabled) list.push("crypto");
    return list;
  }, [stripeEnabled, cryptoEnabled]);

  function updateQuantity(productId: number, variantId: number | null, quantity: number) {
    setCoupon(null);
    if (directItem) {
      const clamped = Math.min(5, Math.max(1, quantity));
      setDirectItem((current) => (current ? { ...current, quantity: clamped } : current));
      return;
    }
    setQuantity(productId, variantId, quantity);
  }

  function remove(productId: number, variantId: number | null) {
    setCoupon(null);
    removeItem(productId, variantId);
  }

  async function applyCoupon() {
    const code = couponInput.trim();
    if (!code) return;
    setCouponLoading(true);
    setError(null);
    try {
      const result = await api<CouponResult>("/api/v1/store/coupons/validate", {
        method: "POST",
        body: { code, amount: subtotal },
      });
      setCoupon(result);
    } catch (err) {
      setCoupon(null);
      setError((err as Error).message);
    } finally {
      setCouponLoading(false);
    }
  }

  async function submit() {
    setError(null);
    if (!EMAIL_RE.test(email.trim())) {
      setError("请填写正确的接收邮箱，订单与交付内容将关联到此账号");
      return;
    }
    if (password.trim() && password.length < 8) {
      setError("若自定义订单管理密码，至少需要 8 位");
      return;
    }
    if (!agreed) {
      setError("请先阅读并同意服务条款与售后政策");
      return;
    }
    if (!displayItems.length) {
      setError("订单中没有商品");
      return;
    }
    setSubmitting(true);
    try {
      const result = await api<OrderCreateResult>("/api/v1/store/orders", {
        method: "POST",
        body: {
          email: email.trim(),
          ...(password.trim() ? { password } : {}),
          items: displayItems.map((item) => ({
            product_id: item.productId,
            variant_id: item.variantId,
            quantity: item.quantity,
          })),
          coupon_code: coupon?.code || undefined,
          ref_code: refCode || undefined,
          payment_method: paymentMethod,
          relay_delivery_mode: relayDeliveryMode,
        },
      });
      setUserToken(result.user_token);
      setUserEmail(result.user_email);
      if (!directItem) clear();
      router.push(`/pay/${result.order.order_no}?provider=${paymentMethod}`);
    } catch (err) {
      const msg = (err as Error).message;
      if (msg.includes("密码")) {
        setShowPasswordField(true);
      }
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  }

  if (isLoading) {
    return (
      <div className="container-page pb-16 pt-28">
        <div className="skeleton h-10 w-56" />
        <div className="mt-8 grid gap-6 lg:grid-cols-[1.5fr_0.9fr]">
          <div className="space-y-4">
            <div className="surface h-48" />
            <div className="surface h-52" />
          </div>
          <div className="surface h-80" />
        </div>
      </div>
    );
  }

  if (!displayItems.length) {
    return (
      <div className="container-page flex flex-col items-center py-32 text-center">
        <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-[var(--line)] bg-[var(--panel)] text-[var(--ink-3)]">
          <ShoppingBag size={24} />
        </div>
        <h1 className="mt-5 font-display text-2xl font-semibold text-[var(--ink)]">购物车还是空的</h1>
        <p className="mt-2 text-sm text-[var(--ink-2)]">挑选需要的服务，支付后即可自动交付。</p>
        <Link href="/products" className="btn-primary mt-6">去选购 →</Link>
      </div>
    );
  }

  return (
    <div className="container-page pb-16 pt-28">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">SECURE CHECKOUT</p>
          <h1 className="mt-3 font-display text-[36px] font-bold tracking-tight text-[var(--ink)]">确认订单</h1>
          <p className="mt-3 text-sm text-[var(--ink-2)]">核对商品与交付信息，选择支付方式完成购买。</p>
        </div>
        <ol className="flex items-center gap-3 text-[11px] text-[var(--ink-3)]">
          <li className="flex items-center gap-2 font-medium text-[var(--status-good)]">
            <span className="flex h-5 w-5 items-center justify-center rounded-full border border-[var(--status-good)]/40 bg-[var(--accent-soft)] font-mono text-[10px]">
              1
            </span>
            确认订单
          </li>
          <li className="h-px w-8 bg-[var(--line)]" />
          <li className="flex items-center gap-2">
            <span className="flex h-5 w-5 items-center justify-center rounded-full border border-[var(--line)] font-mono text-[10px]">
              2
            </span>
            完成支付
          </li>
          <li className="h-px w-8 bg-[var(--line)]" />
          <li className="flex items-center gap-2">
            <span className="flex h-5 w-5 items-center justify-center rounded-full border border-[var(--line)] font-mono text-[10px]">
              3
            </span>
            自动交付
          </li>
        </ol>
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-[1.55fr_0.9fr]">
        <div className="space-y-4">
          <section className="surface p-5 sm:p-6">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[var(--ink)]">商品信息</h2>
              <span className="text-[11px] text-[var(--ink-3)]">
                共 {displayItems.reduce((sum, item) => sum + item.quantity, 0)} 件商品
              </span>
            </div>
            <div className="mt-4 divide-y divide-[var(--line)]">
              {displayItems.map((item) => (
                <div key={`${item.productId}-${item.variantId}`} className="flex gap-4 py-4 first:pt-0 last:pb-0">
                  <BrandTile logoKey={item.logoKey} size={52} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <p className="text-sm font-semibold text-[var(--ink)]">{item.name}</p>
                        <p className="mt-1 text-[11px] text-[var(--ink-2)]">
                          {item.specLabel} · {item.deliveryType === "ACTIVATION_CODE" ? "MOLI 激活码 · 自动发货" : "账密直发 · 自动发货"}
                        </p>
                      </div>
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 items-center rounded-full border border-[var(--line)] bg-[var(--panel-2)] px-1">
                          <button
                            type="button"
                            onClick={() => updateQuantity(item.productId, item.variantId, item.quantity - 1)}
                            className="flex h-6 w-6 items-center justify-center rounded-full text-[var(--ink-2)] hover:text-[var(--ink)]"
                            aria-label="减少数量"
                          >
                            <Minus size={12} />
                          </button>
                          <span className="w-5 text-center font-mono text-[11px] font-semibold text-[var(--ink)]">
                            {item.quantity}
                          </span>
                          <button
                            type="button"
                            onClick={() => updateQuantity(item.productId, item.variantId, item.quantity + 1)}
                            className="flex h-6 w-6 items-center justify-center rounded-full text-[var(--ink-2)] hover:text-[var(--ink)]"
                            aria-label="增加数量"
                          >
                            <Plus size={12} />
                          </button>
                        </div>
                        <span className="w-20 text-right font-mono text-sm font-semibold text-[var(--ink)]">
                          {formatMoney(item.price * item.quantity)}
                        </span>
                        {!directItem && (
                          <button
                            type="button"
                            onClick={() => remove(item.productId, item.variantId)}
                            className="text-[var(--ink-3)] transition hover:text-rose-500"
                            aria-label="移除商品"
                          >
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="surface p-5 sm:p-6">
            <h2 className="text-sm font-semibold text-[var(--ink)]">交付信息</h2>
            <div className="mt-5">
              <label htmlFor="email" className="mb-2 block text-[11.5px] font-medium text-[var(--ink-2)]">
                接收邮箱 / 登录账号 <span className="text-[var(--ink-3)]">（用于关联订单与交付内容）</span>
              </label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="name@example.com"
                className="field"
                autoComplete="email"
              />
            </div>

            {hasRelayApiItem && (
              <div className="mt-5 rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] p-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[var(--ink)]">
                    MOLIPLY.COM API 额度入账方式
                  </span>
                  <span className="label-mono text-[10px] text-[var(--status-good)]">.SHOP ⇄ .COM 实时互通</span>
                </div>
                <div className="mt-3 grid gap-2 sm:grid-cols-2">
                  <button
                    type="button"
                    onClick={() => setRelayDeliveryMode("auto_topup")}
                    className={`rounded-xl border p-3 text-left transition ${
                      relayDeliveryMode === "auto_topup"
                        ? "border-[var(--status-good)] bg-[var(--panel)] shadow-[inset_0_0_0_1px_rgba(2,132,199,0.2)]"
                        : "border-[var(--line)] bg-[var(--panel)]/60 hover:border-[var(--ink-3)]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--ink)]">
                        <RefreshCw size={12} className="text-[var(--status-good)]" />
                        续充同邮箱已有 Key（推荐）
                      </span>
                      {relayDeliveryMode === "auto_topup" && <Check size={13} className="text-[var(--status-good)]" />}
                    </div>
                    <p className="mt-1 text-[11px] leading-5 text-[var(--ink-2)]">
                      已有密钥则自动叠加额度，Claude Code / Cursor 免改环境变量；新客自动签发新 Key。
                    </p>
                  </button>

                  <button
                    type="button"
                    onClick={() => setRelayDeliveryMode("new_key")}
                    className={`rounded-xl border p-3 text-left transition ${
                      relayDeliveryMode === "new_key"
                        ? "border-[var(--status-good)] bg-[var(--panel)] shadow-[inset_0_0_0_1px_rgba(2,132,199,0.2)]"
                        : "border-[var(--line)] bg-[var(--panel)]/60 hover:border-[var(--ink-3)]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--ink)]">
                        <Sparkles size={12} className="text-[var(--status-good)]" />
                        新签发独立 API Key
                      </span>
                      {relayDeliveryMode === "new_key" && <Check size={13} className="text-[var(--status-good)]" />}
                    </div>
                    <p className="mt-1 text-[11px] leading-5 text-[var(--ink-2)]">
                      单独生成一枚全新的 <code className="font-mono">sk-moliply-...</code> 密钥，适合多项目或多成员隔离使用。
                    </p>
                  </button>
                </div>
              </div>
            )}

            <div className="mt-4">
              <button
                type="button"
                onClick={() => setShowPasswordField((v) => !v)}
                className="inline-flex items-center gap-1.5 text-[11.5px] font-medium text-[var(--status-good)] hover:opacity-85"
              >
                <KeyRound size={12} />
                {showPasswordField ? "收起订单密码（新客留空即可免密极速下单）" : "老客已有密码 / 自定义订单密码（选填）"}
              </button>
              {showPasswordField ? (
                <div className="mt-3">
                  <div className="relative">
                    <KeyRound size={15} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--ink-3)]" />
                    <input
                      id="order-password"
                      name="order_password"
                      type={showPassword ? "text" : "password"}
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      placeholder="新客可留空自动生成；老客请输入原密码（至少 8 位）"
                      className="field pl-10 pr-11"
                      autoComplete="current-password"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((value) => !value)}
                      className="absolute right-3 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center text-[var(--ink-3)] hover:text-[var(--ink)]"
                      aria-label={showPassword ? "隐藏密码" : "显示密码"}
                    >
                      {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                  <p className="mt-2 text-[11px] leading-5 text-[var(--ink-3)]">
                    忘记密码可在「我的订单」页使用邮箱 6 位验证码免密重置。
                  </p>
                </div>
              ) : (
                <p className="mt-1.5 text-[11px] leading-5 text-[var(--ink-2)]">
                  极速免密下单已开启：首次下单仅填邮箱即可支付并自动保持登录状态，随时在「我的订单」查看交付凭证。
                </p>
              )}
            </div>
            <div className="mt-5">
              <label htmlFor="coupon" className="mb-2 block text-[11.5px] font-medium text-[var(--ink-2)]">优惠码</label>
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Tag size={14} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--ink-3)]" />
                  <input
                    id="coupon"
                    value={couponInput}
                    onChange={(event) => setCouponInput(event.target.value)}
                    placeholder="输入优惠码（选填）"
                    className="field pl-10"
                  />
                </div>
                <button
                  type="button"
                  onClick={applyCoupon}
                  disabled={couponLoading || !couponInput.trim()}
                  className="btn-secondary px-5"
                >
                  {couponLoading ? "验证中" : "使用"}
                </button>
              </div>
              {coupon && (
                <p className="mt-2 flex items-center gap-1.5 text-[11.5px] font-medium text-[var(--status-good)]">
                  <Check size={12} /> {coupon.message}
                </p>
              )}
            </div>
          </section>

          <section className="surface p-5 sm:p-6">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-[var(--ink)]">支付方式</h2>
              <span className="text-[11px] text-[var(--ink-3)]">
                支持微信 / 支付宝{stripeEnabled ? " / 国际银行卡" : ""}{cryptoEnabled ? " / 加密货币" : ""}
              </span>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {availableMethods.map((method) => (
                <button
                  key={method}
                  type="button"
                  onClick={() => setPaymentMethod(method)}
                  className={`flex items-center gap-3 rounded-2xl border p-4 text-left transition ${
                    paymentMethod === method
                      ? "border-[var(--status-good)] bg-[var(--accent-soft)] shadow-[inset_0_0_0_1px_rgba(2,132,199,0.18)]"
                      : "border-[var(--line)] bg-[var(--panel)] hover:border-[var(--ink)]"
                  }`}
                >
                  <PaymentMark method={method} />
                  <span className="min-w-0 flex-1">
                    <span className="block text-xs font-semibold text-[var(--ink)]">
                      {method === "wechat"
                        ? "微信支付"
                        : method === "alipay"
                          ? "支付宝支付"
                          : method === "stripe"
                            ? "国际银行卡 / Apple Pay"
                            : "加密货币支付"}
                    </span>
                    <span className="mt-1 block truncate text-[10.5px] text-[var(--ink-2)]">
                      {method === "wechat"
                        ? "使用微信扫码支付"
                        : method === "alipay"
                          ? "使用支付宝扫码支付"
                          : method === "stripe"
                            ? `Visa · MasterCard · Apple Pay (约 $${estUsd} USD)`
                            : cryptoCoins.length
                              ? cryptoCoins.join(" · ")
                              : "USDT · USDC · BTC · ETH"}
                    </span>
                  </span>
                  <span
                    className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${
                      paymentMethod === method
                        ? "border-[var(--status-good)] bg-[var(--status-good)]"
                        : "border-[var(--line)]"
                    }`}
                  >
                    {paymentMethod === method && <Check size={10} className="text-white" />}
                  </span>
                </button>
              ))}
            </div>
          </section>
        </div>

        {/* Summary */}
        <aside className="sticky-summary">
          <div className="surface p-5 sm:p-6">
            <h2 className="text-sm font-semibold text-[var(--ink)]">订单摘要</h2>
            <div className="mt-5 space-y-3 text-xs">
              <div className="flex justify-between text-[var(--ink-2)]">
                <span>商品金额</span>
                <span className="font-mono text-[var(--ink)]">{formatMoney(subtotal)}</span>
              </div>
              <div className="flex justify-between text-[var(--ink-2)]">
                <span>优惠金额</span>
                <span className={`font-mono ${discount ? "text-[var(--status-good)]" : "text-[var(--ink-3)]"}`}>
                  -{formatMoney(discount)}
                </span>
              </div>
              <div className="flex justify-between text-[var(--ink-2)]">
                <span>交付方式</span>
                <span className="text-[var(--ink)]">自动发货</span>
              </div>
            </div>
            <div className="mt-5 flex items-end justify-between border-t border-[var(--line)] pt-5">
              <span className="text-xs font-medium text-[var(--ink-2)]">实付款</span>
              <div className="text-right">
                <span className="price text-[30px]">{formatMoney(total)}</span>
                {paymentMethod === "stripe" && (
                  <span className="block font-mono text-[10.5px] text-[var(--ink-3)]">约 ${estUsd} USD</span>
                )}
              </div>
            </div>

            {error && (
              <p className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-[11.5px] leading-5 text-rose-600">
                {error}
              </p>
            )}

            <button
              type="button"
              onClick={submit}
              disabled={submitting}
              className="btn-primary mt-5 w-full"
            >
              {submitting ? "正在创建订单..." : `立即支付 ${formatMoney(total)}`}
              {!submitting && <ArrowRight size={16} />}
            </button>

            <label className="mt-4 flex items-start gap-2 text-[11px] leading-5 text-[var(--ink-2)]">
              <input
                type="checkbox"
                checked={agreed}
                onChange={(event) => setAgreed(event.target.checked)}
                className="mt-1 h-3.5 w-3.5 accent-[#0284C7]"
              />
              <span>
                我已阅读并同意
                <Link href="/help#terms" className="font-medium text-[var(--ink)] hover:text-[var(--status-good)]">《服务条款》</Link>
                与
                <Link href="/help#warranty" className="font-medium text-[var(--ink)] hover:text-[var(--status-good)]">《售后政策》</Link>
              </span>
            </label>
          </div>

          <div className="mt-3 flex items-start gap-2 rounded-2xl border border-[var(--line)] bg-[var(--panel)] px-4 py-3 text-[11px] leading-5 text-[var(--ink-2)]">
            <ShieldCheck size={14} className="mt-0.5 shrink-0 text-[var(--status-good)]" />
            支付成功后，卡密或数字商品将自动发放至订单详情；使用下单邮箱和密码即可登录「我的订单」查看。
          </div>

          <Link href="/products" className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-2)] hover:text-[var(--ink)]">
            <ArrowLeft size={12} />
            继续选购
          </Link>
        </aside>
      </div>
    </div>
  );
}

export default function CheckoutPage() {
  return (
    <Suspense
      fallback={
        <div className="container-page pb-16 pt-28">
          <div className="skeleton h-10 w-56" />
          <div className="mt-8 grid gap-6 lg:grid-cols-[1.5fr_0.9fr]">
            <div className="surface h-64" />
            <div className="surface h-80" />
          </div>
        </div>
      }
    >
      <CheckoutContent />
    </Suspense>
  );
}
