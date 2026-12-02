"use client";

import { CheckCircle2, KeyRound, Terminal } from "lucide-react";
import { CopyButton } from "@/components/CopyButton";
import { SsoGatewayButton } from "@/components/SsoGatewayButton";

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
  const apiBase = kv.API_BASE || "https://api.moliply.com";
  const apiKey = kv.API_KEY || "";
  const deliveryMode = kv.DELIVERY_MODE || "NEW_KEY";
  const keyPrefix = kv.KEY_PREFIX || "";
  const addedUsd = kv.ADDED_USD || "";
  const creditUsd = kv.CREDIT_USD || "";
  const isTopup = deliveryMode === "AUTO_TOPUP";
  const ccCmd =
    kv.CLAUDE_CODE_CMD || `export ANTHROPIC_BASE_URL=${apiBase} ANTHROPIC_AUTH_TOKEN=${apiKey}`;

  if (!apiKey && !keyPrefix) {
    return (
      <pre className="overflow-x-auto rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] p-3 font-mono text-[11px] text-[var(--ink)]">
        {payload}
      </pre>
    );
  }

  return (
    <div className="tone-mint space-y-3 rounded-2xl p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-white/70 text-[#062338]">
            {isTopup ? <CheckCircle2 size={15} className="text-[#0284C7]" /> : <KeyRound size={15} />}
          </span>
          <div>
            <div className="text-xs font-semibold text-[#062338]">
              {isTopup ? "同邮箱 API 主密钥已自动续充" : "MOLIPLY API 统一网关专属 Key"}
            </div>
            <div className="font-mono text-[10.5px] text-[#0284C7]">
              {isTopup
                ? `本次叠加 +$${addedUsd || creditUsd} USD · 当前可用 $${creditUsd} USD`
                : creditUsd
                  ? `初始额度 $${creditUsd} USD · 永不过期`
                  : "即买即用 · 按量扣费"}
            </div>
          </div>
        </div>
        <SsoGatewayButton label="免密进入 moliply.com 控制台" />
      </div>

      {isTopup ? (
        <div className="rounded-xl border border-[#0284C7]/20 bg-white/75 px-3.5 py-2.5 text-xs text-[#062338]">
          额度已实时叠加至您的主密钥 <code className="font-mono font-semibold">{keyPrefix || apiKey}</code>，Claude Code / Cursor 无需更换环境变量即可继续调用。
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between gap-2 rounded-xl border border-[#062338]/12 bg-white/75 px-3 py-2">
            <code className="truncate font-mono text-xs text-[#062338]">{apiKey}</code>
            <CopyButton value={apiKey} label="复制 Key" />
          </div>

          <div className="rounded-xl border border-[#062338]/12 bg-white/65 p-3">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#062338]/75">
                <Terminal size={12} className="text-[#0284C7]" />
                Claude Code 一行接入命令
              </span>
              <CopyButton value={ccCmd} label="复制命令" />
            </div>
            <code className="block overflow-x-auto whitespace-nowrap font-mono text-[11px] text-[#062338]">
              {ccCmd}
            </code>
          </div>
        </>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#062338]/75">
        <span>OpenAI / Cursor Base URL：<code className="font-mono text-[#062338]">{apiBase}/v1</code></span>
        <CopyButton value={`${apiBase}/v1`} label="复制 URL" />
      </div>
    </div>
  );
}
