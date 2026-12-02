"use client";

import Link from "next/link";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Gem,
  Headphones,
  Layers3,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { LiveSupplyTelemetry } from "@/components/LiveSupplyTelemetry";
import { ProductCard } from "@/components/ProductCard";
import { ASSURANCES, BRAND, CATEGORY_CARDS } from "@/config/brand";
import { api } from "@/lib/api";
import type { Product, ProductsResponse } from "@/lib/types";

const CATEGORY_ICONS = {
  sparkles: Sparkles,
  layers: Layers3,
  gem: Gem,
  zap: Zap,
} as const;

const TONE_CLASS_MAP: Record<string, string> = {
  mint: "tone-mint",
  olive: "tone-olive",
  lilac: "tone-lilac",
  flame: "tone-flame",
};

const ASSURANCE_ICONS = {
  bolt: Zap,
  shield: ShieldCheck,
  pulse: Activity,
  headset: Headphones,
} as const;

function CausticsCanvas() {
  const ref = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const ctx = c.getContext("2d");
    if (!ctx) return;

    const bubbles = Array.from({ length: 32 }, (_, i) => ({
      x: ((i * 97) % 1000) / 1000,
      y: ((i * 163) % 1000) / 1000,
      r: 1.2 + (i % 4) * 1.1,
      sp: 0.0004 + (i % 5) * 0.00018,
    }));

    let t = 0;
    let raf = 0;

    const draw = () => {
      const w = (c.width = c.clientWidth || 1200);
      const h = (c.height = c.clientHeight || 700);
      ctx.clearRect(0, 0, w, h);

      for (let i = 0; i < 6; i++) {
        const cx = w * (0.22 + i * 0.11 + Math.sin(t * 0.7 + i) * 0.03);
        const grad = ctx.createLinearGradient(cx, 0, cx + Math.sin(t + i) * 90, h * 0.68);
        grad.addColorStop(0, "rgba(255, 255, 255, 0.22)");
        grad.addColorStop(0.5, "rgba(186, 238, 255, 0.08)");
        grad.addColorStop(1, "rgba(255, 255, 255, 0)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.moveTo(cx - 42, 0);
        ctx.lineTo(cx + 42, 0);
        ctx.lineTo(cx + 150 + Math.sin(t + i) * 40, h * 0.68);
        ctx.lineTo(cx - 150 + Math.sin(t + i) * 40, h * 0.68);
        ctx.closePath();
        ctx.fill();
      }

      bubbles.forEach((b, idx) => {
        b.y -= b.sp;
        if (b.y < 0) b.y = 1;
        const bx = (b.x + Math.sin(t * 1.4 + idx) * 0.01) * w;
        const by = b.y * h;
        ctx.beginPath();
        ctx.arc(bx, by, b.r, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(255, 255, 255, 0.45)";
        ctx.lineWidth = 0.9;
        ctx.stroke();
      });

      t += 0.012;
      raf = window.requestAnimationFrame(draw);
    };

    draw();
    return () => window.cancelAnimationFrame(raf);
  }, []);

  return <canvas ref={ref} className="pointer-events-none absolute inset-0 z-[1] h-full w-full opacity-65" />;
}

export default function HomePage() {
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api<ProductsResponse>("/api/v1/store/products?sort=popular&page_size=5")
      .then((data) => setProducts(data.items))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="overflow-hidden">
      {/* SECTION 0: 1:1 MOLIPLY.COM SUNLIT SHALLOW-WATER ICE-BLUE HERO */}
      <section className="hero-wrap">
        <CausticsCanvas />

        <div className="relative z-[2] mx-auto max-w-[1060px] text-center animate-fade-up">
          <span
            className="label-mono mb-5 inline-flex items-center gap-2 rounded-full border border-current px-3.5 py-1.5"
            style={{ color: "inherit", background: "rgba(255,255,255,0.28)" }}
          >
            YOUR DIGITAL MEMBERSHIP HUB · 24/7
          </span>

          <h1 className="page-title" style={{ color: "inherit" }}>
            让优质数字服务，触手可及。
          </h1>

          <p
            className="mx-auto mt-5 max-w-[740px] text-balance text-[17px] leading-relaxed sm:text-[18.5px]"
            style={{ color: "inherit", opacity: 0.84 }}
          >
            全球数字订阅与生产力工具，一站式选购。从下单到交付，简单、透明、快捷。
          </p>

          <div className="mt-7 flex flex-wrap items-center justify-center gap-2.5">
            <Link href="/products" className="btn-primary">
              <span>立即选购</span>
              <ArrowUpRight size={16} />
            </Link>
            <Link href="/redeem" className="btn-secondary">
              <span>进入自助充能中心</span>
              <ArrowRight size={15} />
            </Link>
            <a href={BRAND.gatewayUrl} target="_blank" rel="noreferrer" className="btn-secondary">
              <span>API 统一网关</span>
              <ArrowUpRight size={15} />
            </a>
          </div>

          <div
            className="label-mono mt-4"
            style={{ color: "inherit", opacity: 0.68 }}
          >
            {BRAND.subtitle} · 24H AUTO-DELIVERY · MOLIPLY ECOSYSTEM
          </div>
        </div>

        {/* Embedded Frosted Lagoon Showcase Shell (1:1 Solais App Card) */}
        <div className="hero-app-shell">
          <div className="flex flex-wrap items-center justify-between gap-3 px-2 pb-3.5 pt-1">
            <div className="flex items-center gap-2.5">
              <strong className="text-[14.5px] font-semibold">MOLIPLY</strong>
              <span className="label-mono rounded-full border border-[var(--ink)] px-2.5 py-0.5 text-[11px] text-[var(--ink)]">
                moliply.shop × moliply.com
              </span>
            </div>
            <div className="flex items-center gap-3">
              <span className="label-mono">24/7 AUTO FULFILLMENT · INSTANT CODE</span>
              <Link href="/redeem" className="menu-pill px-3 py-1.5 text-xs">
                激活码核销 →
              </Link>
            </div>
          </div>

          <div className="hero-showcase-inner grid items-stretch gap-5 rounded-[24px] p-5 sm:p-7 md:grid-cols-[1.08fr_0.92fr]">
            <div className="flex flex-col justify-between">
              <div className="hero-showcase-subcard overflow-hidden rounded-[18px] border p-2 shadow-sm">
                <img
                  src="/characters/hero-banner.webp"
                  alt="MOLIPLY Ecosystem"
                  className="aspect-[16/9] w-full rounded-[13px] object-cover"
                />
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--line)] pt-3.5">
                <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-[12.5px] font-medium text-[var(--ink-2)]">
                  {ASSURANCES.map((item) => {
                    const Icon = ASSURANCE_ICONS[item.icon as keyof typeof ASSURANCE_ICONS] || ShieldCheck;
                    return (
                      <span key={item.title} className="inline-flex items-center gap-1.5">
                        <Icon size={13} className="text-[var(--status-good)]" />
                        {item.title}
                      </span>
                    );
                  })}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2.5">
              {[
                { label: "Claude Pro", sub: "独享 / 代充", img: "/characters/claude.webp", href: "/products?category=AI_MEMBERSHIP" },
                { label: "ChatGPT Plus", sub: "免密充能", img: "/characters/gpt.webp", href: "/products?category=AI_MEMBERSHIP" },
                { label: "Gemini Adv", sub: "2TB 家庭组", img: "/characters/gemini.webp", href: "/products?category=AI_MEMBERSHIP" },
              ].map((unit) => (
                <Link
                  key={unit.label}
                  href={unit.href}
                  className="hero-showcase-subcard group flex flex-col justify-between rounded-[18px] border p-2.5 transition hover:-translate-y-1"
                >
                  <div className="hero-showcase-art flex aspect-[4/4.5] items-center justify-center overflow-hidden rounded-[12px] p-1.5">
                    <img
                      src={unit.img}
                      alt={unit.label}
                      className="h-full w-full object-contain transition duration-300 group-hover:scale-105"
                    />
                  </div>
                  <div className="mt-2.5 px-0.5">
                    <div className="font-mono text-[12px] font-medium text-[var(--ink)]">{unit.label}</div>
                    <div className="label-mono mt-0.5 text-[10px] text-[var(--status-good)]">{unit.sub}</div>
                  </div>
                </Link>
              ))}
            </div>
          </div>
        </div>

        {/* Hero Bottom Editorial Serif Marquee */}
        <div className="keep-light relative z-[2] pt-1 text-center text-[#F0FAFF]">
          <div className="label-mono" style={{ color: "rgba(240,250,255,0.68)" }}>
            ONE ECOSYSTEM ACROSS SUBSCRIPTIONS &amp; MULTI-MODEL API
          </div>
          <div
            className="mt-3.5 overflow-hidden"
            style={{
              WebkitMaskImage: "linear-gradient(90deg, transparent, #000 10%, #000 90%, transparent)",
              maskImage: "linear-gradient(90deg, transparent, #000 10%, #000 90%, transparent)",
            }}
          >
            <div className="flex w-max animate-marquee items-center gap-10 font-display text-[26px] text-[#F0FAFF]/90 sm:text-[36px]">
              {Array.from({ length: 2 }).map((_, loopIdx) => (
                <div key={loopIdx} className="flex items-center gap-10">
                  <span>ChatGPT Plus</span>
                  <i className="not-italic text-[0.65em] text-[#7DD3FC]">✳</i>
                  <span>Claude Pro</span>
                  <i className="not-italic text-[0.65em] text-[#7DD3FC]">✳</i>
                  <span>Gemini Advanced</span>
                  <i className="not-italic text-[0.65em] text-[#7DD3FC]">✳</i>
                  <span>Cursor Pro</span>
                  <i className="not-italic text-[0.65em] text-[#7DD3FC]">✳</i>
                  <span>Midjourney</span>
                  <i className="not-italic text-[0.65em] text-[#7DD3FC]">✳</i>
                  <span>GitHub Copilot</span>
                  <i className="not-italic text-[0.65em] text-[#7DD3FC]">✳</i>
                  <span>MOLIPLY API</span>
                  <i className="not-italic text-[0.65em] text-[#7DD3FC]">✳</i>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 1: CRYSTALLINE CATEGORY BENTO */}
      <section className="container-page section-space pb-10">
        <div className="mb-9 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="eyebrow">EXPLORE BY CATEGORY</p>
            <h2 className="section-heading mt-2">探索数字服务</h2>
          </div>
          <Link href="/products" className="menu-pill">
            <span>查看全部分类</span>
            <ArrowUpRight size={14} />
          </Link>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {CATEGORY_CARDS.map((category, idx) => {
            const Icon = CATEGORY_ICONS[category.icon as keyof typeof CATEGORY_ICONS] || Sparkles;
            const toneCls = TONE_CLASS_MAP[category.tone] || "tone-mint";
            return (
              <Link
                key={category.key}
                href={category.href}
                className={`${toneCls} surface-hover group flex min-h-[224px] flex-col justify-between rounded-[28px] p-7`}
              >
                <div className="flex items-center justify-between">
                  <span className="flex h-11 w-11 items-center justify-center rounded-2xl border border-[#062338]/15 bg-white/55 text-[#062338]">
                    <Icon size={20} strokeWidth={1.8} />
                  </span>
                  <span className="label-mono text-[#062338]/60">{String(idx + 1).padStart(2, "0")}</span>
                </div>
                <div className="mt-6">
                  <h3 className="font-display text-[26px] font-semibold text-[#062338]">{category.title}</h3>
                  <p className="mt-1 text-[13.5px] text-[#062338]/75">{category.subtitle}</p>
                </div>
                <span className="mt-5 inline-flex items-center gap-1.5 text-[13px] font-medium text-[#062338]">
                  {category.key === "REDEEM" ? "立即前往" : "探索产品"}
                  <ArrowUpRight size={14} className="transition group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
                </span>
              </Link>
            );
          })}
        </div>
      </section>

      {/* SECTION 2: HOT PRODUCTS */}
      <section className="container-page section-space pt-6">
        <LiveSupplyTelemetry className="mb-8" />
        <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="eyebrow">HANDPICKED FOR YOU</p>
            <div className="mt-2 flex items-baseline gap-3">
              <h2 className="section-heading">热门补给</h2>
              <span className="hidden text-sm text-[var(--ink-3)] sm:inline">精选数字权益</span>
            </div>
          </div>
          <Link href="/products" className="menu-pill">
            <span>浏览全部商品</span>
            <ArrowUpRight size={14} />
          </Link>
        </div>

        {error ? (
          <div className="surface flex flex-col items-center justify-center gap-3 px-6 py-16 text-center">
            <p className="text-sm text-[var(--ink-2)]">商品列表暂时没有加载出来：{error}</p>
            <button type="button" onClick={load} className="btn-soft">重新加载</button>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
            {loading
              ? Array.from({ length: 5 }).map((_, index) => (
                  <div key={index} className="surface min-h-[230px] p-5">
                    <div className="skeleton h-14 w-14" />
                    <div className="skeleton mt-5 h-4 w-28" />
                    <div className="skeleton mt-2 h-3 w-36" />
                    <div className="skeleton mt-8 h-6 w-20" />
                  </div>
                ))
              : products.map((product) => <ProductCard key={product.id} product={product} />)}
          </div>
        )}
      </section>

      {/* SECTION 3: CONTINUITY BENTO */}
      <section className="container-page section-space pt-4">
        <div className="surface px-6 py-10 sm:px-11 sm:py-14">
          <div className="grid gap-10 lg:grid-cols-[0.95fr_1.05fr] lg:items-center">
            <div>
              <p className="eyebrow">BUILT FOR CONTINUITY</p>
              <h2 className="section-heading mt-3">
                一个入口，
                <br />
                补给所有生产力。
              </h2>
              <p className="mt-5 max-w-md text-[15.5px] leading-relaxed text-[var(--ink-2)]">
                从 AI 会员到开发工具与统一 API 网关，MOLIPLY 把分散的订阅与交付流程收拢到同一个 24 小时在线入口。
                支付后自动发货，激活码与充能进度全程可查，售后有据可依。
              </p>
              <div className="mt-7 flex flex-wrap gap-3">
                <Link href="/products" className="btn-primary">开始补给 →</Link>
                <Link href="/help" className="btn-secondary">查看帮助</Link>
              </div>
            </div>

            <div className="grid gap-3.5 sm:grid-cols-2">
              {ASSURANCES.map((item, index) => {
                const Icon = ASSURANCE_ICONS[item.icon as keyof typeof ASSURANCE_ICONS] || ShieldCheck;
                return (
                  <div key={item.title} className="surface-flat p-6">
                    <div className="flex items-center justify-between">
                      <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--panel)] text-[var(--status-good)]">
                        <Icon size={17} />
                      </span>
                      <span className="label-mono">{String(index + 1).padStart(2, "0")}</span>
                    </div>
                    <h3 className="mt-4 font-display text-[22px] font-semibold text-[var(--ink)]">{item.title}</h3>
                    <p className="mt-1.5 text-[13.5px] leading-relaxed text-[var(--ink-2)]">{item.desc}</p>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      {/* SECTION 4: CLOSING ATMOSPHERIC BANNER (1:1 MOLIPLY.COM) */}
      <section className="container-page pb-8">
        <div className="closing-banner">
          <div className="relative z-[2] max-w-[580px]">
            <div className="label-mono mb-3 text-[#7DD3FC]">READY TO RECHARGE</div>
            <h2 className="section-title text-[#F0FAFF]">让每一次续费，都更简单。</h2>
            <p className="mt-4 text-[16.5px] leading-relaxed text-[#F0FAFF]/82">
              24 小时自动交付，激活码免密核销。选好服务，剩下的交给 MOLIPLY。
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link
                href="/products"
                className="btn-main"
                style={{ background: "#F0FAFF", color: "#062338", borderColor: "#F0FAFF" }}
              >
                <span>立即选购</span>
                <ArrowUpRight size={16} />
              </Link>
              <Link
                href="/redeem"
                className="btn-line"
                style={{ color: "#F0FAFF", borderColor: "rgba(240,250,255,0.45)" }}
              >
                我有激活码
              </Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
