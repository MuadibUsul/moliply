"use client";

import {
  Activity,
  Check,
  Copy,
  KeyRound,
  Plus,
  RefreshCw,
  RotateCcw,
  Server,
  ShieldAlert,
  Trash2,
  Zap,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { handleAdminError } from "@/lib/admin";

type RelayOverview = {
  channels_total: number;
  channels_active: number;
  channels_circuit_open: number;
  channels_auth_expired: number;
  channels_subscription: number;
  keys_total: number;
  keys_active: number;
  requests_24h: number;
  revenue_usd_24h: number;
  upstream_cost_usd_24h: number;
  gross_profit_usd_24h: number;
  avg_ttft_ms_24h: number;
  cache_read_tokens_24h: number;
};

type RelayChannel = {
  id: number;
  name: string;
  protocol: string;
  auth_type: string;
  base_url: string;
  has_proxy: boolean;
  models: string[];
  weight: number;
  priority: number;
  max_concurrency: number;
  inflight: number;
  rpm_limit: number;
  cost_multiplier: number;
  status: string;
  consecutive_failures: number;
  last_error: string;
};

type RelayKey = {
  id: number;
  key_prefix: string;
  label: string;
  owner_email: string;
  order_no: string;
  credit_limit_usd: number;
  used_usd: number;
  remaining_usd: number;
  rpm_limit: number;
  status: string;
  created_at: string;
};

type RelayLog = {
  id: number;
  api_key_id: number;
  channel_id: number | null;
  protocol: string;
  model: string;
  is_stream: boolean;
  status_code: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cost_usd: number;
  ttft_ms: number;
  created_at: string;
};

export default function AdminRelayPage() {
  const [overview, setOverview] = useState<RelayOverview | null>(null);
  const [channels, setChannels] = useState<RelayChannel[]>([]);
  const [keys, setKeys] = useState<RelayKey[]>([]);
  const [logs, setLogs] = useState<RelayLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [mintedKey, setMintedKey] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // New channel form
  const [chName, setChName] = useState("");
  const [chProtocol, setChProtocol] = useState("anthropic");
  const [chAuthType, setChAuthType] = useState("api_key");
  const [chBaseUrl, setChBaseUrl] = useState("https://api.anthropic.com");
  const [chSecret, setChSecret] = useState("");
  const [chRefreshToken, setChRefreshToken] = useState("");
  const [chTokenUrl, setChTokenUrl] = useState("");
  const [chProxy, setChProxy] = useState("");
  const [chPriority, setChPriority] = useState("10");
  const [chMaxConc, setChMaxConc] = useState("10");

  // New key form
  const [keyLabel, setKeyLabel] = useState("");
  const [keyEmail, setKeyEmail] = useState("");
  const [keyCredit, setKeyCredit] = useState("20");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, chs, ks, ls] = await Promise.all([
        api<RelayOverview>("/api/v1/admin/relay/overview"),
        api<{ channels: RelayChannel[] }>("/api/v1/admin/relay/channels"),
        api<{ keys: RelayKey[] }>("/api/v1/admin/relay/keys"),
        api<{ logs: RelayLog[] }>("/api/v1/admin/relay/logs?limit=30"),
      ]);
      setOverview(ov);
      setChannels(chs.channels || []);
      setKeys(ks.keys || []);
      setLogs(ls.logs || []);
    } catch (err) {
      setError(handleAdminError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCreateChannel(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const payload: Record<string, unknown> = {
        name: chName.trim(),
        protocol: chProtocol,
        auth_type: chAuthType,
        base_url: chBaseUrl.trim(),
        proxy_url: chProxy.trim(),
        priority: Number(chPriority) || 10,
        max_concurrency: Number(chMaxConc) || 10,
      };
      if (chAuthType === "api_key") {
        payload.api_key = chSecret.trim();
      } else {
        payload.credentials = {
          access_token: chSecret.trim(),
          ...(chRefreshToken.trim() ? { refresh_token: chRefreshToken.trim() } : {}),
          ...(chTokenUrl.trim() ? { token_url: chTokenUrl.trim() } : {}),
        };
      }
      await api("/api/v1/admin/relay/channels", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setChName("");
      setChSecret("");
      setChRefreshToken("");
      setChProxy("");
      setNotice("上游渠道已添加并加密保存");
      await load();
    } catch (err) {
      setError(handleAdminError(err));
    }
  }

  async function handleCreateKey(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await api<{ plaintext_key: string; delivery_text: string }>(
        "/api/v1/admin/relay/keys",
        {
          method: "POST",
          body: JSON.stringify({
            label: keyLabel.trim() || "手动签发 Key",
            owner_email: keyEmail.trim(),
            credit_limit_usd: Number(keyCredit) || 10,
          }),
        },
      );
      setMintedKey(res.plaintext_key);
      setKeyLabel("");
      setKeyEmail("");
      setNotice("新中转 API Key 已签发（明文仅展示一次，请妥善保存）");
      await load();
    } catch (err) {
      setError(handleAdminError(err));
    }
  }

  async function testChannel(id: number) {
    setError(null);
    try {
      const res = await api<{ ok: boolean; latency_ms: number; status_code?: number; detail?: string }>(
        `/api/v1/admin/relay/channels/${id}/test`,
        { method: "POST" },
      );
      setNotice(
        res.ok
          ? `渠道 #${id} 探活成功 · HTTP ${res.status_code} · ${res.latency_ms} ms`
          : `渠道 #${id} 探活失败：${res.detail || `HTTP ${res.status_code}`}`,
      );
    } catch (err) {
      setError(handleAdminError(err));
    }
  }

  async function resetCircuit(id: number) {
    await api(`/api/v1/admin/relay/channels/${id}/reset-circuit`, { method: "POST" });
    setNotice(`渠道 #${id} 熔断已重置`);
    await load();
  }

  async function deleteChannel(id: number) {
    if (!window.confirm(`确认删除上游渠道 #${id} 吗？`)) return;
    await api(`/api/v1/admin/relay/channels/${id}`, { method: "DELETE" });
    await load();
  }

  async function revokeKey(id: number) {
    if (!window.confirm(`确认立即吊销 Key #${id} 吗？吊销后毫秒级失效。`)) return;
    await api(`/api/v1/admin/relay/keys/${id}/revoke`, { method: "POST" });
    setNotice(`Key #${id} 已吊销`);
    await load();
  }

  async function topupKey(id: number) {
    const raw = window.prompt("请输入追加额度（USD）：", "10");
    if (!raw || Number(raw) <= 0) return;
    await api(`/api/v1/admin/relay/keys/${id}/topup`, {
      method: "POST",
      body: JSON.stringify({ add_usd: Number(raw) }),
    });
    setNotice(`已为 Key #${id} 追加 $${Number(raw).toFixed(2)}`);
    await load();
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">API.MOLIPLY.SHOP · TRANSPARENT PASS-THROUGH RELAY</p>
          <h1 className="mt-1.5 font-display text-[26px] font-bold tracking-tight text-white">
            AI 中转站控制面（API Key + 订阅反代双模）
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            原生零畸变透传（Anthropic / OpenAI / Gemini）· Prompt Caching 0.1x 精确计费 · 订阅池并发保护 + 官方 Key 溢出兜底。
          </p>
        </div>
        <button type="button" onClick={() => void load()} className="btn-secondary py-2 text-xs">
          <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
          刷新数据
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-400/25 bg-rose-400/10 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-400/25 bg-emerald-400/10 px-4 py-3 text-xs text-emerald-200">
          {notice}
        </div>
      )}
      {mintedKey && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-cyan-400/30 bg-cyan-400/10 px-4 py-3 text-xs text-cyan-100">
          <div className="min-w-0 flex-1">
            <div className="font-semibold text-cyan-200">新签发 Key（明文仅显示本次）</div>
            <code className="mt-1 block break-all font-mono text-[12px] text-white">{mintedKey}</code>
          </div>
          <button
            type="button"
            onClick={() => {
              void navigator.clipboard?.writeText(mintedKey);
              setCopied(true);
              window.setTimeout(() => setCopied(false), 1800);
            }}
            className="btn-secondary py-1.5 text-xs"
          >
            {copied ? <Check size={13} className="text-emerald-300" /> : <Copy size={13} />}
            {copied ? "已复制" : "复制 Key"}
          </button>
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="admin-card p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>24h 收入 / 真实毛利</span>
            <Activity size={15} className="text-emerald-400" />
          </div>
          <p className="mt-2 font-display text-2xl font-bold text-emerald-300">
            ${(overview?.revenue_usd_24h ?? 0).toFixed(4)}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            成本 ${(overview?.upstream_cost_usd_24h ?? 0).toFixed(4)} · 毛利 ${(overview?.gross_profit_usd_24h ?? 0).toFixed(4)}
          </p>
        </div>

        <div className="admin-card p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>上游渠道健康（含订阅反代）</span>
            <Server size={15} className="text-cyan-400" />
          </div>
          <p className="mt-2 font-display text-2xl font-bold text-white">
            {overview?.channels_active ?? 0} / {overview?.channels_total ?? 0}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            订阅反代 {overview?.channels_subscription ?? 0} 条 · 熔断/过期 {(overview?.channels_circuit_open ?? 0) + (overview?.channels_auth_expired ?? 0)} 条
          </p>
        </div>

        <div className="admin-card p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>活跃客户 Key</span>
            <KeyRound size={15} className="text-brand-300" />
          </div>
          <p className="mt-2 font-display text-2xl font-bold text-white">
            {overview?.keys_active ?? 0}
            <span className="ml-1.5 text-xs font-normal text-slate-500">/ {overview?.keys_total ?? 0}</span>
          </p>
          <p className="mt-1 text-[11px] text-slate-500">SHA-256 哈希存储 · 退款秒级吊销</p>
        </div>

        <div className="admin-card p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>24h 请求 / 平均 TTFT</span>
            <Zap size={15} className="text-amber-300" />
          </div>
          <p className="mt-2 font-display text-2xl font-bold text-amber-200">
            {overview?.requests_24h ?? 0}
            <span className="ml-2 text-xs font-normal text-slate-400">{overview?.avg_ttft_ms_24h ?? 0} ms</span>
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            缓存命中 {(overview?.cache_read_tokens_24h ?? 0).toLocaleString()} tokens
          </p>
        </div>
      </div>

      {/* Add Channel + Issue Key */}
      <div className="grid gap-4 lg:grid-cols-2">
        <form onSubmit={handleCreateChannel} className="admin-card p-4 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
            <Plus size={14} className="text-cyan-400" />
            接入上游渠道（API Key / 账号订阅 OAuth 反代）
          </div>
          <div className="grid gap-2.5 sm:grid-cols-3">
            <input
              required
              value={chName}
              onChange={(e) => setChName(e.target.value)}
              placeholder="渠道名称（如 claude-sub-01）"
              className="admin-input text-xs"
            />
            <select value={chProtocol} onChange={(e) => setChProtocol(e.target.value)} className="admin-input text-xs">
              <option value="anthropic">Anthropic (/v1/messages)</option>
              <option value="openai">OpenAI (/v1/chat/completions)</option>
              <option value="gemini">Gemini (/v1beta/models)</option>
            </select>
            <select value={chAuthType} onChange={(e) => setChAuthType(e.target.value)} className="admin-input text-xs">
              <option value="api_key">标准 API Key</option>
              <option value="oauth_token">账号订阅 OAuth 反代</option>
              <option value="cce_pool">CCE 号池桥接</option>
            </select>
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <input
              required
              value={chBaseUrl}
              onChange={(e) => setChBaseUrl(e.target.value)}
              placeholder="Base URL（如 https://api.anthropic.com）"
              className="admin-input text-xs"
            />
            <input
              required
              type="password"
              value={chSecret}
              onChange={(e) => setChSecret(e.target.value)}
              placeholder={chAuthType === "api_key" ? "上游 API Key" : "Access Token"}
              className="admin-input text-xs"
            />
          </div>
          {chAuthType === "oauth_token" && (
            <div className="grid gap-2.5 sm:grid-cols-2">
              <input
                type="password"
                value={chRefreshToken}
                onChange={(e) => setChRefreshToken(e.target.value)}
                placeholder="Refresh Token（可选，自动续期）"
                className="admin-input text-xs"
              />
              <input
                value={chTokenUrl}
                onChange={(e) => setChTokenUrl(e.target.value)}
                placeholder="Token Refresh URL（可选）"
                className="admin-input text-xs"
              />
            </div>
          )}
          <div className="grid gap-2.5 sm:grid-cols-3">
            <input
              value={chProxy}
              onChange={(e) => setChProxy(e.target.value)}
              placeholder="独立出口代理 URL（可选）"
              className="admin-input text-xs"
            />
            <input
              type="number"
              value={chPriority}
              onChange={(e) => setChPriority(e.target.value)}
              placeholder="优先级（越小越优先）"
              className="admin-input text-xs"
            />
            <input
              type="number"
              value={chMaxConc}
              onChange={(e) => setChMaxConc(e.target.value)}
              placeholder="最大并发（订阅建议 2）"
              className="admin-input text-xs"
            />
          </div>
          <button type="submit" className="btn-primary py-2 text-xs">
            保存上游渠道
          </button>
        </form>

        <form onSubmit={handleCreateKey} className="admin-card p-4 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-200">
            <KeyRound size={14} className="text-brand-300" />
            手动签发客户中转 Key（sk-moliply-...）
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <input
              value={keyLabel}
              onChange={(e) => setKeyLabel(e.target.value)}
              placeholder="备注标签（如 测试 / B2B 客户）"
              className="admin-input text-xs"
            />
            <input
              value={keyEmail}
              onChange={(e) => setKeyEmail(e.target.value)}
              placeholder="归属邮箱（可选）"
              className="admin-input text-xs"
            />
          </div>
          <div className="flex items-center gap-2.5">
            <input
              required
              type="number"
              step="0.5"
              value={keyCredit}
              onChange={(e) => setKeyCredit(e.target.value)}
              placeholder="额度（USD）"
              className="admin-input max-w-[180px] text-xs"
            />
            <button type="submit" className="btn-primary py-2 text-xs">
              立即签发 API Key
            </button>
          </div>
          <p className="text-[11px] text-slate-500">
            商城商品若将履约策略设为 <code>RELAY_API_KEY</code>，买家付款后也会自动签发同款 Key 并支持退款一键吊销。
          </p>
        </form>
      </div>

      {/* Channels List */}
      <div className="admin-card p-4">
        <h2 className="text-xs font-semibold text-slate-200">上游渠道池（{channels.length}）</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-white/[0.06] text-[11px] text-slate-400">
              <tr>
                <th className="py-2 pr-3">名称</th>
                <th className="py-2 pr-3">协议 / 认证</th>
                <th className="py-2 pr-3">优先级 / 并发</th>
                <th className="py-2 pr-3">状态</th>
                <th className="py-2 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {channels.map((c) => (
                <tr key={c.id}>
                  <td className="py-2.5 pr-3 font-medium text-slate-100">
                    {c.name}
                    {c.has_proxy && <span className="ml-1.5 text-[10px] text-cyan-300">[独立出口]</span>}
                  </td>
                  <td className="py-2.5 pr-3 text-slate-400">
                    {c.protocol} · {c.auth_type}
                  </td>
                  <td className="py-2.5 pr-3 text-slate-300">
                    P{c.priority} · {c.inflight}/{c.max_concurrency}
                  </td>
                  <td className="py-2.5 pr-3">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] ${
                        c.status === "ACTIVE"
                          ? "bg-emerald-400/15 text-emerald-300"
                          : "bg-rose-400/15 text-rose-300"
                      }`}
                    >
                      {c.status !== "ACTIVE" && <ShieldAlert size={11} />}
                      {c.status}
                    </span>
                  </td>
                  <td className="py-2.5 text-right space-x-1.5">
                    <button type="button" onClick={() => void testChannel(c.id)} className="btn-secondary px-2 py-1 text-[11px]">
                      探活
                    </button>
                    {c.status !== "ACTIVE" && (
                      <button type="button" onClick={() => void resetCircuit(c.id)} className="btn-secondary px-2 py-1 text-[11px]">
                        <RotateCcw size={11} /> 恢复
                      </button>
                    )}
                    <button type="button" onClick={() => void deleteChannel(c.id)} className="btn-secondary px-2 py-1 text-[11px] text-rose-300">
                      <Trash2 size={11} />
                    </button>
                  </td>
                </tr>
              ))}
              {channels.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-500">
                    暂无上游渠道，请在上方添加 API Key 或账号订阅反代渠道。
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Keys List */}
      <div className="admin-card p-4">
        <h2 className="text-xs font-semibold text-slate-200">客户 API Key（{keys.length}）</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-white/[0.06] text-[11px] text-slate-400">
              <tr>
                <th className="py-2 pr-3">前缀 / 备注</th>
                <th className="py-2 pr-3">订单 / 邮箱</th>
                <th className="py-2 pr-3">已用 / 总额（USD）</th>
                <th className="py-2 pr-3">状态</th>
                <th className="py-2 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {keys.map((k) => (
                <tr key={k.id}>
                  <td className="py-2.5 pr-3">
                    <code className="font-mono text-slate-100">{k.key_prefix}…</code>
                    <div className="text-[11px] text-slate-500">{k.label || "—"}</div>
                  </td>
                  <td className="py-2.5 pr-3 text-slate-400">
                    {k.order_no || "手动签发"}
                    {k.owner_email ? ` · ${k.owner_email}` : ""}
                  </td>
                  <td className="py-2.5 pr-3 text-slate-200">
                    ${k.used_usd.toFixed(4)} / ${k.credit_limit_usd.toFixed(2)}
                  </td>
                  <td className="py-2.5 pr-3">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] ${
                        k.status === "ACTIVE" ? "bg-emerald-400/15 text-emerald-300" : "bg-slate-600/30 text-slate-400"
                      }`}
                    >
                      {k.status}
                    </span>
                  </td>
                  <td className="py-2.5 text-right space-x-1.5">
                    <button type="button" onClick={() => void topupKey(k.id)} className="btn-secondary px-2 py-1 text-[11px]">
                      加额
                    </button>
                    {k.status === "ACTIVE" && (
                      <button type="button" onClick={() => void revokeKey(k.id)} className="btn-secondary px-2 py-1 text-[11px] text-rose-300">
                        吊销
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {keys.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-500">
                    暂无已签发的 API Key。
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Zero-Content Usage Logs */}
      <div className="admin-card p-4">
        <h2 className="text-xs font-semibold text-slate-200">零内容实时账单流水（最近 {logs.length} 条）</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-white/[0.06] text-[11px] text-slate-400">
              <tr>
                <th className="py-2 pr-3">模型 / 协议</th>
                <th className="py-2 pr-3">Tokens（In / Out / CacheRead）</th>
                <th className="py-2 pr-3">TTFT</th>
                <th className="py-2 pr-3">费用</th>
                <th className="py-2 text-right">状态</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-200">
                    {l.model} <span className="text-slate-500">({l.protocol})</span>
                  </td>
                  <td className="py-2 pr-3 text-slate-300">
                    {l.input_tokens} / {l.output_tokens} / <span className="text-cyan-300">{l.cache_read_tokens}</span>
                  </td>
                  <td className="py-2 pr-3 text-slate-400">{l.ttft_ms} ms</td>
                  <td className="py-2 pr-3 text-emerald-300">${l.cost_usd.toFixed(6)}</td>
                  <td className="py-2 text-right text-slate-300">{l.status_code}</td>
                </tr>
              ))}
              {logs.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-500">
                    暂无调用记录。
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
