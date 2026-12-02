"use client";

import Link from "next/link";
import { ArrowRight, ArrowUpRight, CheckCircle2, Layers, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { jumpToRelayAdmin } from "@/components/admin/AdminShell";

export default function AdminRelaySeparationPage() {
  const [jumping, setJumping] = useState(false);

  async function handleOpenGateway() {
    setJumping(true);
    try {
      await jumpToRelayAdmin();
    } finally {
      setJumping(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl py-8">
      <div className="rounded-3xl border border-cyan-400/25 bg-gradient-to-br from-[#0b192c] to-[#081220] p-7 sm:p-9">
        <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-400/10 px-3 py-1 font-mono text-xs text-cyan-300">
          <Layers size={13} />
          ARCHITECTURE SEPARATION · 业务已彻底分流
        </div>

        <h1 className="mt-4 font-display text-2xl font-bold text-white sm:text-3xl">
          AI 网关控制面已独立收归至 MOLIPLY.COM
        </h1>
        <p className="mt-3 text-sm leading-6 text-slate-300">
          为消除双库割裂与后台认知负担，<code className="font-mono text-cyan-300">moliply.shop</code> 与{" "}
          <code className="font-mono text-cyan-300">moliply.com</code> 已完成彻底的职责解耦，两边不再重复维护渠道或密钥表：
        </p>

        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-5">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
              <CheckCircle2 size={15} className="text-emerald-400" />
              MOLIPLY.SHOP（当前商城后台）
            </div>
            <ul className="mt-3 space-y-2 text-xs leading-5 text-slate-400">
              <li>• 数字商品货架、定价、优惠码与收款结算</li>
              <li>• 激活码、成品号、代充与 Claude 号池履约</li>
              <li>• 售出 API 额度包时通过内部签名桥接自动向 .com 发卡或同邮箱续充，退款秒级跨站吊销</li>
            </ul>
          </div>

          <div className="rounded-2xl border border-cyan-400/25 bg-cyan-500/[0.06] p-5">
            <div className="flex items-center gap-2 text-xs font-semibold text-cyan-200">
              <ShieldCheck size={15} className="text-cyan-300" />
              MOLIPLY.COM（AI 网关独立后台）
            </div>
            <ul className="mt-3 space-y-2 text-xs leading-5 text-slate-300">
              <li>• 上游模型通道池、优先级路由与自动熔断巡检</li>
              <li>• 用户分组隔离（官转组 / 特价池 / 企业组）与计费倍率</li>
              <li>• API Key 手动签发、异常风控解冻与每日财务对账单</li>
            </ul>
          </div>
        </div>

        <div className="mt-7 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => void handleOpenGateway()}
            disabled={jumping}
            className="inline-flex items-center gap-2 rounded-full bg-cyan-400 px-6 py-3 text-sm font-semibold text-slate-950 transition hover:bg-cyan-300 disabled:opacity-60"
          >
            <span>{jumping ? "正在签发跨站管理员凭证…" : "一键免密进入 MOLIPLY.COM 网关后台"}</span>
            <ArrowUpRight size={16} />
          </button>

          <Link
            href="/admin/products"
            className="inline-flex items-center gap-1.5 rounded-full border border-white/15 px-5 py-3 text-xs font-medium text-slate-200 transition hover:bg-white/[0.06]"
          >
            管理商城在售算力包价格
            <ArrowRight size={14} />
          </Link>
        </div>
      </div>
    </div>
  );
}
