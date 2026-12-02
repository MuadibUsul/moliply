"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ArrowUpRight, Search, ShoppingBag } from "lucide-react";
import { useEffect, useState } from "react";
import { BrandLogo } from "@/components/BrandLogo";
import { BRAND, NAV_LINKS } from "@/config/brand";
import { useCart } from "@/lib/cart";

function navActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  if (href === "/products") return pathname === "/products";
  if (href.startsWith("/products?")) return false;
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function SiteHeader() {
  const pathname = usePathname();
  const router = useRouter();
  const { count, openDrawer } = useCart();
  const [megaOpen, setMegaOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [theme, setTheme] = useState<"light" | "dark">("light");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("moli_theme") === "dark" ? "dark" : "light";
      setTheme(saved);
      document.documentElement.setAttribute("data-theme", saved);
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    setMegaOpen(false);
    setSearchOpen(false);
  }, [pathname]);

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    try {
      window.localStorage.setItem("moli_theme", next);
    } catch {
      // ignore
    }
  }

  function submitSearch(event: React.FormEvent) {
    event.preventDefault();
    const value = query.trim();
    if (!value) return;
    setSearchOpen(false);
    setMegaOpen(false);
    router.push(`/products?q=${encodeURIComponent(value)}`);
  }

  return (
    <header className="notch-header">
      <svg className="notch-ear left" viewBox="0 0 50 50" aria-hidden="true">
        <path fill="currentColor" d="M0 0h50C22.4 0 0 22.4 0 50V0z" />
      </svg>
      <svg className="notch-ear right" viewBox="0 0 50 50" aria-hidden="true">
        <path fill="currentColor" d="M0 0h50C22.4 0 0 22.4 0 50V0z" />
      </svg>

      <div className="notch-bar">
        <BrandLogo />

        <nav className="notch-nav" aria-label="主导航">
          <button
            type="button"
            className="nav-word"
            aria-expanded={megaOpen}
            onClick={() => {
              setMegaOpen((v) => !v);
              setSearchOpen(false);
            }}
          >
            <span>数字服务</span>
            <span className="text-[11px] opacity-65">{megaOpen ? "▴" : "▾"}</span>
          </button>

          {NAV_LINKS.filter((l) => l.href !== "/").map((link) => (
            <Link
              key={link.label}
              href={link.href}
              className={`nav-word ${navActive(pathname, link.href) ? "active" : ""}`}
            >
              {link.label}
            </Link>
          ))}

          <a
            href={BRAND.gatewayUrl}
            target="_blank"
            rel="noreferrer"
            className="nav-word"
          >
            <span>API 网关</span>
            <ArrowUpRight size={13} className="opacity-70" />
          </a>
        </nav>

        <div className="flex items-center gap-2">
          <button
            type="button"
            className="menu-pill mobile-menu-btn"
            onClick={() => setMegaOpen((v) => !v)}
          >
            菜单 ▾
          </button>

          <button
            type="button"
            onClick={() => {
              setSearchOpen((v) => !v);
              setMegaOpen(false);
            }}
            className="round-btn"
            title="搜索商品"
            aria-label="搜索商品"
          >
            <Search size={15} />
          </button>

          <button
            type="button"
            onClick={toggleTheme}
            className="round-btn"
            title="切换浅水冰蓝 / 深潜暗色主题"
            aria-label="切换主题"
          >
            ◐
          </button>

          <button
            type="button"
            onClick={() => {
              setMegaOpen(false);
              setSearchOpen(false);
              openDrawer();
            }}
            className="round-btn relative"
            aria-label="购物车"
            title="购物车"
          >
            <ShoppingBag size={15} />
            {count > 0 && (
              <span className="keep-light absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#0284C7] px-1 font-mono text-[10px] font-medium text-white">
                {count > 99 ? "99+" : count}
              </span>
            )}
          </button>

          <Link href="/orders" className="btn-primary py-2.5 text-[13.5px]">
            <span>我的订单</span>
            <span>→</span>
          </Link>
        </div>
      </div>

      {searchOpen && (
        <form onSubmit={submitSearch} className="border-t border-[var(--line)] px-5 py-3.5">
          <div className="flex items-center gap-2">
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="搜索 ChatGPT、Claude、Gemini、Cursor、激活码..."
              className="field py-2 text-[13.5px]"
              autoFocus
              aria-label="搜索商品"
            />
            <button type="submit" className="btn-primary py-2.5 text-[13px]">
              搜索 →
            </button>
          </div>
        </form>
      )}

      {megaOpen && (
        <div className="mega-drawer">
          <Link href="/products?category=AI_MEMBERSHIP" onClick={() => setMegaOpen(false)} className="mega-item">
            <b className="block text-[15px] font-semibold text-[var(--ink)]">AI 会员与独享号</b>
            <span className="mt-0.5 block text-[12.5px] leading-snug text-[var(--ink-2)]">
              ChatGPT Plus、Claude Pro、Gemini Advanced 自动发货与代充
            </span>
          </Link>
          <Link href="/redeem" onClick={() => setMegaOpen(false)} className="mega-item">
            <b className="block text-[15px] font-semibold text-[var(--ink)]">免密自助充能中心</b>
            <span className="mt-0.5 block text-[12.5px] leading-snug text-[var(--ink-2)]">
              输入 MOLI 激活码，24 小时实时查看核销与充能进度
            </span>
          </Link>
          <a
            href={BRAND.gatewayUrl}
            target="_blank"
            rel="noreferrer"
            onClick={() => setMegaOpen(false)}
            className="mega-item"
          >
            <b className="flex items-center gap-1 text-[15px] font-semibold text-[var(--ink)]">
              MOLIPLY.COM API 网关 <ArrowUpRight size={14} />
            </b>
            <span className="mt-0.5 block text-[12.5px] leading-snug text-[var(--ink-2)]">
              多模型统一 API 网关、28+ 模型广场与 OpenRouter 级控制台
            </span>
          </a>
        </div>
      )}
    </header>
  );
}
