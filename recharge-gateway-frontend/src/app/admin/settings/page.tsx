"use client";

import {
  ArrowUpRight,
  BellRing,
  Bitcoin,
  CheckCircle2,
  Coins,
  Copy,
  CreditCard,
  Loader2,
  MessageCircle,
  Package,
  Save,
  ServerCog,
  Settings2,
  ShieldCheck,
  WalletCards,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { CopyButton } from "@/components/CopyButton";
import { api } from "@/lib/api";
import { handleAdminError } from "@/lib/admin";
import { formatDateTime } from "@/lib/format";
import type { AdminSettings, FeishuEventOption } from "@/lib/types";

type FormValue = string | number | boolean;

type SettingsTab = "payment" | "crypto" | "fulfillment" | "support" | "operations";

/** Groups the long form so a tab shows a handful of fields instead of all of them. */
const SETTINGS_TABS: {
  key: SettingsTab;
  label: string;
  icon: typeof CreditCard;
  hint: string;
  readyKey: "payment_ready" | "crypto_ready" | "upstream_ready" | "support_ready" | "feishu_ready";
}[] = [
  { key: "payment", label: "收款通道", icon: CreditCard, hint: "微信/支付宝官方商户号", readyKey: "payment_ready" },
  { key: "crypto", label: "加密收款", icon: Bitcoin, hint: "自有钱包或 NOWPayments", readyKey: "crypto_ready" },
  { key: "fulfillment", label: "履约通道", icon: ServerCog, hint: "上游服务与自营卡池", readyKey: "upstream_ready" },
  { key: "support", label: "客服与通知", icon: MessageCircle, hint: "客服信息、飞书机器人", readyKey: "feishu_ready" },
  { key: "operations", label: "订单与邮件", icon: Package, hint: "支付有效期、SMTP", readyKey: "support_ready" },
];

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className="admin-label">{label}</span>
      {children}
      {hint && <span className="mt-1.5 block text-[9px] leading-4 text-slate-600">{hint}</span>}
    </label>
  );
}

function Toggle({
  label,
  description,
  checked,
  onChange,
}: {
  label: string;
  description?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <button
      type="button"
      onClick={() => onChange(!checked)}
      className="flex w-full items-center justify-between gap-4 rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-3 text-left transition hover:border-white/15"
    >
      <span>
        <span className="block text-[11px] text-slate-300">{label}</span>
        {description && <span className="mt-1 block text-[9px] leading-4 text-slate-600">{description}</span>}
      </span>
      <span className={`relative h-5 w-9 shrink-0 rounded-full transition ${checked ? "bg-brand-500" : "bg-slate-700"}`}>
        <span
          className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition ${checked ? "left-[18px]" : "left-0.5"}`}
        />
      </span>
    </button>
  );
}

function StatusChip({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] ${
        ok
          ? "border-emerald-400/20 bg-emerald-400/10 text-emerald-300"
          : "border-amber-400/20 bg-amber-400/10 text-amber-300"
      }`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {label}
    </span>
  );
}

/** Small dot used by the settings sidebar to show configured state at a glance. */

function Section({
  icon: Icon,
  title,
  description,
  children,
}: {
  icon: typeof Settings2;
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <section className="admin-card">
      <div className="flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-brand-400/15 bg-brand-500/[0.08] text-brand-300">
          <Icon size={16} />
        </span>
        <div>
          <h2 className="text-sm font-semibold text-slate-200">{title}</h2>
          <p className="mt-1 text-[10px] leading-5 text-slate-600">{description}</p>
        </div>
      </div>
      <div className="mt-5">{children}</div>
    </section>
  );
}

export default function AdminSettingsPage() {
  const [data, setData] = useState<AdminSettings | null>(null);
  const [values, setValues] = useState<Record<string, FormValue>>({});
  const [secrets, setSecrets] = useState<Record<string, string>>({});
  const [clearSecrets, setClearSecrets] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [testResult, setTestResult] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<SettingsTab>("payment");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await api<AdminSettings>("/api/v1/admin/settings");
      setData(result);
      setValues(result.values);
      setSecrets({});
      setClearSecrets([]);
    } catch (err) {
      setError(handleAdminError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const text = useCallback(
    (key: string, fallback = "") => {
      const value = values[key];
      return value === undefined || value === null ? fallback : String(value);
    },
    [values],
  );
  const bool = useCallback(
    (key: string, fallback = false) => {
      const value = values[key];
      return value === undefined || value === null ? fallback : Boolean(value);
    },
    [values],
  );

  function setValue(key: string, value: FormValue) {
    setSaved(false);
    setValues((current) => ({ ...current, [key]: value }));
  }

  const selectedEvents = useMemo(
    () => new Set(text("feishu_events").split(",").filter(Boolean)),
    [text],
  );

  function toggleEvent(option: FeishuEventOption) {
    const next = new Set(selectedEvents);
    if (next.has(option.key)) next.delete(option.key);
    else next.add(option.key);
    setValue("feishu_events", Array.from(next).join(","));
  }

  async function save(showToast = true): Promise<boolean> {
    setSaving(true);
    setError(null);
    setTestResult(null);
    try {
      const body: Record<string, FormValue> = { ...values };
      Object.entries(secrets).forEach(([key, value]) => {
        if (value.trim()) body[key] = value.trim();
      });
      const result = await api<AdminSettings>("/api/v1/admin/settings", {
        method: "PATCH",
        body: {
          values: body,
          clear_secrets: clearSecrets,
        },
      });
      setData(result);
      setValues(result.values);
      setSecrets({});
      setClearSecrets([]);
      if (showToast) {
        setSaved(true);
        window.setTimeout(() => setSaved(false), 2500);
      }
      return true;
    } catch (err) {
      setError(handleAdminError(err));
      return false;
    } finally {
      setSaving(false);
    }
  }

  async function testFeishu() {
    setTesting(true);
    setError(null);
    setTestResult(null);
    try {
      const ok = await save(false);
      if (!ok) return;
      const result = await api<{ result: { status: string; error?: string }; recent_notifications: AdminSettings["recent_notifications"] }>(
        "/api/v1/admin/feishu/test",
        { method: "POST" },
      );
      setTestResult(
        result.result.status === "sent"
          ? "测试消息已发送，请查看飞书群。"
          : `发送失败：${result.result.error || result.result.status}`,
      );
      setData((current) => (current ? { ...current, recent_notifications: result.recent_notifications } : current));
    } catch (err) {
      setError(handleAdminError(err));
    } finally {
      setTesting(false);
    }
  }

  function secretProps(key: string, label: string, configured: boolean, hint?: string) {
    return (
      <Field label={label} hint={hint}>
        <div className="flex gap-2">
          <input
            type="password"
            value={secrets[key] || ""}
            onChange={(event) => {
              setSaved(false);
              setSecrets((current) => ({ ...current, [key]: event.target.value }));
              setClearSecrets((current) => current.filter((item) => item !== key));
            }}
            placeholder={configured ? "已配置，留空保持不变" : "尚未配置"}
            className="admin-input min-w-0 flex-1 py-2.5"
            autoComplete="new-password"
          />
          {configured && (
            <button
              type="button"
              onClick={() => {
                setSecrets((current) => ({ ...current, [key]: "" }));
                setClearSecrets((current) => (current.includes(key) ? current : [...current, key]));
              }}
              className={`shrink-0 rounded-lg border px-2.5 text-[10px] ${
                clearSecrets.includes(key)
                  ? "border-rose-400/30 bg-rose-400/10 text-rose-300"
                  : "border-white/10 text-slate-500 hover:text-slate-300"
              }`}
            >
              {clearSecrets.includes(key) ? "将清除" : "清除"}
            </button>
          )}
        </div>
      </Field>
    );
  }

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <div className="skeleton h-10 w-48" />
        <div className="admin-card h-40" />
        <div className="admin-card h-64" />
      </div>
    );
  }

  if (!data) {
    return (
      <div className="admin-card flex flex-col items-center gap-3 py-20 text-center">
        <p className="text-sm text-slate-400">{error || "无法加载设置"}</p>
        <button type="button" onClick={() => void load()} className="btn-soft">重新加载</button>
      </div>
    );
  }

  return (
    <div>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">PLATFORM SETTINGS</p>
          <h1 className="mt-2 font-display text-[28px] font-bold tracking-tight text-white">系统设置</h1>
          <p className="mt-2 text-[11px] text-slate-500">
            支付、加密货币、上游、VCC、客服与飞书通知统一配置；密钥加密保存，页面不回显。
          </p>
        </div>
        <div className="flex items-center gap-2">
          {saved && (
            <span className="inline-flex items-center gap-1.5 text-[10px] text-emerald-300">
              <CheckCircle2 size={13} /> 已保存
            </span>
          )}
          <button type="button" onClick={() => void save()} disabled={saving} className="btn-primary py-2.5">
            {saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
            保存配置
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded-xl border border-rose-400/20 bg-rose-400/[0.07] px-4 py-3 text-[11px] text-rose-200">
          {error}
        </div>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-[224px_minmax(0,1fr)]">
        <nav className="flex gap-1.5 overflow-x-auto lg:sticky lg:top-[80px] lg:h-fit lg:flex-col lg:overflow-visible">
          {SETTINGS_TABS.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.key;
            const ready = data[tab.readyKey];
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setActiveTab(tab.key)}
                className={`flex shrink-0 items-center gap-2.5 rounded-xl border px-3 py-2.5 text-left transition lg:w-full ${
                  active
                    ? "border-brand-400/30 bg-brand-500/[0.12] text-white"
                    : "border-transparent text-slate-400 hover:bg-white/[0.04] hover:text-slate-200"
                }`}
              >
                <Icon size={15} className={active ? "text-brand-300" : "text-slate-500"} />
                <span className="flex-1">
                  <span className="block text-[11px] font-medium">{tab.label}</span>
                  <span className="mt-0.5 hidden text-[9px] text-slate-600 lg:block">{tab.hint}</span>
                </span>
                <span
                  className={`h-1.5 w-1.5 shrink-0 rounded-full ${ready ? "bg-emerald-400" : "bg-slate-700"}`}
                  title={ready ? "已配置" : "待配置"}
                />
              </button>
            );
          })}
        </nav>

        <div className="grid gap-4">
        <div className={activeTab === "payment" ? "grid gap-4 xl:grid-cols-2" : "hidden"}>
        <Section icon={CreditCard} title="支付通道" description="直接对接个体户官方微信/支付宝商户号。商品名统一脱敏为「前缀-订单号」，可在下方预览。">
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="支付模式">
              <select value={text("payment_mode", "mock")} onChange={(event) => setValue("payment_mode", event.target.value)} className="admin-input w-full py-2.5">
                <option value="mock">模拟支付</option>
                <option value="live">真实支付</option>
              </select>
            </Field>
            <Field label="官方支付网关" hint="决定用哪个商户号收款">
              <select value={text("payment_gateway", "wechat")} onChange={(event) => setValue("payment_gateway", event.target.value)} className="admin-input w-full py-2.5">
                <option value="wechat">微信支付 V3 Native</option>
                <option value="alipay">支付宝当面付</option>
              </select>
            </Field>
            <Field label="模拟支付按钮">
              <select value={bool("mock_payment_enabled", true) ? "true" : "false"} onChange={(event) => setValue("mock_payment_enabled", event.target.value === "true")} className="admin-input w-full py-2.5">
                <option value="true">允许（仅演示）</option>
                <option value="false">关闭</option>
              </select>
            </Field>
          </div>

          <Field label="商品名脱敏前缀" hint="只发送该前缀 + 订单号，避免触发官方风控">
            <input value={text("official_payment_subject_prefix")} onChange={(event) => setValue("official_payment_subject_prefix", event.target.value)} className="admin-input w-full py-2.5" />
          </Field>

          <p className="mt-4 text-[11px] font-medium text-slate-400">支付宝当面付（RSA2）</p>
          <div className="mt-2 grid gap-3 sm:grid-cols-2">
            <Field label="应用 AppID">
              <input value={text("alipay_app_id")} onChange={(event) => setValue("alipay_app_id", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="网关地址">
              <input value={text("alipay_api_base")} onChange={(event) => setValue("alipay_api_base", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            {secretProps("alipay_app_private_key", "应用私钥 PKCS8", data.secret_configured.alipay_app_private_key, "粘贴完整 PEM")}
            <Field label="支付宝公钥" hint="用于回调验签，非应用公钥">
              <textarea value={text("alipay_public_key")} onChange={(event) => setValue("alipay_public_key", event.target.value)} rows={3} className="admin-input w-full py-2.5 font-mono text-[10px]" />
            </Field>
            <Field label="支付宝回调地址" hint="在开放平台填写">
              <div className="flex gap-2">
                <input readOnly value={data.callbacks.alipay} className="admin-input min-w-0 flex-1 py-2.5 text-slate-500" />
                <CopyButton value={data.callbacks.alipay} compact />
              </div>
            </Field>
          </div>

          <p className="mt-5 text-[11px] font-medium text-slate-400">微信支付 V3 Native</p>
          <div className="mt-2 grid gap-3 sm:grid-cols-2">
            <Field label="AppID">
              <input value={text("wechat_app_id")} onChange={(event) => setValue("wechat_app_id", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="商户号">
              <input value={text("wechat_mch_id")} onChange={(event) => setValue("wechat_mch_id", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="证书序列号">
              <input value={text("wechat_mch_serial_no")} onChange={(event) => setValue("wechat_mch_serial_no", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="网关地址">
              <input value={text("wechat_api_base")} onChange={(event) => setValue("wechat_api_base", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            {secretProps("wechat_mch_private_key", "商户私钥 apiclient_key.pem", data.secret_configured.wechat_mch_private_key, "粘贴完整 PEM")}
            {secretProps("wechat_apiv3_key", "APIv3 密钥", data.secret_configured.wechat_apiv3_key, "32 字节，用于回调解密")}
            <Field label="平台公钥（可选）" hint="填写后额外校验回调签名">
              <textarea value={text("wechat_platform_public_key")} onChange={(event) => setValue("wechat_platform_public_key", event.target.value)} rows={3} className="admin-input w-full py-2.5 font-mono text-[10px]" />
            </Field>
            <Field label="微信回调地址" hint="在商户平台填写">
              <div className="flex gap-2">
                <input readOnly value={data.callbacks.wechat} className="admin-input min-w-0 flex-1 py-2.5 text-slate-500" />
                <CopyButton value={data.callbacks.wechat} compact />
              </div>
            </Field>
          </div>
        </Section>
        </div>

        <div className={activeTab === "crypto" ? "grid gap-4 xl:grid-cols-2" : "hidden"}>
        <Section icon={Bitcoin} title="加密货币支付" description="支持自建 USDT-TRC20 直收（资金直达自有钱包）或 NOWPayments 托管收银台。">
          <Toggle
            label="启用加密货币支付"
            description="保存后前台结算页会自动显示该选项"
            checked={bool("crypto_enabled")}
            onChange={(checked) => setValue("crypto_enabled", checked)}
          />
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <Field label="收款方式" hint="自建直收不经过第三方收银台">
              <select value={text("crypto_provider", "nowpayments")} onChange={(event) => setValue("crypto_provider", event.target.value)} className="admin-input w-full py-2.5">
                <option value="usdt_trc20">自建 USDT-TRC20 直收</option>
                <option value="nowpayments">NOWPayments 托管</option>
              </select>
            </Field>
            <Field label="USDT-TRC20 收款地址" hint="TRON 主网地址，只保存地址，不保存私钥">
              <input value={text("usdt_trc20_wallet_address")} onChange={(event) => setValue("usdt_trc20_wallet_address", event.target.value)} className="admin-input w-full py-2.5 font-mono text-[10px]" placeholder="T..." />
            </Field>
            {secretProps("tron_api_key", "TronGrid API Key（可选）", data.secret_configured.tron_api_key, "不填走公共节点，建议生产配置")}
            <Field label="TronGrid API 地址">
              <input value={text("tron_api_base", "https://api.trongrid.io")} onChange={(event) => setValue("tron_api_base", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="USDT-TRC20 合约">
              <input value={text("usdt_trc20_contract", "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t")} onChange={(event) => setValue("usdt_trc20_contract", event.target.value)} className="admin-input w-full py-2.5 font-mono text-[10px]" />
            </Field>
            <Field label="启用的直收币种" hint="逗号分隔；地址/API 未配置的币种不会展示">
              <input value={text("direct_crypto_coins", "USDT_TRC20")} onChange={(event) => setValue("direct_crypto_coins", event.target.value)} className="admin-input w-full py-2.5 font-mono text-[10px]" placeholder="USDT_TRC20,USDC_ERC20,ETH,BTC" />
            </Field>
            <Field label="USDC-ERC20 收款地址">
              <input value={text("usdc_erc20_wallet_address")} onChange={(event) => setValue("usdc_erc20_wallet_address", event.target.value)} className="admin-input w-full py-2.5 font-mono text-[10px]" placeholder="0x..." />
            </Field>
            <Field label="ETH 收款地址">
              <input value={text("eth_wallet_address")} onChange={(event) => setValue("eth_wallet_address", event.target.value)} className="admin-input w-full py-2.5 font-mono text-[10px]" placeholder="0x..." />
            </Field>
            <Field label="BTC 收款地址">
              <input value={text("btc_wallet_address")} onChange={(event) => setValue("btc_wallet_address", event.target.value)} className="admin-input w-full py-2.5 font-mono text-[10px]" placeholder="bc1... 或 1.../3..." />
            </Field>
            {secretProps("etherscan_api_key", "Etherscan API Key", data.secret_configured.etherscan_api_key, "ETH/USDC 自动确认必需")}
            <Field label="Etherscan API 地址">
              <input value={text("etherscan_api_base", "https://api.etherscan.io/v2/api")} onChange={(event) => setValue("etherscan_api_base", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="BTC API 地址">
              <input value={text("btc_api_base", "https://blockstream.info/api")} onChange={(event) => setValue("btc_api_base", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="ETH 确认数">
              <input type="number" value={text("eth_confirmations", "12")} onChange={(event) => setValue("eth_confirmations", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="BTC 确认数">
              <input type="number" value={text("btc_confirmations", "2")} onChange={(event) => setValue("btc_confirmations", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="ETH 人民币价（CNY/ETH）" hint="用于订单折算，需手动更新">
              <input type="number" step="0.01" value={text("crypto_eth_cny_rate", "0")} onChange={(event) => setValue("crypto_eth_cny_rate", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="BTC 人民币价（CNY/BTC）" hint="用于订单折算，需手动更新">
              <input type="number" step="0.01" value={text("crypto_btc_cny_rate", "0")} onChange={(event) => setValue("crypto_btc_cny_rate", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="账单有效期（分钟）">
              <input type="number" value={text("crypto_invoice_minutes", "30")} onChange={(event) => setValue("crypto_invoice_minutes", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="到账宽限（分钟）">
              <input type="number" value={text("crypto_payment_grace_minutes", "15")} onChange={(event) => setValue("crypto_payment_grace_minutes", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            {secretProps("nowpayments_api_key", "NOWPayments API Key", data.secret_configured.nowpayments_api_key)}
            {secretProps("nowpayments_ipn_secret", "NOWPayments IPN Secret", data.secret_configured.nowpayments_ipn_secret)}
            <Field label="CNY / USD 汇率" hint="用于把人民币订单金额折算成美元/USDT">
              <input type="number" step="0.01" value={text("crypto_cny_per_usd", "7.20")} onChange={(event) => setValue("crypto_cny_per_usd", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="NOWPayments 支持币种">
              <input value={text("crypto_supported_coins")} onChange={(event) => setValue("crypto_supported_coins", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="NOWPayments API 地址">
              <input value={text("nowpayments_api_base")} onChange={(event) => setValue("nowpayments_api_base", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="IPN 回调地址" hint="填写到 NOWPayments 后台">
              <div className="flex gap-2">
                <input readOnly value={data.callbacks.nowpayments} className="admin-input min-w-0 flex-1 py-2.5 text-slate-500" />
                <CopyButton value={data.callbacks.nowpayments} compact />
              </div>
            </Field>
          </div>
        </Section>
        </div>

        <div className={activeTab === "fulfillment" ? "grid gap-4 xl:grid-cols-2" : "hidden"}>
        <Section icon={ServerCog} title="上游代充通道" description="供应商密钥、套餐映射、取价测试与通路参数都在独立页面集中管理。">
          <Link
            href="/admin/channels/supplier"
            className="flex items-center justify-between rounded-xl border border-brand-400/15 bg-brand-500/[0.06] px-4 py-3 text-[11px] text-slate-300 transition hover:border-brand-400/30 hover:text-white"
          >
            <span>
              <span className="block text-slate-200">前往上游渠道</span>
              <span className="mt-1 block text-[10px] leading-5 text-slate-500">
                填写云枢密钥、绑定套餐、测试连接与实时取价
              </span>
            </span>
            <ArrowUpRight size={14} className="shrink-0 text-brand-300" />
          </Link>
          <p className="mt-3 text-[10px] leading-5 text-slate-600">
            通道模式：{text("upstream_mode", "mock") === "http" ? "真实 HTTP" : "模拟（不能接真实客户）"}
            。切换模式与启停履约开关都在上游渠道页完成。
          </p>
        </Section>
        </div>

        <div className={activeTab === "fulfillment" ? "grid gap-4 xl:grid-cols-2" : "hidden"}>
        <Section icon={WalletCards} title="自营 VCC 通道" description="RDVCC 卡池、美国住宅代理与 IMAP 3DS 邮箱。首次启用请保持演练模式。">
          <div className="grid gap-3 sm:grid-cols-2">
            <Toggle label="启用自营通道" checked={bool("self_vcc_enabled")} onChange={(checked) => setValue("self_vcc_enabled", checked)} />
            <Toggle label="演练模式" description="开启时停在提交支付前" checked={bool("self_vcc_dry_run", true)} onChange={(checked) => setValue("self_vcc_dry_run", checked)} />
            <Field label="全局路由策略" hint="UPSTREAM_ONLY 可作为维护期总开关">
              <select value={text("routing_policy", "HYBRID_SELF_FIRST")} onChange={(event) => setValue("routing_policy", event.target.value)} className="admin-input w-full py-2.5">
                <option value="HYBRID_SELF_FIRST">自营优先，失败降级上游</option>
                <option value="SELF_VCC_ONLY">仅自营</option>
                <option value="UPSTREAM_ONLY">仅上游</option>
              </select>
            </Field>
            <Toggle label="支付成功后自动取消续订" description="尽力而为；失败会提示人工确认" checked={bool("self_vcc_cancel_autorenew", true)} onChange={(checked) => setValue("self_vcc_cancel_autorenew", checked)} />
            <Field label="菲律宾区最低余额（USD）">
              <input type="number" step="0.01" value={text("self_vcc_ph_min_balance", "18.5")} onChange={(event) => setValue("self_vcc_ph_min_balance", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="美区最低余额（USD）">
              <input type="number" step="0.01" value={text("self_vcc_us_min_balance", "22")} onChange={(event) => setValue("self_vcc_us_min_balance", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="连续失败挂起阈值" hint="单次拒付先进入冷却，达到该次数才挂起">
              <input type="number" min="1" value={text("vcc_max_consecutive_failures", "3")} onChange={(event) => setValue("vcc_max_consecutive_failures", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="拒付冷却分钟数">
              <input type="number" min="1" value={text("vcc_cooldown_minutes", "30")} onChange={(event) => setValue("vcc_cooldown_minutes", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="卡池低水位预警" hint="可用卡片低于该数量时推送飞书/邮件">
              <input type="number" min="1" value={text("vcc_pool_watermark", "5")} onChange={(event) => setValue("vcc_pool_watermark", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="运维告警邮箱" hint="留空则发到发件邮箱">
              <input value={text("ops_alert_email")} onChange={(event) => setValue("ops_alert_email", event.target.value)} className="admin-input w-full py-2.5" placeholder="ops@example.com" />
            </Field>
            {secretProps("ph_residential_proxy_url", "菲律宾住宅代理 URL", data.secret_configured.ph_residential_proxy_url, "优先用于 ₱999 结账")}
            {secretProps("us_residential_proxy_url", "美国住宅代理 URL", data.secret_configured.us_residential_proxy_url, "用于美区 $20 兜底")}
            <Field label="美国 BIN 白名单">
              <input value={text("us_bin_allowlist")} onChange={(event) => setValue("us_bin_allowlist", event.target.value)} className="admin-input w-full py-2.5" placeholder="逗号分隔，可留空" />
            </Field>
            <Field label="结账 URL 模板（可选）" hint="支持 {access_token} {user_id} {region} {currency} {amount}">
              <input value={text("rdvcc_checkout_url_template")} onChange={(event) => setValue("rdvcc_checkout_url_template", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="允许的结账域名" hint="银行卡/CVV 只会填入这些 HTTPS 域名">
              <input value={text("rdvcc_checkout_allowed_hosts", "chatgpt.com,*.openai.com,stripe.com,*.stripe.com")} onChange={(event) => setValue("rdvcc_checkout_allowed_hosts", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="代理健康检查地址">
              <input value={text("proxy_health_url")} onChange={(event) => setValue("proxy_health_url", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="IMAP 主机">
              <input value={text("rdvcc_imap_host")} onChange={(event) => setValue("rdvcc_imap_host", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="IMAP 端口">
              <input type="number" value={text("rdvcc_imap_port", "993")} onChange={(event) => setValue("rdvcc_imap_port", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="IMAP 用户">
              <input value={text("rdvcc_imap_user")} onChange={(event) => setValue("rdvcc_imap_user", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            {secretProps("rdvcc_imap_password", "IMAP 密码/授权码", data.secret_configured.rdvcc_imap_password)}
            <Field label="3DS 发件人关键词">
              <input value={text("rdvcc_3ds_sender")} onChange={(event) => setValue("rdvcc_3ds_sender", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="验证码正则">
              <input value={text("rdvcc_3ds_code_regex")} onChange={(event) => setValue("rdvcc_3ds_code_regex", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
          </div>
        </Section>
        </div>

        <div className={activeTab === "support" ? "grid gap-4 xl:grid-cols-2" : "hidden"}>
        <Section icon={MessageCircle} title="客服设置" description="客服微信号与在线时间会直接显示在帮助中心，无需重新构建前端。">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="客服微信">
              <input value={text("support_wechat")} onChange={(event) => setValue("support_wechat", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="在线时间">
              <input value={text("support_hours")} onChange={(event) => setValue("support_hours", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
          </div>
        </Section>
        </div>

        <div className={activeTab === "support" ? "grid gap-4 xl:grid-cols-2" : "hidden"}>
        <Section icon={BellRing} title="飞书管理通知" description="配置飞书自定义机器人 Webhook，并勾选需要通知的生产事件。">
          <div className="grid gap-3 sm:grid-cols-2">
            {secretProps("feishu_webhook_url", "飞书 Webhook URL", data.secret_configured.feishu_webhook_url, "群机器人 → 添加自定义机器人 → 复制 Webhook")}
            {secretProps("feishu_secret", "签名校验 Secret", data.secret_configured.feishu_secret, "可选；启用签名校验时填写")}
            <Field label="库存预警阈值">
              <input type="number" value={text("feishu_low_stock_threshold", "5")} onChange={(event) => setValue("feishu_low_stock_threshold", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Toggle label="严重事件 @所有人" description="仅警告/错误级别通知生效" checked={bool("feishu_mention_all")} onChange={(checked) => setValue("feishu_mention_all", checked)} />
          </div>
          <div className="mt-3">
            <Toggle
              label="启用飞书通知"
              description="保存后在后台产生勾选的事件时发送"
              checked={bool("feishu_enabled")}
              onChange={(checked) => setValue("feishu_enabled", checked)}
            />
          </div>
          <div className="mt-4">
            <p className="admin-label">通知事件</p>
            <div className="grid gap-2 sm:grid-cols-2">
              {data.feishu_event_options.map((option) => {
                const checked = selectedEvents.has(option.key);
                return (
                  <button
                    type="button"
                    key={option.key}
                    onClick={() => toggleEvent(option)}
                    className={`flex items-start gap-3 rounded-xl border px-3 py-2.5 text-left transition ${
                      checked ? "border-brand-400/25 bg-brand-500/[0.07]" : "border-white/[0.06] bg-white/[0.015] hover:border-white/15"
                    }`}
                  >
                    <span className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border ${checked ? "border-brand-400 bg-brand-500 text-white" : "border-slate-600"}`}>
                      {checked && <CheckCircle2 size={11} />}
                    </span>
                    <span>
                      <span className="block text-[10px] text-slate-300">{option.label}</span>
                      <span className="mt-0.5 block text-[9px] leading-4 text-slate-600">{option.description}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <button type="button" onClick={() => void testFeishu()} disabled={testing || saving} className="btn-soft py-2.5">
              {testing ? <Loader2 size={13} className="animate-spin" /> : <BellRing size={13} />}
              {testing ? "正在发送..." : "保存并发送测试消息"}
            </button>
            {testResult && (
              <span className={`text-[10px] ${testResult.startsWith("测试消息") ? "text-emerald-300" : "text-rose-300"}`}>
                {testResult}
              </span>
            )}
          </div>
          <div className="mt-4">
            <p className="admin-label">最近通知</p>
            {data.recent_notifications.length ? (
              <div className="overflow-hidden rounded-xl border border-white/[0.06]">
                <table className="admin-table text-[10px]">
                  <thead>
                    <tr><th>事件</th><th>状态</th><th>时间</th><th>说明</th></tr>
                  </thead>
                  <tbody>
                    {data.recent_notifications.map((item) => (
                      <tr key={item.id}>
                        <td className="text-slate-400">{item.title}</td>
                        <td className={item.status === "sent" ? "text-emerald-300" : "text-rose-300"}>{item.status === "sent" ? "已发送" : "失败"}</td>
                        <td className="text-slate-600">{formatDateTime(item.created_at)}</td>
                        <td className="max-w-[180px] truncate text-slate-600">{item.error || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-[10px] text-slate-600">还没有通知记录。</p>
            )}
          </div>
        </Section>
        </div>

        <div className={activeTab === "operations" ? "grid gap-4 xl:grid-cols-2" : "hidden"}>
        <Section icon={Package} title="订单、库存与自动化履约" description="控制支付有效期、缺货策略与 JIT 成品号自动升级引擎。">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="订单支付有效期（分钟）">
              <input type="number" value={text("order_expire_minutes", "15")} onChange={(event) => setValue("order_expire_minutes", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Toggle
              label="缺货时拦截下单"
              description="关闭后允许缺货下单，订单会进入备货状态并在补货后自动交付"
              checked={bool("enforce_stock", true)}
              onChange={(checked) => setValue("enforce_stock", checked)}
            />
            <Toggle
              label="启用 JIT 现充成品号"
              description="支付后再自动锁定白号并升级，避免预充账号空耗有效期"
              checked={bool("jit_fulfillment_enabled", true)}
              onChange={(checked) => setValue("jit_fulfillment_enabled", checked)}
            />
            <Toggle
              label="空架允许备货下单"
              description="本地无现货但有上游/人工保障时保持商品可下单"
              checked={bool("manual_backorder_enabled", true)}
              onChange={(checked) => setValue("manual_backorder_enabled", checked)}
            />
          </div>
        </Section>

        <Section icon={ShieldCheck} title="交易风控与限频防刷" description="控制大额/小额下单频率、支付 IP 一致性、同 IP 多号拦截与未支付单上限，保存后 2 秒内生效。">
          <div className="grid gap-3 sm:grid-cols-2">
            <Toggle
              label="启用交易风控与限频保护"
              description="生产环境建议常开；拦截一次性临时邮箱、大额/小额刷单与同 IP 多号操作"
              checked={bool("order_risk_limits_enabled", true)}
              onChange={(checked) => setValue("order_risk_limits_enabled", checked)}
            />
            <Toggle
              label="支付 IP 必须与下单 IP 一致"
              description="防止异地代付或扫单；IP 不一致时拦截支付并写入安全审计日志"
              checked={bool("enforce_payment_ip_match", true)}
              onChange={(checked) => setValue("enforce_payment_ip_match", checked)}
            />
            <Field label="大额订单门槛（元）" hint="满该金额按大额周期限单，默认 ¥200">
              <input type="number" value={text("large_order_threshold_cny", "200")} onChange={(event) => setValue("large_order_threshold_cny", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="大额订单限单周期（小时）" hint="每人/每 IP 在该周期内限 1 单，默认 24 小时">
              <input type="number" value={text("large_order_window_hours", "24")} onChange={(event) => setValue("large_order_window_hours", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="小额订单冷却时间（分钟）" hint="低于大额门槛的订单每人每 N 分钟限 1 单，默认 30 分钟">
              <input type="number" value={text("small_order_cooldown_minutes", "30")} onChange={(event) => setValue("small_order_cooldown_minutes", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="未支付单并发上限（邮箱 / IP）" hint="防止连续下未支付单耗尽资源">
              <div className="grid grid-cols-2 gap-2">
                <input type="number" value={text("max_pending_orders_per_email", "3")} onChange={(event) => setValue("max_pending_orders_per_email", event.target.value)} className="admin-input w-full py-2.5" placeholder="单邮箱上限" />
                <input type="number" value={text("max_pending_orders_per_ip", "5")} onChange={(event) => setValue("max_pending_orders_per_ip", event.target.value)} className="admin-input w-full py-2.5" placeholder="单 IP 上限" />
              </div>
            </Field>
          </div>
        </Section>

        <Section icon={MessageCircle} title="SMTP 发货邮件（可选）" description="系统不依赖邮件；配置后支付与 JIT 交付完成会自动异步发信。">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="SMTP 主机">
              <input value={text("smtp_host")} onChange={(event) => setValue("smtp_host", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="端口">
              <input type="number" value={text("smtp_port", "465")} onChange={(event) => setValue("smtp_port", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="SMTP 用户">
              <input value={text("smtp_user")} onChange={(event) => setValue("smtp_user", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            {secretProps("smtp_password", "SMTP 密码/授权码", data.secret_configured.smtp_password)}
            <Field label="发件人">
              <input value={text("smtp_from")} onChange={(event) => setValue("smtp_from", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="SSL">
              <select value={bool("smtp_use_ssl", true) ? "true" : "false"} onChange={(event) => setValue("smtp_use_ssl", event.target.value === "true")} className="admin-input w-full py-2.5">
                <option value="true">SSL（465）</option>
                <option value="false">STARTTLS</option>
              </select>
            </Field>
          </div>
        </Section>

        <Section
          icon={ShieldCheck}
          title="第三方快捷登录（Google / GitHub OAuth2）"
          description="填写后前台登录页自动显示 Google / GitHub 一键登录按钮；未填写则自动隐藏，支持热更新生效。"
        >
          <div className="mb-3 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3.5 py-2.5 text-[11px] text-slate-400 space-y-1">
            <div>
              Google 回调地址：<code className="text-cyan-300">https://moliply.shop/api/v1/auth/oauth/google/callback</code>
            </div>
            <div>
              GitHub 回调地址：<code className="text-cyan-300">https://moliply.shop/api/v1/auth/oauth/github/callback</code>
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Google OAuth Client ID">
              <input value={text("google_oauth_client_id")} onChange={(event) => setValue("google_oauth_client_id", event.target.value)} className="admin-input w-full py-2.5" placeholder="xxxx.apps.googleusercontent.com" />
            </Field>
            {secretProps("google_oauth_client_secret", "Google OAuth Client Secret", data.secret_configured.google_oauth_client_secret)}
            <Field label="GitHub OAuth Client ID">
              <input value={text("github_oauth_client_id")} onChange={(event) => setValue("github_oauth_client_id", event.target.value)} className="admin-input w-full py-2.5" placeholder="Ov23li..." />
            </Field>
            {secretProps("github_oauth_client_secret", "GitHub OAuth Client Secret", data.secret_configured.github_oauth_client_secret)}
          </div>
        </Section>

        <Section icon={Settings2} title="SMS 自助接码渠道（Non-VoIP）" description="配置 SMSPool / 5sim 密钥与接码窗口，支持主备自动故障转移。">
          <div className="grid gap-3 sm:grid-cols-2">
            {secretProps("smspool_api_key", "SMSPool API Key", data.secret_configured.smspool_api_key)}
            {secretProps("fivesim_api_key", "5sim Bearer Token", data.secret_configured.fivesim_api_key)}
            <Field label="默认首选上游" hint="留空按权重自动选择">
              <select value={text("sms_default_provider")} onChange={(event) => setValue("sms_default_provider", event.target.value)} className="admin-input w-full py-2.5">
                <option value="">按权重自动选择</option>
                <option value="smspool">SMSPool</option>
                <option value="fivesim">5sim</option>
              </select>
            </Field>
            <Field label="接码有效期（秒）">
              <input type="number" value={text("sms_receive_window_seconds", "120")} onChange={(event) => setValue("sms_receive_window_seconds", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="免费换号最短等待（秒）">
              <input type="number" value={text("sms_cancel_min_seconds", "45")} onChange={(event) => setValue("sms_cancel_min_seconds", event.target.value)} className="admin-input w-full py-2.5" />
            </Field>
            <Field label="SMSPool / 5sim 权重">
              <div className="grid grid-cols-2 gap-2">
                <input type="number" value={text("sms_weight_smspool", "50")} onChange={(event) => setValue("sms_weight_smspool", event.target.value)} className="admin-input w-full py-2.5" placeholder="SMSPool" />
                <input type="number" value={text("sms_weight_fivesim", "50")} onChange={(event) => setValue("sms_weight_fivesim", event.target.value)} className="admin-input w-full py-2.5" placeholder="5sim" />
              </div>
            </Field>
          </div>
        </Section>
        </div>
        </div>
      </div>

      <div className="mt-5 flex items-center justify-between gap-3 rounded-2xl border border-white/[0.06] bg-white/[0.015] px-4 py-3">
        <p className="text-[10px] leading-5 text-slate-600">
          密钥保存后不会回显；设置通过数据库覆盖环境变量，约 2 秒内生效。管理员密码、AES 主密钥和域名仍由 `.env` 管理。
        </p>
        <button type="button" onClick={() => void save()} disabled={saving} className="btn-primary shrink-0 py-2.5">
          {saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
          保存配置
        </button>
      </div>
    </div>
  );
}
