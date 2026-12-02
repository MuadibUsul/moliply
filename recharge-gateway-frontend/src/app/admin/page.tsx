"use client";

import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  CircleDollarSign,
  KeyRound,
  Loader2,
  Package,
  RefreshCw,
  Settings,
  Sparkles,
  TrendingUp,
  Upload,
  Zap,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { StatusBadge } from "@/components/StatusBadge";
import { api } from "@/lib/api";
import { handleAdminError } from "@/lib/admin";
import { formatDateTime, formatMoney, formatNumber } from "@/lib/format";
import type { AdminOverview } from "@/lib/types";

function channelDot(status: string) {
  if (status === "online") return "bg-emerald-400";
  if (status === "attention") return "bg-amber-400";
  return "bg-slate-600";
}

export default function AdminOverviewPage() {
  const [data, setData] = useState<AdminOverview | null>(null);
  const [days, setDays] = useState(12);
  const [loading, setLoading] = useState(true);
  const [recovering, setRecovering] = useState(false);
  const [recoverNote, setRecoverNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await api<AdminOverview>(`/api/v1/admin/overview?days=${days}`);
      setData(result);
    } catch (err) {
      setError(handleAdminError(err));
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    void load();
  }, [load]);

  async function runSelfHealing() {
    setRecovering(true);
    setRecoverNote(null);
    setError(null);
    try {
      await api("/api/v1/admin/automation/recover", { method: "POST" });
      setRecoverNote("已完成超时清理、死锁释放与缺货订单自动补发扫描");
      await load();
      window.setTimeout(() => setRecoverNote(null), 4000);
    } catch (err) {
      setError(handleAdminError(err));
    } finally {
      setRecovering(false);
    }
  }

  const maxTrend = Math.max(1, ...(data?.trend.map((item) => item.count) || [1]));

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <div className="skeleton h-16 w-full" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="admin-card h-28" />
          ))}
        </div>
        <div className="grid gap-4 xl:grid-cols-[1.4fr_0.9fr]">
          <div className="admin-card h-80" />
          <div className="admin-card h-80" />
        </div>
      </div>
    );
  }

  if (error && !data) {
    return (
      <div className="admin-card flex flex-col items-center gap-3 py-20 text-center">
        <p className="text-sm text-slate-300">{error}</p>
        <button type="button" onClick={() => void load()} className="btn-soft">
          重新加载
        </button>
      </div>
    );
  }

  const stats = data?.stats;
  const econ = data?.unit_economics;
  const stockPending = stats?.stock_pending_orders ?? 0;
  const manualReview = stats?.manual_review ?? 0;
  const totalAttention = stockPending + manualReview;

  return (
    <div className="space-y-5">
      {/* Header + Quick Shortcuts */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-white sm:text-[28px]">
            运营关注台
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            聚焦需人工介入的异常事项，常态化收款与自动发货无需干预。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/admin/products"
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.04] px-3 text-xs font-medium text-slate-200 transition hover:border-sky-400/40 hover:text-white"
          >
            <Upload size={13} className="text-sky-400" />
            导号 / 上架
          </Link>
          <Link
            href="/admin/codes"
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.04] px-3 text-xs font-medium text-slate-200 transition hover:border-sky-400/40 hover:text-white"
          >
            <KeyRound size={13} className="text-sky-400" />
            生成激活码
          </Link>
          <Link
            href="/admin/settings"
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.04] px-3 text-xs font-medium text-slate-200 transition hover:border-sky-400/40 hover:text-white"
          >
            <Settings size={13} className="text-sky-400" />
            快捷设置
          </Link>
          <select
            value={days}
            onChange={(event) => setDays(Number(event.target.value))}
            className="h-9 rounded-xl border border-white/10 bg-[#0a111e] px-3 text-xs text-slate-200 outline-none"
            aria-label="统计周期"
          >
            <option value={7}>近 7 天</option>
            <option value={12}>近 12 天</option>
            <option value={30}>近 30 天</option>
          </select>
          <button
            type="button"
            onClick={() => void load()}
            className="flex h-9 w-9 items-center justify-center rounded-xl border border-white/10 bg-white/[0.03] text-slate-300 hover:text-white"
            aria-label="刷新数据"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          </button>
        </div>
      </div>

      {/* LAYER 0: ATTENTION MECHANISM TRIAGE BANNER (Inbox Zero vs Actionable Alerts) */}
      {totalAttention > 0 ? (
        <div className="flex flex-col justify-between gap-4 rounded-2xl border border-amber-400/35 bg-amber-500/[0.09] p-4 sm:flex-row sm:items-center sm:px-5">
          <div className="flex items-start gap-3">
            <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-amber-400/20 text-amber-300">
              <AlertTriangle size={18} />
            </span>
            <div>
              <p className="text-sm font-semibold text-amber-100">
                当前有 {totalAttention} 项异常需要优先关注
              </p>
              <div className="mt-1.5 flex flex-wrap gap-3 text-xs text-amber-200/85">
                {stockPending > 0 && (
                  <Link href="/admin/orders?status=PAID" className="underline underline-offset-4 hover:text-white">
                    • {stockPending} 笔已付订单缺货待发 →
                  </Link>
                )}
                {manualReview > 0 && (
                  <Link href="/admin/tasks" className="underline underline-offset-4 hover:text-white">
                    • {manualReview} 个自动充值任务待人工复核 →
                  </Link>
                )}
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void runSelfHealing()}
            disabled={recovering}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-amber-400 px-4 py-2.5 text-xs font-semibold text-slate-950 transition hover:bg-amber-300 disabled:opacity-60"
          >
            {recovering ? <Loader2 size={14} className="animate-spin" /> : <Zap size={14} />}
            <span>{recovering ? "正在自愈扫描…" : "一键释放死锁并补发积压单"}</span>
          </button>
        </div>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-400/25 bg-emerald-500/[0.07] px-5 py-3.5">
          <div className="flex items-center gap-2.5 text-xs text-emerald-200">
            <CheckCircle2 size={16} className="shrink-0 text-emerald-400" />
            <span className="font-semibold">零积压异常（Inbox Zero）</span>
            <span className="text-emerald-200/75">· 所有已支付订单与自动充能任务均已正常流转</span>
          </div>
          <button
            type="button"
            onClick={() => void runSelfHealing()}
            disabled={recovering}
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-400/25 bg-emerald-400/10 px-3 py-1.5 text-[11px] font-medium text-emerald-200 transition hover:bg-emerald-400/20"
          >
            {recovering ? <Loader2 size={12} className="animate-spin" /> : <Sparkles size={12} />}
            <span>巡检与补发扫描</span>
          </button>
        </div>
      )}

      {recoverNote && (
        <div className="rounded-xl border border-sky-400/25 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
          ✓ {recoverNote}
        </div>
      )}

      {/* LAYER 1: 4 CONSOLIDATED HIGH-SIGNAL KPI CARDS (Reduced from 8 scattered boxes) */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="admin-card">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>今日实收营收</span>
            <CircleDollarSign size={15} className="text-sky-400" />
          </div>
          <p className="mt-2.5 font-display text-[30px] font-semibold leading-none text-white">
            {formatMoney(stats?.revenue_today || 0)}
          </p>
          <p className="mt-2.5 text-[11px] text-slate-400">
            近 {econ?.window_days || days} 天流水 {formatMoney(econ?.revenue_period_cny || 0)} · 客单{" "}
            {formatMoney(econ?.avg_order_value_cny || 0)}
          </p>
        </div>

        <div className="admin-card">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>近 {econ?.window_days || days} 天预估净毛利</span>
            <TrendingUp size={15} className="text-emerald-400" />
          </div>
          <p className="mt-2.5 font-display text-[30px] font-semibold leading-none text-emerald-300">
            {formatMoney(econ?.estimated_profit_cny || 0)}
          </p>
          <p className="mt-2.5 text-[11px] text-slate-400">
            毛利率 {(econ?.gross_margin_percent || 0).toFixed(1)}% · 预估成本{" "}
            {formatMoney(econ?.estimated_cost_cny || 0)}
          </p>
        </div>

        <div className="admin-card">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>自动交付率 & 成交单</span>
            <Package size={15} className="text-cyan-400" />
          </div>
          <p className="mt-2.5 font-display text-[30px] font-semibold leading-none text-white">
            {(stats?.delivery_success_rate || 0).toFixed(1)}%
          </p>
          <p className="mt-2.5 text-[11px] text-slate-400">
            累计 {formatNumber(stats?.orders_total || 0)} 单 · 老客复购{" "}
            {(econ?.repeat_buyer_rate_percent || 0).toFixed(1)}%
          </p>
        </div>

        <div className="admin-card">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>可用激活码储备</span>
            <KeyRound size={15} className="text-indigo-400" />
          </div>
          <p className="mt-2.5 font-display text-[30px] font-semibold leading-none text-white">
            {formatNumber(stats?.codes_unused || 0)}
          </p>
          <p className="mt-2.5 flex items-center justify-between text-[11px] text-slate-400">
            <span>已核销 {formatNumber(stats?.codes_used || 0)} 张</span>
            <Link href="/admin/codes" className="text-sky-400 hover:text-sky-300">
              补充卡密 →
            </Link>
          </p>
        </div>
      </div>

      {/* LAYER 2: LATEST ORDERS STREAM (Primary Daily Focus) + CHANNEL HEALTH & TREND */}
      <div className="grid gap-4 xl:grid-cols-[1.45fr_0.95fr]">
        <section className="admin-card">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-white">最新实时订单</h2>
              <p className="mt-0.5 text-xs text-slate-400">点击任意订单直达详情、补发或秒级退吊</p>
            </div>
            <Link
              href="/admin/orders"
              className="inline-flex items-center gap-1 text-xs font-medium text-sky-400 hover:text-sky-300"
            >
              全部订单
              <ArrowRight size={13} />
            </Link>
          </div>

          {data?.latest_orders?.length ? (
            <div className="mt-4 overflow-x-auto">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>订单号 / 时间</th>
                    <th>商品</th>
                    <th>金额</th>
                    <th>状态</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {data.latest_orders.map((order) => (
                    <tr key={order.order_no}>
                      <td>
                        <p className="font-mono text-xs text-slate-200">{order.order_no}</p>
                        <p className="mt-0.5 text-[11px] text-slate-500">{formatDateTime(order.created_at)}</p>
                      </td>
                      <td className="max-w-[220px] truncate text-xs text-slate-300">
                        {order.items.map((it) => it.product_name).join("、") || "—"}
                      </td>
                      <td className="font-mono text-xs font-semibold text-slate-200">
                        {formatMoney(order.amount)}
                      </td>
                      <td>
                        <StatusBadge status={order.status} label={order.status_label} />
                      </td>
                      <td className="text-right">
                        <Link
                          href={`/admin/orders?q=${encodeURIComponent(order.order_no)}`}
                          className="inline-flex items-center gap-1 rounded-lg border border-white/10 px-2.5 py-1 text-[11px] text-slate-300 hover:border-sky-400/40 hover:text-white"
                        >
                          处理
                          <ArrowUpRight size={11} />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="py-16 text-center text-xs text-slate-500">暂无订单记录</div>
          )}
        </section>

        <div className="space-y-4">
          <section className="admin-card">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">履约管线状态</h2>
              <Link href="/admin/channels" className="text-xs text-sky-400 hover:text-sky-300">
                详情 →
              </Link>
            </div>
            <div className="mt-3 divide-y divide-white/[0.06]">
              {data?.channels.map((channel) => (
                <div key={channel.name} className="flex items-center justify-between py-3 first:pt-1 last:pb-0">
                  <div className="flex items-center gap-2.5">
                    <span className={`h-2 w-2 rounded-full ${channelDot(channel.status)}`} />
                    <div>
                      <p className="text-xs font-medium text-slate-200">{channel.name}</p>
                      {channel.detail && <p className="text-[11px] text-slate-500">{channel.detail}</p>}
                    </div>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] ${
                      channel.status === "attention"
                        ? "bg-amber-400/15 text-amber-300"
                        : channel.status === "online"
                          ? "bg-emerald-400/15 text-emerald-300"
                          : "bg-white/[0.05] text-slate-400"
                    }`}
                  >
                    {channel.label}
                  </span>
                </div>
              ))}
            </div>
          </section>

          <section className="admin-card">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">近 {days} 天订单趋势</h2>
              <span className="font-mono text-[11px] text-slate-400">峰值 {maxTrend} 单/日</span>
            </div>
            <div className="mt-5 flex h-36 items-end gap-1.5">
              {data?.trend.map((item) => (
                <div key={item.key} className="group relative flex h-full flex-1 flex-col justify-end">
                  <div
                    className="w-full rounded-t bg-gradient-to-t from-sky-600/75 to-cyan-300/90 transition group-hover:to-white"
                    style={{ height: `${Math.max(5, (item.count / maxTrend) * 100)}%` }}
                    title={`${item.key}：${item.count} 单`}
                  />
                  <span className="mt-1.5 truncate text-center font-mono text-[9px] text-slate-500">
                    {item.date}
                  </span>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
