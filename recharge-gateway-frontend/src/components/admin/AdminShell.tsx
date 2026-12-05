"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowUpRight,
  Command,
  CreditCard,
  ExternalLink,
  KeyRound,
  LayoutDashboard,
  Loader2,
  LogOut,
  Menu,
  Package,
  PlugZap,
  ReceiptText,
  Search,
  ServerCog,
  Settings,
  Sparkles,
  TicketPercent,
  X,
  Zap,
} from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { BrandLogo } from "@/components/BrandLogo";
import { api, clearAdminToken } from "@/lib/api";

/**
 * Low-Entropy 5-Workspace Navigation (12 scattered links -> 5 cognitive pillars).
 * Sub-views within Merchandise (Products/Coupons) and Supply (Codes/Tasks/Claude/VCC/Upstream)
 * render cleanly in a contextual horizontal sub-tab strip instead of polluting the global sidebar.
 */
const WORKSPACES = [
  {
    key: "hub",
    href: "/admin",
    label: "关注台",
    hint: "待办异常 · 经营脉冲",
    icon: LayoutDashboard,
    match: (p: string) => p === "/admin",
  },
  {
    key: "orders",
    href: "/admin/orders",
    label: "订单与售后",
    hint: "发货 · 补发 · 秒级退吊",
    icon: ReceiptText,
    match: (p: string) => p.startsWith("/admin/orders"),
  },
  {
    key: "catalog",
    href: "/admin/products",
    label: "商品与优惠",
    hint: "货架库存 · 导号 · 优惠码",
    icon: Package,
    match: (p: string) => p.startsWith("/admin/products") || p.startsWith("/admin/coupons"),
  },
  {
    key: "supply",
    href: "/admin/codes",
    label: "履约与号池",
    hint: "卡密 · 任务 · Claude · VCC",
    icon: Zap,
    match: (p: string) =>
      p.startsWith("/admin/codes") ||
      p.startsWith("/admin/tasks") ||
      p.startsWith("/admin/claude") ||
      p.startsWith("/admin/cards") ||
      p.startsWith("/admin/channels"),
  },
  {
    key: "settings",
    href: "/admin/settings",
    label: "系统设置",
    hint: "收款 · 风控 · 通知 · 登录",
    icon: Settings,
    match: (p: string) => p.startsWith("/admin/settings"),
  },
] as const;

const CATALOG_TABS = [
  { href: "/admin/products", label: "商品货架与导号", icon: Package },
  { href: "/admin/coupons", label: "营销优惠码", icon: TicketPercent },
] as const;

const SUPPLY_TABS = [
  { href: "/admin/codes", label: "激活码库", icon: KeyRound },
  { href: "/admin/tasks", label: "自动充值任务", icon: Zap },
  { href: "/admin/claude", label: "Claude 号池", icon: Sparkles },
  { href: "/admin/cards", label: "自营 VCC 卡池", icon: CreditCard },
  { href: "/admin/channels/supplier", label: "上游代充对接", icon: PlugZap },
  { href: "/admin/channels", label: "通道熔断监控", icon: ServerCog },
] as const;

const QUICK_COMMANDS = [
  { label: "收款工作台（微信 / 支付宝 / Stripe / USDT）", tag: "设置", href: "/admin/settings?tab=payment" },
  { label: "订单超时、缺货策略与防刷风控", tag: "设置", href: "/admin/settings?tab=risk" },
  { label: "客服微信号、飞书机器人与快捷登录", tag: "设置", href: "/admin/settings?tab=notify" },
  { label: "自营 VCC 与 Hero-SMS 接码引擎参数", tag: "设置", href: "/admin/settings?tab=fulfillment&q=sms" },
  { label: "查看所有订单 / 售后退款吊销", tag: "订单", href: "/admin/orders" },
  { label: "商品上下架与批量导入成品号", tag: "商品", href: "/admin/products" },
  { label: "生成或导出 MOLI 激活码", tag: "履约", href: "/admin/codes" },
  { label: "排查充值任务与人工复核", tag: "履约", href: "/admin/tasks" },
  { label: "Claude 高权重号池状态", tag: "履约", href: "/admin/claude" },
  { label: "创建折扣优惠码", tag: "营销", href: "/admin/coupons" },
] as const;

type HealthState = {
  ready: boolean;
  attention: number;
  stockPending: number;
  manualReview: number;
  detail: string;
};

export async function jumpToRelayAdmin(): Promise<void> {
  try {
    const res = await api<{ url: string }>("/api/v1/admin/sso/relay-admin", { method: "POST" });
    window.open(res.url || "https://moliply.com/admin", "_blank", "noopener,noreferrer");
  } catch {
    window.open("https://moliply.com/admin", "_blank", "noopener,noreferrer");
  }
}

export function AdminShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState("");
  const [jumpingRelay, setJumpingRelay] = useState(false);
  const [health, setHealth] = useState<HealthState>({
    ready: true,
    attention: 0,
    stockPending: 0,
    manualReview: 0,
    detail: "正在同步状态…",
  });

  const activeWorkspace = WORKSPACES.find((w) => w.match(pathname));
  const inCatalog = pathname.startsWith("/admin/products") || pathname.startsWith("/admin/coupons");
  const inSupply =
    pathname.startsWith("/admin/codes") ||
    pathname.startsWith("/admin/tasks") ||
    pathname.startsWith("/admin/claude") ||
    pathname.startsWith("/admin/cards") ||
    pathname.startsWith("/admin/channels");

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      } else if (e.key === "Escape") {
        setCmdOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const [readyRes, metrics] = await Promise.all([
          fetch("/readyz").then((r) => r.ok).catch(() => false),
          api<{ attention_count: number; orders_stock_pending: number; tasks_manual_review: number }>(
            "/api/v1/admin/metrics",
          ).catch(() => null),
        ]);
        if (!active) return;
        const attention = metrics?.attention_count ?? 0;
        const stockPending = metrics?.orders_stock_pending ?? 0;
        const manualReview = metrics?.tasks_manual_review ?? 0;
        const detail = !readyRes
          ? "数据库或队列连接异常"
          : attention > 0
            ? `缺货待发 ${stockPending} · 待复核任务 ${manualReview}`
            : "零积压异常 · 自动履约正常";
        setHealth({ ready: readyRes, attention, stockPending, manualReview, detail });
      } catch {
        if (active) {
          setHealth({ ready: false, attention: 0, stockPending: 0, manualReview: 0, detail: "健康探针超时" });
        }
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 30_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  async function logout() {
    try {
      await api("/api/v1/admin/logout", { method: "POST" });
    } catch {
      // ignore
    }
    clearAdminToken();
    router.replace("/admin/login");
  }

  async function handleJumpRelay() {
    setJumpingRelay(true);
    try {
      await jumpToRelayAdmin();
    } finally {
      setJumpingRelay(false);
    }
  }

  const filteredCommands = useMemo(() => {
    const q = cmdQuery.trim().toLowerCase();
    if (!q) return QUICK_COMMANDS;
    return QUICK_COMMANDS.filter(
      (item) => item.label.toLowerCase().includes(q) || item.tag.toLowerCase().includes(q),
    );
  }, [cmdQuery]);

  function executeCommandSubmit(e: React.FormEvent) {
    e.preventDefault();
    const q = cmdQuery.trim();
    if (!q) return;
    setCmdOpen(false);
    setCmdQuery("");
    if (q.toUpperCase().startsWith("MOL") || q.includes("@")) {
      router.push(`/admin/orders?q=${encodeURIComponent(q)}`);
      return;
    }
    if (filteredCommands.length > 0) {
      router.push(filteredCommands[0].href);
      return;
    }
    router.push(`/admin/settings?q=${encodeURIComponent(q)}`);
  }

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="px-5 pb-4 pt-6">
        <div className="flex items-center justify-between">
          <BrandLogo tone="light" />
          <span className="rounded-full border border-sky-400/25 bg-sky-500/10 px-2 py-0.5 font-mono text-[10px] text-sky-300">
            .SHOP 商城
          </span>
        </div>
      </div>

      <nav className="flex-1 space-y-1.5 overflow-y-auto px-3 py-2" aria-label="后台主工作区">
        <p className="px-3 pb-1.5 text-[10px] font-medium uppercase tracking-[0.16em] text-slate-500">
          核心工作区 (5)
        </p>
        {WORKSPACES.map((ws) => {
          const Icon = ws.icon;
          const active = ws.match(pathname);
          const showBadge = ws.key === "hub" && health.attention > 0;
          return (
            <Link
              key={ws.key}
              href={ws.href}
              onClick={() => setMobileOpen(false)}
              className={`group flex items-center gap-3 rounded-xl px-3.5 py-3 transition ${
                active
                  ? "bg-sky-500/15 text-white shadow-[inset_0_0_0_1px_rgba(56,189,248,0.35)]"
                  : "text-slate-300 hover:bg-white/[0.04] hover:text-white"
              }`}
            >
              <span
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border transition ${
                  active
                    ? "border-sky-400/40 bg-sky-400/20 text-sky-300"
                    : "border-white/[0.08] bg-white/[0.03] text-slate-400 group-hover:text-slate-200"
                }`}
              >
                <Icon size={16} />
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-center justify-between gap-2">
                  <span className="text-[13px] font-semibold leading-none">{ws.label}</span>
                  {showBadge && (
                    <span className="rounded-full bg-amber-400 px-1.5 py-0.5 font-mono text-[10px] font-bold text-slate-950">
                      {health.attention}
                    </span>
                  )}
                </span>
                <span className="mt-1.5 block truncate text-[11px] text-slate-400">{ws.hint}</span>
              </span>
            </Link>
          );
        })}

        {/* Explicit Domain Separation Card: AI Gateway lives exclusively on moliply.com */}
        <div className="pt-4">
          <p className="px-3 pb-1.5 text-[10px] font-medium uppercase tracking-[0.16em] text-slate-500">
            跨站业务分流
          </p>
          <button
            type="button"
            onClick={() => void handleJumpRelay()}
            disabled={jumpingRelay}
            className="w-full rounded-2xl border border-cyan-400/20 bg-gradient-to-br from-cyan-500/[0.09] to-blue-600/[0.05] p-3.5 text-left transition hover:border-cyan-400/45"
          >
            <div className="flex items-center justify-between">
              <span className="font-mono text-[11px] font-semibold text-cyan-300">MOLIPLY.COM</span>
              {jumpingRelay ? (
                <Loader2 size={13} className="animate-spin text-cyan-300" />
              ) : (
                <ArrowUpRight size={14} className="text-cyan-300" />
              )}
            </div>
            <p className="mt-1 text-xs font-semibold text-slate-100">AI 网关独立后台</p>
            <p className="mt-1 text-[11px] leading-4 text-slate-400">
              模型通道、分组倍率与 API Key 对账已彻底分流至 .com 免密管理
            </p>
          </button>
        </div>
      </nav>

      <div className="border-t border-white/[0.07] px-4 py-3.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-200">
            <span
              className={`h-2 w-2 rounded-full ${
                !health.ready ? "bg-rose-400" : health.attention > 0 ? "bg-amber-400" : "bg-emerald-400"
              }`}
            />
            {!health.ready ? "连接异常" : health.attention > 0 ? `${health.attention} 项待处理` : "运行正常"}
          </div>
          <button
            type="button"
            onClick={() => void logout()}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] text-slate-400 hover:bg-white/[0.05] hover:text-rose-300"
            title="退出后台"
          >
            <LogOut size={12} />
            退出
          </button>
        </div>
        <p className="mt-1 truncate text-[11px] text-slate-400">{health.detail}</p>
      </div>
    </div>
  );

  return (
    <div className="admin-shell min-h-screen bg-[#060b14] text-slate-100">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-[256px] border-r border-white/[0.07] bg-[#080f1c] lg:block">
        {sidebar}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            type="button"
            aria-label="关闭菜单"
            className="absolute inset-0 bg-black/70 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative h-full w-[272px] border-r border-white/[0.08] bg-[#080f1c]">
            {sidebar}
          </aside>
        </div>
      )}

      <div className="lg:pl-[256px]">
        <header className="sticky top-0 z-30 border-b border-white/[0.07] bg-[#060b14]/90 backdrop-blur-xl">
          <div className="flex h-[62px] items-center justify-between gap-3 px-4 sm:px-7">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                className="flex h-9 w-9 items-center justify-center rounded-lg border border-white/10 text-slate-300 lg:hidden"
                aria-label="打开菜单"
              >
                <Menu size={17} />
              </button>
              <div className="flex items-center gap-2 text-xs">
                <span className="text-slate-400">商城控制面</span>
                <span className="text-slate-600">/</span>
                <span className="font-semibold text-white">{activeWorkspace?.label || "管理后台"}</span>
              </div>
            </div>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => setCmdOpen(true)}
                className="flex h-9 items-center gap-2.5 rounded-xl border border-white/[0.1] bg-white/[0.03] px-3 text-xs text-slate-300 transition hover:border-sky-400/40 hover:text-white sm:w-[270px]"
              >
                <Search size={14} className="text-slate-400" />
                <span className="flex-1 truncate text-left text-slate-400">搜订单、邮箱或任意配置项…</span>
                <kbd className="hidden rounded border border-white/10 bg-white/[0.05] px-1.5 py-0.5 font-mono text-[10px] text-slate-400 sm:inline-block">
                  ⌘K
                </kbd>
              </button>

              {health.attention > 0 && (
                <Link
                  href={health.stockPending > 0 ? "/admin/orders" : "/admin/tasks"}
                  className="hidden items-center gap-1.5 rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-xs font-medium text-amber-200 hover:bg-amber-400/20 md:inline-flex"
                >
                  <AlertTriangle size={13} />
                  <span>{health.attention} 项待办</span>
                </Link>
              )}

              <Link
                href="/"
                target="_blank"
                className="hidden h-9 items-center gap-1.5 rounded-xl border border-white/[0.1] bg-white/[0.03] px-3 text-xs text-slate-300 transition hover:border-white/25 hover:text-white sm:inline-flex"
              >
                <span>商城前台</span>
                <ExternalLink size={12} />
              </Link>
            </div>
          </div>

          {/* Contextual Low-Entropy Sub-Navigation Strip */}
          {inCatalog && (
            <div className="scrollbar-thin flex items-center gap-1.5 overflow-x-auto border-t border-white/[0.05] bg-[#080f1c]/80 px-4 py-2 sm:px-7">
              {CATALOG_TABS.map((tab) => {
                const Icon = tab.icon;
                const active = pathname === tab.href || pathname.startsWith(`${tab.href}/`);
                return (
                  <Link
                    key={tab.href}
                    href={tab.href}
                    className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                      active
                        ? "bg-sky-500/20 text-sky-200 shadow-[inset_0_0_0_1px_rgba(56,189,248,0.35)]"
                        : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-200"
                    }`}
                  >
                    <Icon size={13} />
                    {tab.label}
                  </Link>
                );
              })}
            </div>
          )}

          {inSupply && (
            <div className="scrollbar-thin flex items-center gap-1.5 overflow-x-auto border-t border-white/[0.05] bg-[#080f1c]/80 px-4 py-2 sm:px-7">
              {SUPPLY_TABS.map((tab) => {
                const Icon = tab.icon;
                const active =
                  tab.href === "/admin/channels"
                    ? pathname === "/admin/channels"
                    : pathname === tab.href || pathname.startsWith(`${tab.href}/`);
                return (
                  <Link
                    key={tab.href}
                    href={tab.href}
                    className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                      active
                        ? "bg-sky-500/20 text-sky-200 shadow-[inset_0_0_0_1px_rgba(56,189,248,0.35)]"
                        : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-200"
                    }`}
                  >
                    <Icon size={13} />
                    {tab.label}
                  </Link>
                );
              })}
            </div>
          )}
        </header>

        <main className="mx-auto max-w-[1380px] px-4 py-6 sm:px-7 sm:py-8">{children}</main>
      </div>

      {/* ⌘K Global Quick Jump & Order Lookup Palette */}
      {cmdOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 px-4 pt-[12vh] backdrop-blur-sm"
          onClick={() => setCmdOpen(false)}
        >
          <div
            className="w-full max-w-[540px] overflow-hidden rounded-2xl border border-white/15 bg-[#0b1424] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <form onSubmit={executeCommandSubmit} className="flex items-center gap-3 border-b border-white/10 px-4 py-3.5">
              <Command size={16} className="text-sky-400" />
              <input
                value={cmdQuery}
                onChange={(e) => setCmdQuery(e.target.value)}
                placeholder="输入订单号 (MOL...)、客户邮箱，或搜「微信 / Stripe / 风控 / 客服」…"
                className="flex-1 bg-transparent text-sm text-white outline-none placeholder:text-slate-500"
                autoFocus
              />
              <button
                type="button"
                onClick={() => setCmdOpen(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white"
              >
                <X size={15} />
              </button>
            </form>

            <div className="max-h-[320px] divide-y divide-white/[0.05] overflow-y-auto p-2">
              {cmdQuery.trim() && (cmdQuery.toUpperCase().startsWith("MOL") || cmdQuery.includes("@")) && (
                <button
                  type="button"
                  onClick={() => {
                    const q = cmdQuery.trim();
                    setCmdOpen(false);
                    setCmdQuery("");
                    router.push(`/admin/orders?q=${encodeURIComponent(q)}`);
                  }}
                  className="flex w-full items-center justify-between rounded-xl bg-sky-500/15 px-3.5 py-2.5 text-left text-xs text-sky-200"
                >
                  <span>🔍 直达订单查询：「{cmdQuery.trim()}」</span>
                  <span className="font-mono text-[10px]">回车跳转 ↵</span>
                </button>
              )}

              {filteredCommands.map((cmd) => (
                <button
                  key={cmd.href + cmd.label}
                  type="button"
                  onClick={() => {
                    setCmdOpen(false);
                    setCmdQuery("");
                    router.push(cmd.href);
                  }}
                  className="flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-left text-xs text-slate-200 transition hover:bg-white/[0.06]"
                >
                  <span>{cmd.label}</span>
                  <span className="rounded-md border border-white/10 bg-white/[0.04] px-2 py-0.5 text-[10px] text-slate-400">
                    {cmd.tag}
                  </span>
                </button>
              ))}

              <button
                type="button"
                onClick={() => {
                  setCmdOpen(false);
                  void handleJumpRelay();
                }}
                className="flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-left text-xs text-cyan-300 transition hover:bg-cyan-500/10"
              >
                <span>↗ 免密打开 MOLIPLY.COM AI 网关独立后台</span>
                <span className="rounded-md border border-cyan-400/25 bg-cyan-400/10 px-2 py-0.5 text-[10px]">
                  跨站网关
                </span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
