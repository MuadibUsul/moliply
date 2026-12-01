"use client";

import { ArrowUpRight, KeyRound, Terminal } from "lucide-react";
import { CopyButton } from "@/components/CopyButton";

function parseKv(payload: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of payload.split(/\r?\n/)) {
    const idx = line.indexOf("=");
    if (idx > 0) {
      out[line.slice(0, idx).trim()] = line.slice(idx + 1).trim();
    }
  }
  return out;
}

export function RelayKeyDeliveryCard({ payload }: { payload: string }) {
  const kv = parseKv(payload);
  const apiBase = kv.API_BASE || "https://api.moliply.shop";
  const apiKey = kv.API_KEY || "";
  const creditUsd = kv.CREDIT_USD || "";
  const ccCmd = kv.CLAUDE_CODE_CMD || `export ANTHROPIC_BASE_URL=${apiBase} ANTHROPIC_AUTH_TOKEN=${apiKey}`;

  if (!apiKey) {
    return (
      <pre className="overflow-x-auto rounded-xl border border-white/[0.06] bg-black/40 p-3 font-mono text-[11px] text-slate-200">
        {payload}
      </pre>
    );
  }

  return (
    <div className="space-y-3 rounded-xl border border-cyan-400/25 bg-gradient-to-br from-cyan-500/[0.08] via-brand-500/[0.06] to-transparent p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-cyan-400/15 text-cyan-300">
            <KeyRound size={14} />
          </span>
          <div>
            <div className="text-xs font-semibold text-white">MOLIPLY API 专属中转 Key</div>
            {creditUsd && <div className="text-[10px] text-emerald-300">初始额度 ${creditUsd} USD · 长期有效</div>}
          </div>
        </div>
        <a
          href={apiBase}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 rounded-lg border border-cyan-400/30 bg-cyan-400/10 px-2.5 py-1 text-[11px] font-medium text-cyan-200 hover:bg-cyan-400/20"
        >
          打开 api.moliply.shop 调试
          <ArrowUpRight size={12} />
        </a>
      </div>

      <div className="flex items-center justify-between gap-2 rounded-lg border border-white/[0.08] bg-black/40 px-3 py-2">
        <code className="truncate font-mono text-xs text-cyan-200">{apiKey}</code>
        <CopyButton value={apiKey} label="复制 Key" />
      </div>

      <div className="rounded-lg border border-white/[0.06] bg-black/30 p-2.5">
        <div className="mb-1.5 flex items-center justify-between">
          <span className="inline-flex items-center gap-1 text-[10px] font-medium text-slate-400">
            <Terminal size={11} className="text-brand-300" />
            Claude Code 一行接入命令
          </span>
          <CopyButton value={ccCmd} label="复制命令" />
        </div>
        <code className="block overflow-x-auto whitespace-nowrap font-mono text-[11px] text-slate-200">
          {ccCmd}
        </code>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-[10.5px] text-slate-400">
        <span>OpenAI / Cursor Base URL：<code className="text-slate-200">{apiBase}/v1</code></span>
        <CopyButton value={`${apiBase}/v1`} label="复制 URL" />
      </div>
    </div>
  );
}
