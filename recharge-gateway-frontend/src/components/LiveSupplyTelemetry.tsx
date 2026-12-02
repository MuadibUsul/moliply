"use client";

import { Activity, CheckCircle2, Gauge, Radar, WifiOff } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export type TelemetryData = {
  gateway_status: "NORMAL" | "BUSY" | "DEGRADED";
  uptime_percent: number;
  window_hours: number;
  avg_seconds: number;
  succeeded_in_window: number;
  sample_size: number;
  recent: { at: string; email: string; sku_label: string }[];
};

const STATUS_STYLE: Record<TelemetryData["gateway_status"], { label: string; dot: string; text: string }> = {
  NORMAL: {
    label: "正常",
    dot: "bg-emerald-500",
    text: "text-emerald-700",
  },
  BUSY: {
    label: "繁忙",
    dot: "bg-amber-500",
    text: "text-amber-700",
  },
  DEGRADED: {
    label: "波动",
    dot: "bg-rose-500",
    text: "text-rose-700",
  },
};

function relativeTime(iso: string): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "刚刚";
  const minutes = Math.floor((Date.now() - then) / 60_000);
  if (minutes < 1) return "刚刚";
  if (minutes < 60) return `${minutes} 分钟前`;
  const hours = Math.floor(minutes / 60);
  return `${hours} 小时前`;
}

export function LiveSupplyTelemetry({
  className = "",
  initialData = null,
}: {
  className?: string;
  initialData?: TelemetryData | null;
}) {
  const [data, setData] = useState<TelemetryData | null>(initialData);
  const [failed, setFailed] = useState(false);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (initialData) return;
    let cancelled = false;
    api<TelemetryData>("/api/v1/store/live-telemetry")
      .then((payload) => {
        if (!cancelled) {
          setData(payload);
          setFailed(false);
        }
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [initialData]);

  useEffect(() => {
    const timer = window.setInterval(() => setTick((value) => value + 1), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  if (failed && !data) {
    return (
      <div className={`surface-flat flex items-center gap-2 px-5 py-3.5 text-xs text-[var(--ink-2)] ${className}`}>
        <WifiOff size={14} className="text-[var(--ink-3)]" />
        实时状态暂时不可用，充能网关仍在正常服务
      </div>
    );
  }

  if (!data) {
    return (
      <div className={`surface flex items-center gap-2.5 rounded-full px-5 py-3 text-xs text-[var(--ink-2)] ${className}`}>
        <Radar size={14} className="animate-pulse text-[var(--status-good)]" />
        <span>充能网关实时遥测同步中…</span>
      </div>
    );
  }

  const style = STATUS_STYLE[data.gateway_status] ?? STATUS_STYLE.NORMAL;
  const latest = data.recent[0];

  return (
    <div
      className={`surface flex flex-wrap items-center gap-x-5 gap-y-2 rounded-full px-5 py-3 text-xs ${className}`}
      data-tick={tick}
    >
      <span className="inline-flex items-center gap-2">
        <Radar size={14} className="text-[var(--status-good)]" />
        <span className="text-[var(--ink-2)]">充能网关状态</span>
        <span className={`inline-flex items-center gap-1.5 font-mono font-medium ${style.text}`}>
          <span className={`h-2 w-2 rounded-full ${style.dot}`} />
          {style.label} ({data.uptime_percent.toFixed(1)}%)
        </span>
      </span>

      <span className="hidden h-3.5 w-px bg-[var(--line)] sm:block" />

      <span className="inline-flex items-center gap-1.5 text-[var(--ink-2)]">
        <Gauge size={14} className="text-[var(--ink-3)]" />
        <span>{`近 ${data.window_hours}h 平均充能耗时：`}</span>
        <strong className="font-mono text-[var(--ink)]">{`${data.avg_seconds}s`}</strong>
      </span>

      <span className="hidden h-3.5 w-px bg-[var(--line)] sm:block" />

      <span className="inline-flex items-center gap-1.5 text-[var(--ink-2)]">
        <Activity size={14} className="text-[var(--ink-3)]" />
        <span>{`近 ${data.window_hours}h 自动交付就绪`}</span>
        {data.succeeded_in_window > 0 && (
          <strong className="font-mono text-[var(--ink)]">{`· 已完成 ${data.succeeded_in_window} 单`}</strong>
        )}
      </span>

      {latest && (
        <span className="inline-flex min-w-0 items-center gap-1.5 text-[var(--ink-3)]">
          <CheckCircle2 size={13} className="shrink-0 text-[var(--status-good)]" />
          <span className="truncate">
            {relativeTime(latest.at)} {latest.email} 完成{latest.sku_label ? ` ${latest.sku_label}` : ""} 自动充能
          </span>
        </span>
      )}
    </div>
  );
}
