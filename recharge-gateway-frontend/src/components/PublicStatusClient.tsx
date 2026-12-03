"use client";

import { Activity, AlertTriangle, ArrowUpRight, CheckCircle2, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

export type ServiceStatus = {
  key: string;
  name: string;
  status: "operational" | "degraded";
  detail: string;
};

export type StatusResponse = {
  overall: "operational" | "degraded";
  updated_at: string;
  services: ServiceStatus[];
};

export function PublicStatusClient({ initialData }: { initialData: StatusResponse | null }) {
  const [data, setData] = useState<StatusResponse | null>(initialData);
  const [loading, setLoading] = useState<boolean>(!initialData);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api<StatusResponse>("/api/v1/store/status");
      setData(res);
    } catch {
      // keep existing snapshot on transient hiccup
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!initialData) void load();
    const timer = window.setInterval(() => void load(), 30_000);
    return () => window.clearInterval(timer);
  }, [initialData, load]);

  const allGood = data ? data.overall === "operational" : true;

  return (
    <div className="container-page pb-20 pt-28">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">SYSTEM STATUS</p>
          <h1 className="section-title mt-2 text-[var(--ink)]">
            平台实时运行状态.
          </h1>
          <p className="mt-2 text-sm text-[var(--ink-2)]">
            实时监测商城交易、MOLIPLY API 统一网关（moliply.com）、CCE Claude 号池与自动履约集群。
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => void load()} className="btn-secondary py-2 text-xs">
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
            刷新状态
          </button>
          <a href="https://moliply.com" target="_blank" rel="noreferrer" className="btn-soft py-2 text-xs">
            打开 API 网关
            <ArrowUpRight size={13} />
          </a>
        </div>
      </div>

      <div
        className={`mt-8 flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-5 ${
          allGood
            ? "border-emerald-400/25 bg-emerald-400/[0.07]"
            : "border-amber-400/25 bg-amber-400/[0.07]"
        }`}
      >
        <div className="flex items-center gap-3">
          {allGood ? (
            <CheckCircle2 size={24} className="text-emerald-400" />
          ) : (
            <AlertTriangle size={24} className="text-amber-300" />
          )}
          <div>
            <div className="text-base font-semibold text-white">
              {loading && !data
                ? "正在检查各服务节点..."
                : allGood
                  ? "所有核心服务运行正常（All Systems Operational）"
                  : "部分节点正在自愈或维护中"}
            </div>
            {data?.updated_at && (
              <div className="mt-0.5 text-xs text-slate-400">
                最近检查时间：{data.updated_at.replace("T", " ").slice(0, 19)} UTC · 每 30 秒自动刷新
              </div>
            )}
          </div>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 text-xs text-slate-300">
          <Activity size={13} className="text-cyan-400" />
          SLA 实时监控
        </span>
      </div>

      <div className="mt-6 grid gap-3 sm:grid-cols-2">
        {(data?.services || []).map((svc) => {
          const ok = svc.status === "operational";
          return (
            <div key={svc.key} className="surface p-5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-white">{svc.name}</h2>
                <span
                  className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                    ok
                      ? "border border-emerald-400/30 bg-emerald-400/10 text-emerald-300"
                      : "border border-amber-400/30 bg-amber-400/10 text-amber-300"
                  }`}
                >
                  <span className={`h-1.5 w-1.5 rounded-full ${ok ? "bg-emerald-400" : "bg-amber-400"}`} />
                  {ok ? "运行正常" : "波动/自愈中"}
                </span>
              </div>
              <p className="mt-2.5 text-xs text-slate-400">{svc.detail}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
