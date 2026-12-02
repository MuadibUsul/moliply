"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowLeft,
  ArrowUpRight,
  Check,
  ChevronDown,
  Headphones,
  Minus,
  Plus,
  ShieldCheck,
  ShoppingBag,
  Zap,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { BrandTile } from "@/components/BrandTile";
import { useCart } from "@/lib/cart";
import { formatMoney, formatNumber, splitDescription } from "@/lib/format";
import { api } from "@/lib/api";
import type { Product } from "@/lib/types";

const FEATURE_ICONS = {
  bolt: Zap,
  pulse: Activity,
  shield: ShieldCheck,
  headset: Headphones,
} as const;

const TABS = [
  { key: "intro", label: "商品介绍" },
  { key: "usage", label: "使用流程" },
  { key: "faq", label: "常见问题" },
  { key: "warranty", label: "售后保障" },
] as const;

type ProductResponse = { product: Product };

export function ProductDetailClient({
  slug,
  initialProduct,
}: {
  slug: string;
  initialProduct: Product | null;
}) {
  const router = useRouter();
  const { addItem, openDrawer } = useCart();
  const [product, setProduct] = useState<Product | null>(initialProduct);
  const [loading, setLoading] = useState<boolean>(!initialProduct);
  const [error, setError] = useState<string | null>(null);
  const [variantId, setVariantId] = useState<number | null>(initialProduct?.variants[0]?.id ?? null);
  const [quantity, setQuantity] = useState(1);
  const [tab, setTab] = useState<(typeof TABS)[number]["key"]>("intro");
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  const load = useCallback(() => {
    if (!slug) return;
    setLoading(true);
    setError(null);
    api<ProductResponse>(`/api/v1/store/products/${encodeURIComponent(slug)}`)
      .then((data) => {
        setProduct(data.product);
        setVariantId(data.product.variants[0]?.id ?? null);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [slug]);

  useEffect(() => {
    if (initialProduct && initialProduct.slug === slug) {
      setProduct(initialProduct);
      setVariantId((prev) => prev ?? initialProduct.variants[0]?.id ?? null);
      setLoading(false);
      return;
    }
    load();
  }, [initialProduct, slug, load]);

  const variant = useMemo(
    () => product?.variants.find((item) => item.id === variantId) || product?.variants[0] || null,
    [product, variantId],
  );

  const currentPrice = variant?.price ?? product?.price ?? 0;
  const originalPrice = variant?.original_price ?? product?.original_price ?? null;
  const restocking =
    product?.purchasable === false ||
    (product?.purchasable === undefined &&
      product?.stock !== null &&
      product?.stock !== undefined &&
      product.stock <= 0);
  const onBackorder = product?.availability === "BACKORDER";
  const availabilityNote = restocking
    ? "暂时缺货"
    : onBackorder
      ? "自动发放 MOLI 激活码 · 专属通道保障"
      : null;

  function cartPayload() {
    if (!product) return null;
    return {
      productId: product.id,
      slug: product.slug,
      name: product.name,
      subtitle: product.subtitle,
      variantId: variant?.id ?? null,
      specLabel: variant?.label ?? "",
      price: currentPrice,
      originalPrice,
      logoKey: product.logo_key,
      brand: product.brand,
      deliveryType: product.delivery_type,
    };
  }

  function addToCart() {
    const payload = cartPayload();
    if (!payload) return;
    addItem(payload, quantity);
    openDrawer();
  }

  function buyNow() {
    if (!product) return;
    if (restocking) {
      router.push("/help#contact");
      return;
    }
    const search = new URLSearchParams({
      product: product.slug,
      qty: String(quantity),
    });
    if (variant?.id) search.set("variant", String(variant.id));
    router.push(`/checkout?${search.toString()}`);
  }

  if (loading) {
    return (
      <div className="container-page pb-16 pt-28">
        <div className="grid gap-10 lg:grid-cols-2">
          <div className="surface aspect-square animate-pulse" />
          <div>
            <div className="skeleton h-4 w-32" />
            <div className="skeleton mt-6 h-12 w-80" />
            <div className="skeleton mt-3 h-6 w-56" />
            <div className="skeleton mt-8 h-10 w-40" />
            <div className="skeleton mt-8 h-12 w-full" />
            <div className="skeleton mt-3 h-12 w-full" />
          </div>
        </div>
      </div>
    );
  }

  if (error || !product) {
    return (
      <div className="container-page flex flex-col items-center py-28 text-center">
        <p className="text-sm text-[var(--ink-2)]">{error || "商品不存在或已下架"}</p>
        <div className="mt-5 flex gap-3">
          <button type="button" onClick={load} className="btn-soft">重新加载</button>
          <Link href="/products" className="btn-secondary">返回商品列表</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="container-page pb-16 pt-28">
      <div className="flex flex-wrap items-center gap-2 text-[11.5px] text-[var(--ink-3)]">
        <Link href="/" className="hover:text-[var(--ink)]">首页</Link>
        <span>/</span>
        <Link href={`/products?category=${product.category}`} className="hover:text-[var(--ink)]">
          {product.category_label}
        </Link>
        <span>/</span>
        <span>{product.brand}</span>
        <span>/</span>
        <span className="text-[var(--ink)]">{product.name}</span>
      </div>

      <div className="mt-6 grid gap-8 md:grid-cols-[1.02fr_0.98fr] lg:gap-12">
        {/* Visual */}
        <div className="hero-showcase-inner relative overflow-hidden rounded-[28px] border border-[var(--line)] p-6 sm:p-8">
          <div className="relative flex min-h-[380px] flex-col items-center justify-center sm:min-h-[460px]">
            <div className="absolute h-[290px] w-[290px] rounded-full border border-[var(--line)] sm:h-[360px] sm:w-[360px]" />
            <div className="absolute h-[220px] w-[360px] rounded-[50%] border border-[var(--status-good)]/20 sm:h-[280px] sm:w-[440px]" />
            <BrandTile logoKey={product.logo_key} size={172} className="relative animate-float" />
            <h2 className="relative mt-8 text-center font-display text-[30px] font-semibold text-[var(--ink)]">{product.name}</h2>
            <p className="label-mono relative mt-2 text-[var(--ink-2)]">
              {product.brand} · {variant?.label && variant.label !== product.name ? variant.label : "DIGITAL SUPPLY"}
            </p>
          </div>

          {product.variants.length > 1 && (
            <div className="relative mt-2 flex items-center justify-center gap-2">
              {product.variants.map((item, index) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setVariantId(item.id)}
                  className={`flex h-8 w-8 items-center justify-center rounded-full border font-mono text-[11px] transition ${
                    variant?.id === item.id
                      ? "keep-light border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-ink)]"
                      : "border-[var(--line)] bg-[var(--panel)] text-[var(--ink)]"
                  }`}
                  aria-label={`选择规格 ${item.label}`}
                >
                  {index + 1}
                </button>
              ))}
            </div>
          )}

          <div className="relative mt-5 grid grid-cols-3 gap-2 text-center text-[11px] font-medium text-[var(--ink-2)]">
            <span className="rounded-full border border-[var(--line)] bg-[var(--panel)] px-2 py-2">24H 自动交付</span>
            <span className="rounded-full border border-[var(--line)] bg-[var(--panel)] px-2 py-2">状态可追踪</span>
            <span className="rounded-full border border-[var(--line)] bg-[var(--panel)] px-2 py-2">专业售后</span>
          </div>
        </div>

        {/* Purchase panel */}
        <div className="flex flex-col">
          <div className="flex flex-wrap items-center gap-2">
            <span className="eyebrow">{product.category_label} / 24H 自动交付</span>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {product.badge && <span className="badge-soft">{product.badge}</span>}
            {product.tags.slice(0, 3).map((tag) => (
              <span key={tag} className="badge">{tag}</span>
            ))}
          </div>

          <h1 className="mt-5 font-display text-[32px] font-semibold leading-tight tracking-tight text-[var(--ink)] sm:text-[40px]">
            {product.name}
            {variant?.label && variant.label !== product.name && (
              <>
                <br />
                <span className="text-[var(--ink-2)]">{variant.label}</span>
              </>
            )}
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-[var(--ink-2)]">{product.subtitle}</p>

          <div className="mt-6 flex items-end justify-between gap-4 border-b border-[var(--line)] pb-6">
            <div className="flex items-baseline gap-3">
              <span className="price text-[34px]">{formatMoney(currentPrice)}</span>
              {originalPrice && (
                <span className="text-sm text-[var(--ink-3)] line-through">{formatMoney(originalPrice)}</span>
              )}
            </div>
            <span className="pb-1 text-[11px] text-[var(--ink-3)]">已售 {formatNumber(product.sold_count)}+</span>
          </div>

          <div className="mt-6">
            <p className="mb-3 text-xs font-medium text-[var(--ink-2)]">选择服务规格</p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {product.variants.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setVariantId(item.id)}
                  className={`rounded-xl border px-4 py-3 text-left transition ${
                    variant?.id === item.id
                      ? "border-[var(--status-good)] bg-[var(--accent-soft)] shadow-[inset_0_0_0_1px_rgba(2,132,199,0.2)]"
                      : "border-[var(--line)] bg-[var(--panel)] hover:border-[var(--ink)]"
                  }`}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-[var(--ink)]">{item.label}</span>
                    <span className="font-mono text-[10.5px] text-[var(--ink-3)]">{formatMoney(item.price, 0)}</span>
                  </span>
                </button>
              ))}
            </div>
          </div>

          <div className="mt-6">
            <p className="mb-3 text-xs font-medium text-[var(--ink-2)]">交付形式</p>
            <div className="flex flex-wrap gap-2">
              <span className="inline-flex items-center gap-2 rounded-full border border-[var(--line)] bg-[var(--panel)] px-3.5 py-2 text-[11.5px] text-[var(--ink)]">
                <Check size={12} className="text-[var(--status-good)]" />
                {product.delivery_label}
              </span>
              <span className="inline-flex items-center gap-2 rounded-full border border-[var(--line)] bg-[var(--panel)] px-3.5 py-2 text-[11.5px] text-[var(--ink)]">
                <Check size={12} className="text-[var(--status-good)]" />
                {product.fulfillment_strategy === "RELAY_API_KEY"
                  ? "秒发 API Key · 即买即用"
                  : product.delivery_type === "ACTIVATION_CODE"
                    ? "免密自助充能"
                    : "付款后即时自动发货"}
              </span>
              {availabilityNote && (
                <span
                  className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-2 text-[11px] font-medium ${
                    restocking
                      ? "border-amber-500/30 bg-amber-500/10 text-amber-700"
                      : "border-[var(--status-good)]/30 bg-[var(--accent-soft)] text-[var(--status-good)]"
                  }`}
                >
                  {availabilityNote}
                </span>
              )}
            </div>
          </div>

          <div className="mt-7 flex items-center gap-3">
            <div className="flex h-12 items-center rounded-full border border-[var(--line)] bg-[var(--panel)] px-1">
              <button
                type="button"
                onClick={() => setQuantity((value) => Math.max(1, value - 1))}
                className="flex h-10 w-10 items-center justify-center rounded-full text-[var(--ink-2)] transition hover:bg-[var(--panel-2)] hover:text-[var(--ink)]"
                aria-label="减少数量"
              >
                <Minus size={14} />
              </button>
              <span className="w-7 text-center font-mono text-xs font-semibold text-[var(--ink)]">{quantity}</span>
              <button
                type="button"
                onClick={() => setQuantity((value) => Math.min(5, value + 1))}
                className="flex h-10 w-10 items-center justify-center rounded-full text-[var(--ink-2)] transition hover:bg-[var(--panel-2)] hover:text-[var(--ink)]"
                aria-label="增加数量"
              >
                <Plus size={14} />
              </button>
            </div>
            <span className="text-[11.5px] text-[var(--ink-3)]">单笔最多 5 件</span>
          </div>

          <div className="mt-4 grid gap-3 sm:grid-cols-[1.4fr_1fr]">
            <button type="button" onClick={buyNow} className="btn-primary w-full">
              {restocking ? "暂时缺货 · 咨询客服" : "立即购买"}
              {!restocking && <ArrowUpRight size={16} />}
            </button>
            <button type="button" onClick={addToCart} disabled={restocking} className="btn-secondary w-full">
              <ShoppingBag size={15} />
              加入购物车
            </button>
          </div>

          <div className="mt-5 flex flex-wrap gap-x-5 gap-y-2 text-[11px] text-[var(--ink-3)]">
            <span className="inline-flex items-center gap-1.5"><Zap size={12} className="text-[var(--status-good)]" /> 24 小时自动发货</span>
            <span className="inline-flex items-center gap-1.5"><ShieldCheck size={12} className="text-[var(--status-good)]" /> 专业售后</span>
            <span className="inline-flex items-center gap-1.5"><Activity size={12} className="text-[var(--status-good)]" /> 状态可追踪</span>
          </div>

          <div className="mt-6 rounded-2xl border border-[var(--line)] bg-[var(--panel)] px-4 py-3.5 text-[11.5px] leading-6 text-[var(--ink-2)]">
            {product.delivery_note}。{product.warranty}
          </div>
        </div>
      </div>

      {/* Detail tabs */}
      <div className="surface mt-12 overflow-hidden">
        <div className="scrollbar-thin flex overflow-x-auto border-b border-[var(--line)] px-4">
          {TABS.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setTab(item.key)}
              className={`relative shrink-0 px-4 py-4 text-xs font-medium transition ${
                tab === item.key ? "text-[var(--ink)]" : "text-[var(--ink-3)] hover:text-[var(--ink-2)]"
              }`}
            >
              {item.label}
              {tab === item.key && (
                <span className="absolute inset-x-4 bottom-0 h-0.5 rounded-full bg-[var(--status-good)]" />
              )}
            </button>
          ))}
        </div>

        <div className="p-5 sm:p-7">
          {tab === "intro" && (
            <div className="grid gap-8 lg:grid-cols-[1.1fr_0.9fr]">
              <div>
                <h3 className="text-sm font-semibold text-[var(--ink)]">产品说明</h3>
                <div className="mt-4 space-y-4 text-xs leading-7 text-[var(--ink-2)]">
                  {splitDescription(product.description).map((paragraph) => (
                    <p key={paragraph}>{paragraph}</p>
                  ))}
                </div>
                <div className="mt-5 flex flex-wrap gap-2">
                  {product.tags.map((tag) => (
                    <span key={tag} className="badge">{tag}</span>
                  ))}
                </div>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                {product.features.map((feature, index) => {
                  const Icon = FEATURE_ICONS[(feature.icon || "bolt") as keyof typeof FEATURE_ICONS] || Zap;
                  return (
                    <div key={`${feature.title}-${index}`} className="rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] p-4">
                      <Icon size={16} className="text-[var(--status-good)]" />
                      <p className="mt-3 text-xs font-semibold text-[var(--ink)]">{feature.title}</p>
                      <p className="mt-1.5 text-[11px] leading-5 text-[var(--ink-2)]">{feature.desc}</p>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {tab === "usage" && (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              {product.usage_steps.map((step, index) => (
                <div key={step} className="relative rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] p-4">
                  <span className="font-mono text-[10.5px] font-semibold text-[var(--status-good)]">STEP 0{index + 1}</span>
                  <p className="mt-3 text-[11.5px] leading-6 text-[var(--ink-2)]">{step}</p>
                </div>
              ))}
            </div>
          )}

          {tab === "faq" && (
            <div className="grid gap-2 lg:grid-cols-2">
              {product.faq.map((item, index) => (
                <div key={item.q} className="rounded-2xl border border-[var(--line)] bg-[var(--panel-2)]">
                  <button
                    type="button"
                    onClick={() => setOpenFaq(openFaq === index ? null : index)}
                    className="flex w-full items-center justify-between gap-4 px-4 py-3.5 text-left"
                  >
                    <span className="text-xs font-medium text-[var(--ink)]">{item.q}</span>
                    <ChevronDown
                      size={14}
                      className={`shrink-0 text-[var(--ink-3)] transition ${openFaq === index ? "rotate-180" : ""}`}
                    />
                  </button>
                  {openFaq === index && (
                    <p className="border-t border-[var(--line)] px-4 py-3.5 text-[11.5px] leading-6 text-[var(--ink-2)]">
                      {item.a}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}

          {tab === "warranty" && (
            <div className="grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
              <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] p-5">
                <h3 className="text-sm font-semibold text-[var(--ink)]">售后保障说明</h3>
                <p className="mt-3 text-xs leading-7 text-[var(--ink-2)]">{product.warranty}</p>
                <p className="mt-2 text-xs leading-7 text-[var(--ink-2)]">
                  {product.delivery_type === "ACTIVATION_CODE"
                    ? "本商品为 MOLI 代充激活码，保障充值到账；封号、自行修改账号安全设置或共享账号不在质保范围。"
                    : "本商品为独立成品号，不是代充；交付后请先登录确认。30 天内非买家原因出现掉订阅或封号，可按未使用天数补发或折算退款。"}
                </p>
                <p className="mt-2 text-xs leading-7 text-[var(--ink-2)]">
                  以下情况不在售后范围：自行修改密码、2FA、换绑邮箱/辅助邮箱、共享账号或频繁切换地区/网络；
                  官方服务器容量波动、模型暂不可用、地区限制、手机验证等非本站交付问题；违反服务商条款或法律法规导致的限制。
                </p>
                <p className="mt-2 text-xs leading-7 text-[var(--ink-2)]">
                  售后请提供订单编号、问题描述与截图。按剩余天数折算示例：30 天质保、使用 8 天，剩余价值 = 订单金额 × (30-8)/30，支付通道已产生费用不退。
                </p>
                <div className="mt-5 flex flex-wrap gap-2">
                  <Link href="/help#warranty" className="btn-soft">
                    查看完整售后政策
                    <ArrowUpRight size={13} />
                  </Link>
                  <Link href="/help#contact" className="btn-soft">
                    联系售后
                    <ArrowUpRight size={13} />
                  </Link>
                </div>
              </div>
              <div className="grid gap-3">
                <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] p-4">
                  <p className="text-xs font-semibold text-[var(--ink)]">交付记录可查</p>
                  <p className="mt-1.5 text-[11px] leading-5 text-[var(--ink-2)]">订单详情保留每一份交付内容与核销状态。</p>
                </div>
                <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] p-4">
                  <p className="text-xs font-semibold text-[var(--ink)]">失败自动回退</p>
                  <p className="mt-1.5 text-[11px] leading-5 text-[var(--ink-2)]">可恢复的充值失败会自动释放激活码，可安全重试。</p>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="mt-6 flex items-center justify-between">
        <Link href="/products" className="link-arrow">
          <ArrowLeft size={13} />
          返回商品列表
        </Link>
        <Link href="/redeem" className="link-arrow">
          前往自助充能中心
          <ArrowUpRight size={13} />
        </Link>
      </div>
    </div>
  );
}
