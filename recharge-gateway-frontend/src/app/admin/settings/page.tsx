"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowUpRight,
  BellRing,
  Bitcoin,
  CheckCircle2,
  ChevronDown,
  CreditCard,
  KeyRound,
  Loader2,
  Mail,
  MessageCircle,
  RotateCcw,
  Save,
  Search,
  ServerCog,
  ShieldCheck,
  Smartphone,
  Sparkles,
  WalletCards,
  X,
} from "lucide-react";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { CopyButton } from "@/components/CopyButton";
import { api } from "@/lib/api";
import { handleAdminError } from "@/lib/admin";
import { formatDateTime } from "@/lib/format";
import type { AdminSettings, FeishuEventOption } from "@/lib/types";

type FormValue = string | number | boolean;
type PillarKey = "payment" | "risk" | "fulfillment" | "notify";

const PILLARS: {
  key: PillarKey;
  label: string;
  hint: string;
  icon: typeof CreditCard;
}[] = [
  { key: "payment", label: "收款工作台", hint: "微信 · 支付宝 · Stripe · USDT", icon: CreditCard },
  { key: "risk", label: "订单与风控", hint: "超时 · 缺货备货 · 防刷限频", icon: ShieldCheck },
  { key: "fulfillment", label: "自动履约引擎", hint: "代充 · Claude · VCC · 接码", icon: ServerCog },
  { key: "notify", label: "客服、通知与登录", hint: "微信号 · 飞书 · OAuth · 邮件", icon: MessageCircle },
];

function SettingsUrlSync({
  onSync,
}: {
  onSync: (tab: string, q: string) => void;
}) {
  const searchParams = useSearchParams();
  const tab = searchParams.get("tab") || "";
  const q = searchParams.get("q") || "";
  useEffect(() => {
    onSync(tab, q);
  }, [tab, q, onSync]);
  return null;
}

function StatusPill({ tone, label }: { tone: "good" | "warn" | "off"; label: string }) {
  const cls =
    tone === "good"
      ? "border-emerald-400/30 bg-emerald-400/10 text-emerald-300"
      : tone === "warn"
        ? "border-amber-400/30 bg-amber-400/10 text-amber-200"
        : "border-white/10 bg-white/[0.04] text-slate-400";
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${cls}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {label}
    </span>
  );
}

function Field({
  label,
  hint,
  dirty,
  children,
}: {
  label: string;
  hint?: string;
  dirty?: boolean;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className="admin-label flex items-center justify-between gap-2">
        <span>{label}</span>
        {dirty && <span className="font-mono text-[10px] text-sky-400">● 已修改</span>}
      </span>
      {children}
      {hint && <span className="mt-1.5 block text-[11px] leading-4 text-slate-400">{hint}</span>}
    </label>
  );
}

function SwitchRow({
  label,
  description,
  checked,
  dirty,
  onChange,
}: {
  label: string;
  description?: string;
  checked: boolean;
  dirty?: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <button
      type="button"
      onClick={() => onChange(!checked)}
      className={`flex w-full items-center justify-between gap-4 rounded-xl border px-4 py-3.5 text-left transition ${
        checked
          ? "border-sky-400/30 bg-sky-500/[0.07]"
          : "border-white/[0.08] bg-white/[0.02] hover:border-white/20"
      }`}
    >
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-2 text-[13px] font-medium text-slate-100">
          {label}
          {dirty && <span className="font-mono text-[10px] text-sky-400">● 已改</span>}
        </span>
        {description && <span className="mt-1 block text-[11.5px] leading-5 text-slate-400">{description}</span>}
      </span>
      <span className={`relative h-6 w-11 shrink-0 rounded-full transition ${checked ? "bg-sky-500" : "bg-slate-700"}`}>
        <span
          className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition ${
            checked ? "left-[22px]" : "left-0.5"
          }`}
        />
      </span>
    </button>
  );
}

function AccordionCard({
  icon: Icon,
  title,
  subtitle,
  status,
  open,
  onToggle,
  children,
}: {
  icon: typeof CreditCard;
  title: string;
  subtitle: string;
  status: React.ReactNode;
  open: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  return (
    <section className="overflow-hidden rounded-2xl border border-white/[0.09] bg-[#0a1322]/95 transition">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left transition hover:bg-white/[0.025]"
      >
        <div className="flex min-w-0 items-center gap-3.5">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-sky-400/20 bg-sky-500/10 text-sky-300">
            <Icon size={18} />
          </span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-sm font-semibold text-white">{title}</h2>
              {status}
            </div>
            <p className="mt-0.5 truncate text-xs text-slate-400">{subtitle}</p>
          </div>
        </div>
        <span className="inline-flex shrink-0 items-center gap-1 text-xs text-slate-400">
          <span className="hidden sm:inline">{open ? "收起" : "展开配置"}</span>
          <ChevronDown size={16} className={`transition ${open ? "rotate-180 text-sky-300" : ""}`} />
        </span>
      </button>

      {open && <div className="border-t border-white/[0.07] px-5 py-5">{children}</div>}
    </section>
  );
}

export default function AdminSettingsPage() {
  const [data, setData] = useState<AdminSettings | null>(null);
  const [initialValues, setInitialValues] = useState<Record<string, FormValue>>({});
  const [values, setValues] = useState<Record<string, FormValue>>({});
  const [secrets, setSecrets] = useState<Record<string, string>>({});
  const [clearSecrets, setClearSecrets] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [smsProbing, setSmsProbing] = useState(false);
  const [smsProbeResult, setSmsProbeResult] = useState<{ ok: boolean; detail: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [savedToast, setSavedToast] = useState(false);
  const [testResult, setTestResult] = useState<string | null>(null);

  const [pillar, setPillar] = useState<PillarKey>("payment");
  const [searchQuery, setSearchQuery] = useState("");
  const [openCards, setOpenCards] = useState<Record<string, boolean>>({
    wechat: true,
    alipay: false,
    stripe: true,
    crypto: false,
    vcc: false,
    sms: false,
    feishu: true,
    oauth: false,
    smtp: false,
  });

  const handleUrlSync = useCallback((urlTab: string, urlQ: string) => {
    if (urlTab === "payment" || urlTab === "risk" || urlTab === "fulfillment" || urlTab === "notify") {
      setPillar(urlTab);
    } else if (urlTab === "crypto") {
      setPillar("payment");
      setOpenCards((prev) => ({ ...prev, crypto: true }));
    } else if (urlTab === "operations") {
      setPillar("risk");
    } else if (urlTab === "support") {
      setPillar("notify");
    }
    if (urlQ) setSearchQuery(urlQ);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await api<AdminSettings>("/api/v1/admin/settings");
      setData(result);
      setInitialValues(result.values);
      setValues(result.values);
      setSecrets({});
      setClearSecrets([]);
      const gw = String(result.values.payment_gateway || "wechat");
      setOpenCards((prev) => ({
        ...prev,
        wechat: gw === "wechat",
        alipay: gw === "alipay",
        stripe: Boolean(result.values.stripe_enabled ?? true),
        crypto: Boolean(result.values.crypto_enabled),
        vcc: Boolean(result.values.self_vcc_enabled),
      }));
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

  const isDirtyKey = useCallback(
    (key: string) => {
      if (secrets[key]?.trim()) return true;
      if (clearSecrets.includes(key)) return true;
      if (!(key in values) && !(key in initialValues)) return false;
      return String(values[key] ?? "") !== String(initialValues[key] ?? "");
    },
    [values, initialValues, secrets, clearSecrets],
  );

  const dirtyCount = useMemo(() => {
    const changedValKeys = Object.keys(values).filter(
      (k) => String(values[k] ?? "") !== String(initialValues[k] ?? ""),
    );
    const typedSecrets = Object.keys(secrets).filter((k) => secrets[k]?.trim());
    return new Set([...changedValKeys, ...typedSecrets, ...clearSecrets]).size;
  }, [values, initialValues, secrets, clearSecrets]);

  function setValue(key: string, value: FormValue) {
    setSavedToast(false);
    setValues((current) => ({ ...current, [key]: value }));
  }

  function discardChanges() {
    setValues(initialValues);
    setSecrets({});
    setClearSecrets([]);
    setError(null);
  }

  const save = useCallback(
    async (showToast = true): Promise<boolean> => {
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
        setInitialValues(result.values);
        setValues(result.values);
        setSecrets({});
        setClearSecrets([]);
        if (showToast) {
          setSavedToast(true);
          window.setTimeout(() => setSavedToast(false), 2800);
        }
        return true;
      } catch (err) {
        setError(handleAdminError(err));
        return false;
      } finally {
        setSaving(false);
      }
    },
    [values, secrets, clearSecrets],
  );

  // Support Ctrl+S / Cmd+S instant save
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (!saving && dirtyCount > 0) {
          void save(true);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [save, saving, dirtyCount]);

  async function testFeishu() {
    setTesting(true);
    setError(null);
    setTestResult(null);
    try {
      const ok = await save(false);
      if (!ok) return;
      const result = await api<{
        result: { status: string; error?: string };
        recent_notifications: AdminSettings["recent_notifications"];
      }>("/api/v1/admin/feishu/test", { method: "POST" });
      setTestResult(
        result.result.status === "sent"
          ? "✓ 测试通知已送达飞书群"
          : `发送失败：${result.result.error || result.result.status}`,
      );
      setData((current) => (current ? { ...current, recent_notifications: result.recent_notifications } : current));
    } catch (err) {
      setError(handleAdminError(err));
    } finally {
      setTesting(false);
    }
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

  function toggleCard(id: string) {
    setOpenCards((prev) => ({ ...prev, [id]: !prev[id] }));
  }

  function secretField(key: string, label: string, configured: boolean, hint?: string) {
    const dirty = Boolean(secrets[key]?.trim()) || clearSecrets.includes(key);
    return (
      <Field label={label} hint={hint} dirty={dirty}>
        <div className="flex gap-2">
          <input
            type="password"
            value={secrets[key] || ""}
            onChange={(event) => {
              setSavedToast(false);
              setSecrets((current) => ({ ...current, [key]: event.target.value }));
              setClearSecrets((current) => current.filter((item) => item !== key));
            }}
            placeholder={
              clearSecrets.includes(key)
                ? "保存后将清除已存密钥"
                : configured
                  ? "● 已加密配置（留空保持不变，输入则覆盖）"
                  : "粘贴密钥，保存后加密存储不回显"
            }
            className="admin-input min-w-0 flex-1"
            autoComplete="new-password"
          />
          {configured && (
            <button
              type="button"
              onClick={() => {
                setSecrets((current) => ({ ...current, [key]: "" }));
                setClearSecrets((current) =>
                  current.includes(key) ? current.filter((x) => x !== key) : [...current, key],
                );
              }}
              className={`shrink-0 rounded-xl border px-3 text-xs transition ${
                clearSecrets.includes(key)
                  ? "border-rose-400/40 bg-rose-500/15 text-rose-200"
                  : "border-white/10 text-slate-400 hover:border-white/25 hover:text-slate-200"
              }`}
            >
              {clearSecrets.includes(key) ? "取消清除" : "清除"}
            </button>
          )}
        </div>
      </Field>
    );
  }

  // Keyword matching helper so typing in the search box filters across ALL pillars at once
  const qNorm = searchQuery.trim().toLowerCase();
  const isFiltering = qNorm.length > 0;
  const matches = (keywords: string) => !isFiltering || keywords.toLowerCase().includes(qNorm);

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <div className="skeleton h-14 w-full" />
        <div className="grid gap-4 lg:grid-cols-[232px_1fr]">
          <div className="admin-card h-64" />
          <div className="admin-card h-96" />
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="admin-card flex flex-col items-center gap-3 py-20 text-center">
        <p className="text-sm text-slate-300">{error || "无法加载系统设置"}</p>
        <button type="button" onClick={() => void load()} className="btn-soft">
          重新加载
        </button>
      </div>
    );
  }

  const wechatReady = Boolean(
    text("wechat_app_id") &&
      text("wechat_mch_id") &&
      text("wechat_mch_serial_no") &&
      data.secret_configured.wechat_mch_private_key &&
      data.secret_configured.wechat_apiv3_key,
  );
  const alipayReady = Boolean(
    text("alipay_app_id") && data.secret_configured.alipay_app_private_key && text("alipay_public_key"),
  );
  const stripeReady = Boolean(data.stripe_ready || data.secret_configured.stripe_secret_key);
  const oauthReady = Boolean(
    (text("google_oauth_client_id") && data.secret_configured.google_oauth_client_secret) ||
      (text("github_oauth_client_id") && data.secret_configured.github_oauth_client_secret),
  );
  const smtpReady = Boolean(text("smtp_host") && text("smtp_user") && data.secret_configured.smtp_password);
  const smsReady = Boolean(
    data.sms_ready ||
      data.secret_configured.herosms_api_key ||
      data.secret_configured.smspool_api_key ||
      data.secret_configured.fivesim_api_key,
  );

  async function probeHeroSms() {
    setSmsProbing(true);
    setSmsProbeResult(null);
    try {
      const res = await api<{
        herosms: { ok: boolean; detail: string; balance: number | null };
      }>("/api/v1/admin/sms/probe", {
        method: "POST",
        body: {
          herosms_api_key: secrets.herosms_api_key || "",
          herosms_api_base: text("herosms_api_base"),
        },
      });
      setSmsProbeResult({ ok: res.herosms.ok, detail: res.herosms.detail });
    } catch (err) {
      setSmsProbeResult({ ok: false, detail: handleAdminError(err) });
    } finally {
      setSmsProbing(false);
    }
  }

  const showPillar = (key: PillarKey) => isFiltering || pillar === key;

  return (
    <div className="pb-24">
      <Suspense fallback={null}>
        <SettingsUrlSync onSync={handleUrlSync} />
      </Suspense>

      {/* Top Header + Instant Filter Bar */}
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-white sm:text-[28px]">
            系统设置中心
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            按业务场景渐进展开，未启用的通道自动折叠降噪；保存后 2 秒内热更新生效（支持{" "}
            <kbd className="rounded border border-white/15 bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px]">
              Ctrl+S
            </kbd>{" "}
            快捷保存）。
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <div className="relative flex-1 sm:w-[290px]">
            <Search size={15} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="快速定位：微信 / Stripe / USDT / 风控 / 客服…"
              className="admin-input w-full pl-9 pr-8"
              aria-label="搜索系统配置项"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-slate-400 hover:text-white"
                aria-label="清空搜索"
              >
                <X size={14} />
              </button>
            )}
          </div>

          <button
            type="button"
            onClick={() => void save(true)}
            disabled={saving}
            className="inline-flex h-10 shrink-0 items-center gap-2 rounded-xl bg-sky-400 px-4 text-xs font-semibold text-slate-950 transition hover:bg-sky-300 disabled:opacity-55"
          >
            {saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />}
            <span>保存设置</span>
          </button>
        </div>
      </div>

      {savedToast && (
        <div className="mt-4 flex items-center gap-2 rounded-xl border border-emerald-400/30 bg-emerald-500/10 px-4 py-3 text-xs font-medium text-emerald-200">
          <CheckCircle2 size={15} className="text-emerald-400" />
          配置已加密写入数据库并实时生效。
        </div>
      )}

      {error && (
        <div className="mt-4 rounded-xl border border-rose-400/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-[236px_minmax(0,1fr)]">
        {/* Left 4-Pillar Navigation */}
        <nav className="flex gap-2 overflow-x-auto lg:sticky lg:top-[84px] lg:h-fit lg:flex-col lg:overflow-visible">
          {PILLARS.map((item) => {
            const Icon = item.icon;
            const active = !isFiltering && pillar === item.key;
            const pillarReady =
              item.key === "payment"
                ? data.payment_ready || stripeReady || data.crypto_ready
                : item.key === "risk"
                  ? bool("order_risk_limits_enabled", true)
                  : item.key === "fulfillment"
                    ? data.upstream_ready || bool("self_vcc_enabled")
                    : data.support_ready || data.feishu_ready;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => {
                  setSearchQuery("");
                  setPillar(item.key);
                }}
                className={`flex shrink-0 items-center gap-3 rounded-xl border px-3.5 py-3 text-left transition lg:w-full ${
                  active
                    ? "border-sky-400/40 bg-sky-500/15 text-white"
                    : "border-white/[0.06] bg-[#0a1322]/60 text-slate-300 hover:border-white/15 hover:text-white"
                }`}
              >
                <Icon size={16} className={active ? "text-sky-300" : "text-slate-400"} />
                <span className="min-w-0 flex-1">
                  <span className="block text-[13px] font-semibold leading-none">{item.label}</span>
                  <span className="mt-1.5 hidden truncate text-[11px] text-slate-400 lg:block">{item.hint}</span>
                </span>
                <span
                  className={`h-2 w-2 shrink-0 rounded-full ${pillarReady ? "bg-emerald-400" : "bg-slate-600"}`}
                  title={pillarReady ? "已就绪" : "默认/待配"}
                />
              </button>
            );
          })}
        </nav>

        {/* Right Progressive-Disclosure Panels */}
        <div className="space-y-4">
          {/* ==================== PILLAR 1: PAYMENT WORKBENCH ==================== */}
          {showPillar("payment") && (
            <>
              {matches("收款模式 真实支付 模拟支付 脱敏前缀 官方支付网关 payment_mode") && (
                <section className="admin-card">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h2 className="text-sm font-semibold text-white">全局收款模式与合规账单前缀</h2>
                      <p className="mt-0.5 text-xs text-slate-400">
                        上线正式营业请保持「真实支付」并关闭「模拟支付按钮」；发往微信/支付宝的商品名自动脱敏。
                      </p>
                    </div>
                    <StatusPill
                      tone={text("payment_mode", "mock") === "live" ? "good" : "warn"}
                      label={text("payment_mode", "mock") === "live" ? "线上真实收款模式" : "本地模拟演示模式"}
                    />
                  </div>

                  <div className="mt-4 grid gap-4 sm:grid-cols-3">
                    <Field label="运行模式" dirty={isDirtyKey("payment_mode")}>
                      <select
                        value={text("payment_mode", "mock")}
                        onChange={(e) => setValue("payment_mode", e.target.value)}
                        className="admin-input w-full"
                      >
                        <option value="live">线上真实支付 (Live)</option>
                        <option value="mock">模拟演示模式 (Mock)</option>
                      </select>
                    </Field>

                    <Field label="扫码主收单商户" hint="决定微信/支付宝扫码走哪个官方通道" dirty={isDirtyKey("payment_gateway")}>
                      <select
                        value={text("payment_gateway", "wechat")}
                        onChange={(e) => setValue("payment_gateway", e.target.value)}
                        className="admin-input w-full"
                      >
                        <option value="wechat">微信支付 V3 Native</option>
                        <option value="alipay">支付宝当面付</option>
                      </select>
                    </Field>

                    <Field label="账单脱敏商品名前缀" hint="网关实际只收到「前缀-订单号」" dirty={isDirtyKey("official_payment_subject_prefix")}>
                      <input
                        value={text("official_payment_subject_prefix")}
                        onChange={(e) => setValue("official_payment_subject_prefix", e.target.value)}
                        className="admin-input w-full"
                      />
                    </Field>
                  </div>

                  {text("payment_mode", "mock") !== "live" && (
                    <div className="mt-3">
                      <SwitchRow
                        label="允许前台展示「模拟扫码成功」测试按钮"
                        description="仅限本地联调使用；切到真实支付后系统底层硬件门禁会自动拒绝任何模拟结算"
                        checked={bool("mock_payment_enabled", true)}
                        dirty={isDirtyKey("mock_payment_enabled")}
                        onChange={(v) => setValue("mock_payment_enabled", v)}
                      />
                    </div>
                  )}
                </section>
              )}

              {matches("微信支付 wechat appid 商户号 mch_id apiv3 证书序列号") && (
                <AccordionCard
                  icon={CreditCard}
                  title="微信支付 V3 Native（官方直连）"
                  subtitle="顾客使用微信扫码付款，回调采用 AEAD-AES-256-GCM 验签解密"
                  status={
                    <StatusPill
                      tone={wechatReady ? "good" : "warn"}
                      label={wechatReady ? "密钥已配齐" : "待填商户号参数"}
                    />
                  }
                  open={isFiltering || openCards.wechat}
                  onToggle={() => toggleCard("wechat")}
                >
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="应用 AppID" dirty={isDirtyKey("wechat_app_id")}>
                      <input
                        value={text("wechat_app_id")}
                        onChange={(e) => setValue("wechat_app_id", e.target.value)}
                        placeholder="wx..."
                        className="admin-input w-full font-mono"
                      />
                    </Field>
                    <Field label="微信支付商户号 (MchID)" dirty={isDirtyKey("wechat_mch_id")}>
                      <input
                        value={text("wechat_mch_id")}
                        onChange={(e) => setValue("wechat_mch_id", e.target.value)}
                        placeholder="160000..."
                        className="admin-input w-full font-mono"
                      />
                    </Field>
                    <Field label="商户 API 证书序列号" dirty={isDirtyKey("wechat_mch_serial_no")}>
                      <input
                        value={text("wechat_mch_serial_no")}
                        onChange={(e) => setValue("wechat_mch_serial_no", e.target.value)}
                        className="admin-input w-full font-mono"
                      />
                    </Field>
                    {secretField(
                      "wechat_apiv3_key",
                      "APIv3 密钥 (32 位)",
                      data.secret_configured.wechat_apiv3_key,
                      "用于支付成功通知 AEAD 解密",
                    )}
                    <div className="sm:col-span-2">
                      {secretField(
                        "wechat_mch_private_key",
                        "商户私钥 (apiclient_key.pem)",
                        data.secret_configured.wechat_mch_private_key,
                        "粘贴包含 -----BEGIN PRIVATE KEY----- 的完整内容",
                      )}
                    </div>
                    <div className="sm:col-span-2">
                      <Field label="微信支付回调通知 URL（复制到微信商户后台）">
                        <div className="flex gap-2">
                          <input readOnly value={data.callbacks.wechat} className="admin-input flex-1 font-mono text-slate-400" />
                          <CopyButton value={data.callbacks.wechat} label="复制回调" />
                        </div>
                      </Field>
                    </div>
                  </div>

                  <details className="mt-4 rounded-xl border border-white/[0.06] bg-white/[0.015] px-4 py-3">
                    <summary className="cursor-pointer text-xs font-medium text-slate-400 hover:text-slate-200">
                      高级选项（微信平台公钥 / 自定义 API 域名）
                    </summary>
                    <div className="mt-3 grid gap-4 sm:grid-cols-2">
                      <Field label="微信支付 API 地址" dirty={isDirtyKey("wechat_api_base")}>
                        <input
                          value={text("wechat_api_base", "https://api.mch.weixin.qq.com")}
                          onChange={(e) => setValue("wechat_api_base", e.target.value)}
                          className="admin-input w-full font-mono"
                        />
                      </Field>
                      <Field label="微信支付平台公钥（选填）" dirty={isDirtyKey("wechat_platform_public_key")}>
                        <textarea
                          rows={2}
                          value={text("wechat_platform_public_key")}
                          onChange={(e) => setValue("wechat_platform_public_key", e.target.value)}
                          className="admin-input w-full font-mono text-xs"
                        />
                      </Field>
                    </div>
                  </details>
                </AccordionCard>
              )}

              {matches("支付宝 alipay 当面付 rsa2 appid 公钥 私钥") && (
                <AccordionCard
                  icon={CreditCard}
                  title="支付宝当面付（RSA2 官方直连）"
                  subtitle="支持支付宝扫码付款，异步通知通过支付宝公钥严格验签"
                  status={
                    <StatusPill
                      tone={alipayReady ? "good" : "warn"}
                      label={alipayReady ? "密钥已配齐" : "待填开放平台参数"}
                    />
                  }
                  open={isFiltering || openCards.alipay}
                  onToggle={() => toggleCard("alipay")}
                >
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="支付宝应用 AppID" dirty={isDirtyKey("alipay_app_id")}>
                      <input
                        value={text("alipay_app_id")}
                        onChange={(e) => setValue("alipay_app_id", e.target.value)}
                        placeholder="202100..."
                        className="admin-input w-full font-mono"
                      />
                    </Field>
                    {secretField(
                      "alipay_app_private_key",
                      "应用私钥 (PKCS8)",
                      data.secret_configured.alipay_app_private_key,
                    )}
                    <div className="sm:col-span-2">
                      <Field label="支付宝公钥（注意：非应用公钥）" dirty={isDirtyKey("alipay_public_key")}>
                        <textarea
                          rows={3}
                          value={text("alipay_public_key")}
                          onChange={(e) => setValue("alipay_public_key", e.target.value)}
                          className="admin-input w-full font-mono text-xs"
                        />
                      </Field>
                    </div>
                    <div className="sm:col-span-2">
                      <Field label="支付宝异步通知回调地址">
                        <div className="flex gap-2">
                          <input readOnly value={data.callbacks.alipay} className="admin-input flex-1 font-mono text-slate-400" />
                          <CopyButton value={data.callbacks.alipay} label="复制回调" />
                        </div>
                      </Field>
                    </div>
                  </div>
                </AccordionCard>
              )}

              {matches("stripe 国际银行卡 apple pay visa mastercard 美元 汇率 whsec sk_live") && (
                <AccordionCard
                  icon={CreditCard}
                  title="Stripe 国际银行卡 / Apple Pay"
                  subtitle="面向海外卡及 Apple Pay / Google Pay 客户，按设定汇率自动折算美元收单"
                  status={
                    !bool("stripe_enabled", true) ? (
                      <StatusPill tone="off" label="前台已隐藏" />
                    ) : stripeReady ? (
                      <StatusPill tone="good" label="已启用 · 密钥就绪" />
                    ) : (
                      <StatusPill tone="warn" label="前台可见 · 待填 sk_live 密钥" />
                    )
                  }
                  open={isFiltering || openCards.stripe}
                  onToggle={() => toggleCard("stripe")}
                >
                  <div className="space-y-4">
                    <SwitchRow
                      label="在前台结算页展示「国际银行卡 / Apple Pay」选项"
                      description="关闭后结算页与支付页立即隐藏银行卡入口"
                      checked={bool("stripe_enabled", true)}
                      dirty={isDirtyKey("stripe_enabled")}
                      onChange={(v) => setValue("stripe_enabled", v)}
                    />

                    {bool("stripe_enabled", true) && (
                      <div className="grid gap-4 sm:grid-cols-2">
                        {secretField(
                          "stripe_secret_key",
                          "Stripe Secret Key",
                          Boolean(data.secret_configured.stripe_secret_key),
                          "形如 sk_live_... 或 sk_test_...",
                        )}
                        {secretField(
                          "stripe_webhook_secret",
                          "Webhook 签名密钥 (Signing Secret)",
                          Boolean(data.secret_configured.stripe_webhook_secret),
                          "形如 whsec_...，用于校验 checkout.session.completed",
                        )}
                        <Field
                          label="美元折算汇率 (CNY / USD)"
                          hint="例如 ¥36 订单按 7.25 折算为 $4.97 USD"
                          dirty={isDirtyKey("stripe_cny_per_usd")}
                        >
                          <input
                            type="number"
                            step="0.01"
                            value={text("stripe_cny_per_usd", "7.25")}
                            onChange={(e) => setValue("stripe_cny_per_usd", e.target.value)}
                            className="admin-input w-full font-mono"
                          />
                        </Field>
                        <Field label="Stripe Webhook 监听地址" hint="订阅事件：checkout.session.completed">
                          <div className="flex gap-2">
                            <input
                              readOnly
                              value={data.callbacks.stripe || "https://moliply.shop/api/v1/payments/stripe/webhook"}
                              className="admin-input flex-1 font-mono text-slate-400"
                            />
                            <CopyButton
                              value={data.callbacks.stripe || "https://moliply.shop/api/v1/payments/stripe/webhook"}
                              label="复制"
                            />
                          </div>
                        </Field>
                      </div>
                    )}
                  </div>
                </AccordionCard>
              )}

              {matches("加密货币 usdt trc20 erc20 btc eth nowpayments 钱包 链上") && (
                <AccordionCard
                  icon={Bitcoin}
                  title="加密货币收款（USDT 直收 / NOWPayments）"
                  subtitle="支持零手续费自有钱包链上直收，或 NOWPayments 多币种托管收银台"
                  status={
                    !bool("crypto_enabled") ? (
                      <StatusPill tone="off" label="未启用" />
                    ) : data.crypto_ready ? (
                      <StatusPill tone="good" label="已启用 · 收款就绪" />
                    ) : (
                      <StatusPill tone="warn" label="已开启 · 待填收款地址/密钥" />
                    )
                  }
                  open={isFiltering || openCards.crypto}
                  onToggle={() => toggleCard("crypto")}
                >
                  <div className="space-y-4">
                    <SwitchRow
                      label="启用加密货币收款"
                      description="开启且配置好钱包或 API 后，前台结算页才会出现加密货币选项"
                      checked={bool("crypto_enabled")}
                      dirty={isDirtyKey("crypto_enabled")}
                      onChange={(v) => setValue("crypto_enabled", v)}
                    />

                    {bool("crypto_enabled") && (
                      <>
                        <div className="grid gap-4 sm:grid-cols-2">
                          <Field label="收款通道方案" dirty={isDirtyKey("crypto_provider")}>
                            <select
                              value={text("crypto_provider", "usdt_trc20")}
                              onChange={(e) => setValue("crypto_provider", e.target.value)}
                              className="admin-input w-full"
                            >
                              <option value="usdt_trc20">自有钱包链上直收（推荐 · 资金直达钱包）</option>
                              <option value="nowpayments">NOWPayments 第三方托管收银台</option>
                            </select>
                          </Field>
                          <Field label="USDT 折算汇率 (CNY / USD)" dirty={isDirtyKey("crypto_cny_per_usd")}>
                            <input
                              type="number"
                              step="0.01"
                              value={text("crypto_cny_per_usd", "7.20")}
                              onChange={(e) => setValue("crypto_cny_per_usd", e.target.value)}
                              className="admin-input w-full font-mono"
                            />
                          </Field>
                        </div>

                        {text("crypto_provider", "usdt_trc20") === "usdt_trc20" ? (
                          <>
                            <div className="grid gap-4 sm:grid-cols-2">
                              <Field
                                label="主力 USDT-TRC20 收款钱包地址"
                                hint="TRON 主网 T 开头地址，仅存公钥地址绝对安全"
                                dirty={isDirtyKey("usdt_trc20_wallet_address")}
                              >
                                <input
                                  value={text("usdt_trc20_wallet_address")}
                                  onChange={(e) => setValue("usdt_trc20_wallet_address", e.target.value)}
                                  placeholder="T..."
                                  className="admin-input w-full font-mono"
                                />
                              </Field>
                              {secretField(
                                "tron_api_key",
                                "TronGrid API Key（推荐填写防限流）",
                                data.secret_configured.tron_api_key,
                              )}
                            </div>

                            <details className="rounded-xl border border-white/[0.06] bg-white/[0.015] px-4 py-3">
                              <summary className="cursor-pointer text-xs font-medium text-slate-400 hover:text-slate-200">
                                展开多链扩展（USDC-ERC20 / ETH / BTC）与区块确认高级参数
                              </summary>
                              <div className="mt-3 grid gap-4 sm:grid-cols-2">
                                <Field label="启用的直收币种列表" hint="逗号分隔" dirty={isDirtyKey("direct_crypto_coins")}>
                                  <input
                                    value={text("direct_crypto_coins", "USDT_TRC20")}
                                    onChange={(e) => setValue("direct_crypto_coins", e.target.value)}
                                    className="admin-input w-full font-mono"
                                  />
                                </Field>
                                <Field label="账单锁价有效期（分钟）" dirty={isDirtyKey("crypto_invoice_minutes")}>
                                  <input
                                    type="number"
                                    value={text("crypto_invoice_minutes", "30")}
                                    onChange={(e) => setValue("crypto_invoice_minutes", e.target.value)}
                                    className="admin-input w-full"
                                  />
                                </Field>
                                <Field label="USDC-ERC20 钱包地址" dirty={isDirtyKey("usdc_erc20_wallet_address")}>
                                  <input
                                    value={text("usdc_erc20_wallet_address")}
                                    onChange={(e) => setValue("usdc_erc20_wallet_address", e.target.value)}
                                    placeholder="0x..."
                                    className="admin-input w-full font-mono"
                                  />
                                </Field>
                                <Field label="ETH 钱包地址" dirty={isDirtyKey("eth_wallet_address")}>
                                  <input
                                    value={text("eth_wallet_address")}
                                    onChange={(e) => setValue("eth_wallet_address", e.target.value)}
                                    placeholder="0x..."
                                    className="admin-input w-full font-mono"
                                  />
                                </Field>
                                <Field label="BTC 钱包地址" dirty={isDirtyKey("btc_wallet_address")}>
                                  <input
                                    value={text("btc_wallet_address")}
                                    onChange={(e) => setValue("btc_wallet_address", e.target.value)}
                                    placeholder="bc1..."
                                    className="admin-input w-full font-mono"
                                  />
                                </Field>
                                {secretField(
                                  "etherscan_api_key",
                                  "Etherscan API Key（启用 ERC20/ETH 必填）",
                                  data.secret_configured.etherscan_api_key,
                                )}
                              </div>
                            </details>
                          </>
                        ) : (
                          <div className="grid gap-4 sm:grid-cols-2">
                            {secretField(
                              "nowpayments_api_key",
                              "NOWPayments API Key",
                              data.secret_configured.nowpayments_api_key,
                            )}
                            {secretField(
                              "nowpayments_ipn_secret",
                              "NOWPayments IPN Secret",
                              data.secret_configured.nowpayments_ipn_secret,
                            )}
                            <Field label="支持币种列表" dirty={isDirtyKey("crypto_supported_coins")}>
                              <input
                                value={text("crypto_supported_coins", "USDT,USDC,BTC,ETH")}
                                onChange={(e) => setValue("crypto_supported_coins", e.target.value)}
                                className="admin-input w-full font-mono"
                              />
                            </Field>
                            <Field label="IPN 回调地址">
                              <div className="flex gap-2">
                                <input readOnly value={data.callbacks.nowpayments} className="admin-input flex-1 font-mono text-slate-400" />
                                <CopyButton value={data.callbacks.nowpayments} label="复制" />
                              </div>
                            </Field>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </AccordionCard>
              )}
            </>
          )}

          {/* ==================== PILLAR 2: ORDER & RISK GUARDRAILS ==================== */}
          {showPillar("risk") && (
            <>
              {matches("订单有效期 超时 缺货 备货 jit 现充 库存") && (
                <section className="admin-card space-y-4">
                  <div>
                    <h2 className="text-sm font-semibold text-white">订单时效与缺货履约策略</h2>
                    <p className="mt-0.5 text-xs text-slate-400">决定顾客下单锁单时长，以及库存暂时为 0 时是否允许先接单后补发</p>
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="待支付订单超时时间（分钟）" hint="超时未付自动释放优惠码与库存占用" dirty={isDirtyKey("order_expire_minutes")}>
                      <input
                        type="number"
                        value={text("order_expire_minutes", "15")}
                        onChange={(e) => setValue("order_expire_minutes", e.target.value)}
                        className="admin-input w-full"
                      />
                    </Field>
                    <SwitchRow
                      label="启用 JIT 现充成品号引擎"
                      description="买家付款后再自动升级白号，避免成品号躺在库存里空耗订阅天数"
                      checked={bool("jit_fulfillment_enabled", true)}
                      dirty={isDirtyKey("jit_fulfillment_enabled")}
                      onChange={(v) => setValue("jit_fulfillment_enabled", v)}
                    />
                    <SwitchRow
                      label="严格校验本地库存"
                      description="开启时优先核对现货库存；配合右侧备货开关决定空架表现"
                      checked={bool("enforce_stock", true)}
                      dirty={isDirtyKey("enforce_stock")}
                      onChange={(v) => setValue("enforce_stock", v)}
                    />
                    <SwitchRow
                      label="现货售罄时允许「备货下单」"
                      description="开启后空架商品仍可付款并进入待补发队列，补货后系统 FIFO 自动秒发"
                      checked={bool("manual_backorder_enabled", true)}
                      dirty={isDirtyKey("manual_backorder_enabled")}
                      onChange={(v) => setValue("manual_backorder_enabled", v)}
                    />
                  </div>
                </section>
              )}

              {matches("风控 防刷 限频 ip 一次性邮箱 大额 冷却 并发") && (
                <section className="admin-card space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h2 className="text-sm font-semibold text-white">交易防刷、同 IP 限单与反代付风控</h2>
                      <p className="mt-0.5 text-xs text-slate-400">拦截临时邮箱、高频占单及异地转发收款码（「跑分代付」）风险</p>
                    </div>
                    <StatusPill
                      tone={bool("order_risk_limits_enabled", true) ? "good" : "off"}
                      label={bool("order_risk_limits_enabled", true) ? "风控保护已开启" : "风控已关闭"}
                    />
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <SwitchRow
                      label="启用全局下单风控与一次性邮箱拦截"
                      description="自动拦截 25+ 临时邮箱域名、同 IP 多账号轮换与高频刷单"
                      checked={bool("order_risk_limits_enabled", true)}
                      dirty={isDirtyKey("order_risk_limits_enabled")}
                      onChange={(v) => setValue("order_risk_limits_enabled", v)}
                    />
                    <SwitchRow
                      label="要求支付 IP 与下单 IP 一致"
                      description="防止把收款链接发给第三方异地代付；不一致时自动拦截支付"
                      checked={bool("enforce_payment_ip_match", true)}
                      dirty={isDirtyKey("enforce_payment_ip_match")}
                      onChange={(v) => setValue("enforce_payment_ip_match", v)}
                    />
                  </div>

                  {bool("order_risk_limits_enabled", true) && (
                    <div className="grid gap-4 pt-1 sm:grid-cols-3">
                      <Field label="大额订单门槛 (¥ CNY)" hint="满额按右侧大额周期限单" dirty={isDirtyKey("large_order_threshold_cny")}>
                        <input
                          type="number"
                          value={text("large_order_threshold_cny", "200")}
                          onChange={(e) => setValue("large_order_threshold_cny", e.target.value)}
                          className="admin-input w-full"
                        />
                      </Field>
                      <Field label="大额限单周期（小时）" hint="周期内每人限 1 单" dirty={isDirtyKey("large_order_window_hours")}>
                        <input
                          type="number"
                          value={text("large_order_window_hours", "24")}
                          onChange={(e) => setValue("large_order_window_hours", e.target.value)}
                          className="admin-input w-full"
                        />
                      </Field>
                      <Field label="小额下单冷却（分钟）" hint="低于大额门槛的下单间隔" dirty={isDirtyKey("small_order_cooldown_minutes")}>
                        <input
                          type="number"
                          value={text("small_order_cooldown_minutes", "30")}
                          onChange={(e) => setValue("small_order_cooldown_minutes", e.target.value)}
                          className="admin-input w-full"
                        />
                      </Field>
                      <Field label="单邮箱最大未付单数" dirty={isDirtyKey("max_pending_orders_per_email")}>
                        <input
                          type="number"
                          value={text("max_pending_orders_per_email", "3")}
                          onChange={(e) => setValue("max_pending_orders_per_email", e.target.value)}
                          className="admin-input w-full"
                        />
                      </Field>
                      <Field label="单 IP 最大未付单数" dirty={isDirtyKey("max_pending_orders_per_ip")}>
                        <input
                          type="number"
                          value={text("max_pending_orders_per_ip", "5")}
                          onChange={(e) => setValue("max_pending_orders_per_ip", e.target.value)}
                          className="admin-input w-full"
                        />
                      </Field>
                    </div>
                  )}
                </section>
              )}
            </>
          )}

          {/* ==================== PILLAR 3: FULFILLMENT ENGINES ==================== */}
          {showPillar("fulfillment") && (
            <>
              {matches("上游代充 claude 号池 供应商 套餐映射") && (
                <div className="grid gap-4 sm:grid-cols-2">
                  <Link
                    href="/admin/channels/supplier"
                    className="admin-card group flex items-center justify-between transition hover:border-sky-400/40"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-white">上游 API 代充供应商对接</span>
                        <StatusPill
                          tone={data.upstream_ready ? "good" : "off"}
                          label={data.upstream_ready ? "已接通" : "模拟/未接"}
                        />
                      </div>
                      <p className="mt-1.5 text-xs text-slate-400">独立管理供应商密钥、SKU 绑定与实时取价毛利测算</p>
                    </div>
                    <ArrowUpRight size={16} className="shrink-0 text-slate-400 group-hover:text-sky-300" />
                  </Link>

                  <Link
                    href="/admin/claude"
                    className="admin-card group flex items-center justify-between transition hover:border-sky-400/40"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-white">Claude 高权重号池 (CCE)</span>
                        <Sparkles size={14} className="text-sky-400" />
                      </div>
                      <p className="mt-1.5 text-xs text-slate-400">查看成熟白号水位、绑定自动发货商品与客户端整合包</p>
                    </div>
                    <ArrowUpRight size={16} className="shrink-0 text-slate-400 group-hover:text-sky-300" />
                  </Link>
                </div>
              )}

              {matches("vcc 卡池 自营 菲律宾 美区 住宅代理 imap 3ds") && (
                <AccordionCard
                  icon={WalletCards}
                  title="自营 VCC 虚拟卡自动代充引擎"
                  subtitle="菲区/美区双轨路由 + 住宅代理 + IMAP 自动读取 3DS 验证码"
                  status={
                    !bool("self_vcc_enabled") ? (
                      <StatusPill tone="off" label="未启用" />
                    ) : bool("self_vcc_dry_run", true) ? (
                      <StatusPill tone="warn" label="演练模式 (Dry-Run)" />
                    ) : (
                      <StatusPill tone="good" label="实盘运行中" />
                    )
                  }
                  open={isFiltering || openCards.vcc}
                  onToggle={() => toggleCard("vcc")}
                >
                  <div className="space-y-4">
                    <div className="grid gap-3 sm:grid-cols-2">
                      <SwitchRow
                        label="启用自营 VCC 浏览器结账通道"
                        checked={bool("self_vcc_enabled")}
                        dirty={isDirtyKey("self_vcc_enabled")}
                        onChange={(v) => setValue("self_vcc_enabled", v)}
                      />
                      <SwitchRow
                        label="保持演练模式（提交支付前自动停住）"
                        description="确认代理与 3DS 邮箱联通后再关闭演练切入实盘"
                        checked={bool("self_vcc_dry_run", true)}
                        dirty={isDirtyKey("self_vcc_dry_run")}
                        onChange={(v) => setValue("self_vcc_dry_run", v)}
                      />
                    </div>

                    <div className="grid gap-4 sm:grid-cols-3">
                      <Field label="全局路由优先级" dirty={isDirtyKey("routing_policy")}>
                        <select
                          value={text("routing_policy", "HYBRID_SELF_FIRST")}
                          onChange={(e) => setValue("routing_policy", e.target.value)}
                          className="admin-input w-full"
                        >
                          <option value="HYBRID_SELF_FIRST">自营卡池优先，失败降级上游</option>
                          <option value="SELF_VCC_ONLY">仅走自营卡池</option>
                          <option value="UPSTREAM_ONLY">仅走上游（维护期切流）</option>
                        </select>
                      </Field>
                      <Field label="菲区最低卡余额 ($)" dirty={isDirtyKey("self_vcc_ph_min_balance")}>
                        <input
                          type="number"
                          step="0.1"
                          value={text("self_vcc_ph_min_balance", "18.5")}
                          onChange={(e) => setValue("self_vcc_ph_min_balance", e.target.value)}
                          className="admin-input w-full"
                        />
                      </Field>
                      <Field label="美区最低卡余额 ($)" dirty={isDirtyKey("self_vcc_us_min_balance")}>
                        <input
                          type="number"
                          step="0.1"
                          value={text("self_vcc_us_min_balance", "22")}
                          onChange={(e) => setValue("self_vcc_us_min_balance", e.target.value)}
                          className="admin-input w-full"
                        />
                      </Field>
                    </div>

                    <div className="grid gap-4 sm:grid-cols-2">
                      {secretField(
                        "ph_residential_proxy_url",
                        "菲律宾住宅代理 URL",
                        data.secret_configured.ph_residential_proxy_url,
                      )}
                      {secretField(
                        "us_residential_proxy_url",
                        "美国住宅代理 URL",
                        data.secret_configured.us_residential_proxy_url,
                      )}
                    </div>

                    <details className="rounded-xl border border-white/[0.06] bg-white/[0.015] px-4 py-3">
                      <summary className="cursor-pointer text-xs font-medium text-slate-400 hover:text-slate-200">
                        展开 IMAP 3DS 验证码邮箱、熔断阈值与结账域名白名单
                      </summary>
                      <div className="mt-3 grid gap-4 sm:grid-cols-2">
                        <Field label="IMAP 主机" dirty={isDirtyKey("rdvcc_imap_host")}>
                          <input
                            value={text("rdvcc_imap_host")}
                            onChange={(e) => setValue("rdvcc_imap_host", e.target.value)}
                            className="admin-input w-full"
                          />
                        </Field>
                        <Field label="IMAP 账号" dirty={isDirtyKey("rdvcc_imap_user")}>
                          <input
                            value={text("rdvcc_imap_user")}
                            onChange={(e) => setValue("rdvcc_imap_user", e.target.value)}
                            className="admin-input w-full"
                          />
                        </Field>
                        {secretField("rdvcc_imap_password", "IMAP 授权码", data.secret_configured.rdvcc_imap_password)}
                        <Field label="卡池低水位预警张数" dirty={isDirtyKey("vcc_pool_watermark")}>
                          <input
                            type="number"
                            value={text("vcc_pool_watermark", "5")}
                            onChange={(e) => setValue("vcc_pool_watermark", e.target.value)}
                            className="admin-input w-full"
                          />
                        </Field>
                        <Field label="连续拒付挂起阈值" dirty={isDirtyKey("vcc_max_consecutive_failures")}>
                          <input
                            type="number"
                            value={text("vcc_max_consecutive_failures", "3")}
                            onChange={(e) => setValue("vcc_max_consecutive_failures", e.target.value)}
                            className="admin-input w-full"
                          />
                        </Field>
                        <Field label="允许填入卡号的 HTTPS 域名白名单" dirty={isDirtyKey("rdvcc_checkout_allowed_hosts")}>
                          <input
                            value={text("rdvcc_checkout_allowed_hosts", "chatgpt.com,*.openai.com,stripe.com,*.stripe.com")}
                            onChange={(e) => setValue("rdvcc_checkout_allowed_hosts", e.target.value)}
                            className="admin-input w-full font-mono text-xs"
                          />
                        </Field>
                      </div>
                    </details>
                  </div>
                </AccordionCard>
              )}

              {matches("sms 接码 herosms hero-sms smspool 5sim 验证码 non-voip handler_api") && (
                <AccordionCard
                  icon={Smartphone}
                  title="SMS 自助接码渠道（Hero-SMS / SMSPool / 5sim）"
                  subtitle="用于接码类激活码核销与 Claude 注册号池，支持多平台按权重自动故障转移与超时无码自动退款"
                  status={
                    <StatusPill
                      tone={smsReady ? "good" : "off"}
                      label={smsReady ? "密钥已配置" : "按需选配"}
                    />
                  }
                  open={isFiltering || openCards.sms}
                  onToggle={() => toggleCard("sms")}
                >
                  <div className="space-y-4">
                    <div className="grid gap-4 sm:grid-cols-2">
                      <div className="sm:col-span-2">
                        <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
                          <div>
                            {secretField(
                              "herosms_api_key",
                              "Hero-SMS API Key (hero-sms.com)",
                              data.secret_configured.herosms_api_key,
                              "来自 hero-sms.com 个人资料页的 API Key，默认走美国物理卡池 (Country 187)",
                            )}
                          </div>
                          <button
                            type="button"
                            onClick={probeHeroSms}
                            disabled={smsProbing}
                            className="inline-flex h-[40px] items-center justify-center gap-1.5 rounded-xl border border-sky-400/30 bg-sky-400/10 px-3.5 text-xs font-medium text-sky-200 transition hover:bg-sky-400/20 disabled:opacity-50"
                          >
                            {smsProbing ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
                            检测 Hero-SMS 余额
                          </button>
                        </div>
                        {smsProbeResult && (
                          <p
                            className={`mt-2 rounded-lg border px-3 py-1.5 text-xs ${
                              smsProbeResult.ok
                                ? "border-emerald-400/30 bg-emerald-400/10 text-emerald-200"
                                : "border-rose-400/30 bg-rose-400/10 text-rose-200"
                            }`}
                          >
                            {smsProbeResult.detail}
                          </p>
                        )}
                      </div>

                      {secretField("smspool_api_key", "SMSPool API Key（备用）", data.secret_configured.smspool_api_key)}
                      {secretField("fivesim_api_key", "5sim Bearer Token（备用）", data.secret_configured.fivesim_api_key)}

                      <Field label="默认首选上游" dirty={isDirtyKey("sms_default_provider")}>
                        <select
                          value={text("sms_default_provider")}
                          onChange={(e) => setValue("sms_default_provider", e.target.value)}
                          className="admin-input w-full"
                        >
                          <option value="">按权重自动分配</option>
                          <option value="herosms">优先 Hero-SMS (hero-sms.com)</option>
                          <option value="smspool">优先 SMSPool</option>
                          <option value="fivesim">优先 5sim</option>
                        </select>
                      </Field>
                      <Field label="接码等待窗口（秒）" dirty={isDirtyKey("sms_receive_window_seconds")}>
                        <input
                          type="number"
                          value={text("sms_receive_window_seconds", "120")}
                          onChange={(e) => setValue("sms_receive_window_seconds", e.target.value)}
                          className="admin-input w-full"
                        />
                      </Field>
                    </div>

                    <details className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-3">
                      <summary className="cursor-pointer select-none text-xs font-medium text-slate-400 hover:text-slate-200">
                        高级选项（Hero-SMS 单次最高限价 / 自定义网关地址 / 多通道分流权重）
                      </summary>
                      <div className="mt-3 grid gap-4 sm:grid-cols-3">
                        <Field
                          label="Hero-SMS 最高单价上限 (USD)"
                          hint="0 表示不限价；大于 0 时透传 maxPrice 防高价号扣费"
                          dirty={isDirtyKey("herosms_max_price")}
                        >
                          <input
                            type="number"
                            step="0.01"
                            value={text("herosms_max_price", "0")}
                            onChange={(e) => setValue("herosms_max_price", e.target.value)}
                            className="admin-input w-full"
                          />
                        </Field>
                        <Field label="换号最短冷却（秒）" dirty={isDirtyKey("sms_cancel_min_seconds")}>
                          <input
                            type="number"
                            value={text("sms_cancel_min_seconds", "45")}
                            onChange={(e) => setValue("sms_cancel_min_seconds", e.target.value)}
                            className="admin-input w-full"
                          />
                        </Field>
                        <Field label="Hero-SMS 权重" hint="0 为停用该通道" dirty={isDirtyKey("sms_weight_herosms")}>
                          <input
                            type="number"
                            value={text("sms_weight_herosms", "50")}
                            onChange={(e) => setValue("sms_weight_herosms", e.target.value)}
                            className="admin-input w-full"
                          />
                        </Field>
                        <Field label="SMSPool 权重" dirty={isDirtyKey("sms_weight_smspool")}>
                          <input
                            type="number"
                            value={text("sms_weight_smspool", "50")}
                            onChange={(e) => setValue("sms_weight_smspool", e.target.value)}
                            className="admin-input w-full"
                          />
                        </Field>
                        <Field label="5sim 权重" dirty={isDirtyKey("sms_weight_fivesim")}>
                          <input
                            type="number"
                            value={text("sms_weight_fivesim", "50")}
                            onChange={(e) => setValue("sms_weight_fivesim", e.target.value)}
                            className="admin-input w-full"
                          />
                        </Field>
                        <Field label="Hero-SMS 接口地址" dirty={isDirtyKey("herosms_api_base")}>
                          <input
                            value={text("herosms_api_base", "https://hero-sms.com/stubs/handler_api.php")}
                            onChange={(e) => setValue("herosms_api_base", e.target.value)}
                            className="admin-input w-full font-mono text-xs"
                          />
                        </Field>
                      </div>
                    </details>
                  </div>
                </AccordionCard>
              )}
            </>
          )}

          {/* ==================== PILLAR 4: SUPPORT, ALERTS & AUTH ==================== */}
          {showPillar("notify") && (
            <>
              {matches("客服 微信号 在线时间 售后 support_wechat") && (
                <section className="admin-card">
                  <div className="flex items-center justify-between">
                    <div>
                      <h2 className="text-sm font-semibold text-white">前台客服微信号与服务时间</h2>
                      <p className="mt-0.5 text-xs text-slate-400">修改保存后立即同步到前台「帮助中心」及风控拦截提示文案</p>
                    </div>
                    <StatusPill tone={data.support_ready ? "good" : "warn"} label={data.support_ready ? "已设置专属微信" : "默认占位号"} />
                  </div>
                  <div className="mt-4 grid gap-4 sm:grid-cols-2">
                    <Field label="客服微信号" dirty={isDirtyKey("support_wechat")}>
                      <input
                        value={text("support_wechat")}
                        onChange={(e) => setValue("support_wechat", e.target.value)}
                        placeholder="如 chenbefkrich"
                        className="admin-input w-full"
                      />
                    </Field>
                    <Field label="在线服务时段" dirty={isDirtyKey("support_hours")}>
                      <input
                        value={text("support_hours")}
                        onChange={(e) => setValue("support_hours", e.target.value)}
                        placeholder="每日 09:00–24:00"
                        className="admin-input w-full"
                      />
                    </Field>
                  </div>
                </section>
              )}

              {matches("飞书 feishu webhook 机器人 告警 通知 库存预警") && (
                <AccordionCard
                  icon={BellRing}
                  title="飞书群机器人实时通知"
                  subtitle="新订单支付、自动发货、库存不足与风控拦截秒级推送到飞书群"
                  status={
                    bool("feishu_enabled") && data.feishu_ready ? (
                      <StatusPill tone="good" label="推送已开启" />
                    ) : (
                      <StatusPill tone="off" label="未开启" />
                    )
                  }
                  open={isFiltering || openCards.feishu}
                  onToggle={() => toggleCard("feishu")}
                >
                  <div className="space-y-4">
                    <SwitchRow
                      label="启用飞书群机器人通知"
                      checked={bool("feishu_enabled")}
                      dirty={isDirtyKey("feishu_enabled")}
                      onChange={(v) => setValue("feishu_enabled", v)}
                    />

                    <div className="grid gap-4 sm:grid-cols-2">
                      {secretField(
                        "feishu_webhook_url",
                        "飞书自定义机器人 Webhook URL",
                        data.secret_configured.feishu_webhook_url,
                      )}
                      {secretField(
                        "feishu_secret",
                        "签名校验 Secret（选填）",
                        data.secret_configured.feishu_secret,
                      )}
                      <Field label="低库存预警阈值（件）" dirty={isDirtyKey("feishu_low_stock_threshold")}>
                        <input
                          type="number"
                          value={text("feishu_low_stock_threshold", "5")}
                          onChange={(e) => setValue("feishu_low_stock_threshold", e.target.value)}
                          className="admin-input w-full"
                        />
                      </Field>
                      <SwitchRow
                        label="异常/告警事件自动 @所有人"
                        checked={bool("feishu_mention_all")}
                        dirty={isDirtyKey("feishu_mention_all")}
                        onChange={(v) => setValue("feishu_mention_all", v)}
                      />
                    </div>

                    <div className="flex flex-wrap items-center gap-3">
                      <button
                        type="button"
                        onClick={() => void testFeishu()}
                        disabled={testing || saving}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-sky-400/30 bg-sky-500/10 px-4 py-2 text-xs font-medium text-sky-200 hover:bg-sky-500/20"
                      >
                        {testing ? <Loader2 size={13} className="animate-spin" /> : <BellRing size={13} />}
                        <span>{testing ? "正在发送测试…" : "保存并发送飞书测试消息"}</span>
                      </button>
                      {testResult && (
                        <span className={`text-xs ${testResult.startsWith("✓") ? "text-emerald-300" : "text-rose-300"}`}>
                          {testResult}
                        </span>
                      )}
                    </div>

                    <details className="rounded-xl border border-white/[0.06] bg-white/[0.015] px-4 py-3">
                      <summary className="cursor-pointer text-xs font-medium text-slate-400 hover:text-slate-200">
                        细粒度订阅事件勾选（已选 {selectedEvents.size} 项）与最近推送记录
                      </summary>
                      <div className="mt-3 grid gap-2 sm:grid-cols-2">
                        {data.feishu_event_options.map((opt) => {
                          const checked = selectedEvents.has(opt.key);
                          return (
                            <button
                              key={opt.key}
                              type="button"
                              onClick={() => toggleEvent(opt)}
                              className={`flex items-start gap-2.5 rounded-xl border px-3 py-2.5 text-left text-xs transition ${
                                checked
                                  ? "border-sky-400/35 bg-sky-500/10 text-slate-100"
                                  : "border-white/[0.06] text-slate-400 hover:border-white/15"
                              }`}
                            >
                              <input type="checkbox" readOnly checked={checked} className="mt-0.5 accent-sky-400" />
                              <span>
                                <span className="block font-medium">{opt.label}</span>
                                <span className="mt-0.5 block text-[11px] text-slate-400">{opt.description}</span>
                              </span>
                            </button>
                          );
                        })}
                      </div>

                      {data.recent_notifications.length > 0 && (
                        <div className="mt-4 overflow-x-auto rounded-xl border border-white/[0.07]">
                          <table className="admin-table">
                            <thead>
                              <tr>
                                <th>事件</th>
                                <th>状态</th>
                                <th>时间</th>
                              </tr>
                            </thead>
                            <tbody>
                              {data.recent_notifications.slice(0, 5).map((n) => (
                                <tr key={n.id}>
                                  <td>{n.title}</td>
                                  <td className={n.status === "sent" ? "text-emerald-300" : "text-rose-300"}>
                                    {n.status === "sent" ? "已送达" : n.error || "失败"}
                                  </td>
                                  <td className="text-slate-400">{formatDateTime(n.created_at)}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </details>
                  </div>
                </AccordionCard>
              )}

              {matches("oauth google github 第三方 快捷登录") && (
                <AccordionCard
                  icon={KeyRound}
                  title="Google / GitHub 第三方一键登录 (OAuth2)"
                  subtitle="填写后前台登录页自动展示社交登录按钮，留空自动隐藏"
                  status={
                    <StatusPill tone={oauthReady ? "good" : "off"} label={oauthReady ? "已启用" : "按需选配"} />
                  }
                  open={isFiltering || openCards.oauth}
                  onToggle={() => toggleCard("oauth")}
                >
                  <div className="space-y-4">
                    <div className="grid gap-3 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3.5 text-xs text-slate-300">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span>
                          Google 回调：<code className="font-mono text-sky-300">https://moliply.shop/api/v1/auth/oauth/google/callback</code>
                        </span>
                        <CopyButton value="https://moliply.shop/api/v1/auth/oauth/google/callback" label="复制" />
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span>
                          GitHub 回调：<code className="font-mono text-sky-300">https://moliply.shop/api/v1/auth/oauth/github/callback</code>
                        </span>
                        <CopyButton value="https://moliply.shop/api/v1/auth/oauth/github/callback" label="复制" />
                      </div>
                    </div>

                    <div className="grid gap-4 sm:grid-cols-2">
                      <Field label="Google Client ID" dirty={isDirtyKey("google_oauth_client_id")}>
                        <input
                          value={text("google_oauth_client_id")}
                          onChange={(e) => setValue("google_oauth_client_id", e.target.value)}
                          placeholder="xxx.apps.googleusercontent.com"
                          className="admin-input w-full font-mono"
                        />
                      </Field>
                      {secretField(
                        "google_oauth_client_secret",
                        "Google Client Secret",
                        data.secret_configured.google_oauth_client_secret,
                      )}
                      <Field label="GitHub Client ID" dirty={isDirtyKey("github_oauth_client_id")}>
                        <input
                          value={text("github_oauth_client_id")}
                          onChange={(e) => setValue("github_oauth_client_id", e.target.value)}
                          placeholder="Ov23li..."
                          className="admin-input w-full font-mono"
                        />
                      </Field>
                      {secretField(
                        "github_oauth_client_secret",
                        "GitHub Client Secret",
                        data.secret_configured.github_oauth_client_secret,
                      )}
                    </div>
                  </div>
                </AccordionCard>
              )}

              {matches("smtp 邮件 发信 邮箱验证码 密码重置") && (
                <AccordionCard
                  icon={Mail}
                  title="SMTP 发货通知与密码重置邮件（可选）"
                  subtitle="不配置亦不影响站内自动交货；配置后支持自动发信与邮箱验证码找回密码"
                  status={
                    <StatusPill tone={smtpReady ? "good" : "off"} label={smtpReady ? "发信已就绪" : "未配置"} />
                  }
                  open={isFiltering || openCards.smtp}
                  onToggle={() => toggleCard("smtp")}
                >
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="SMTP 主机" dirty={isDirtyKey("smtp_host")}>
                      <input
                        value={text("smtp_host")}
                        onChange={(e) => setValue("smtp_host", e.target.value)}
                        placeholder="smtp.exmail.qq.com"
                        className="admin-input w-full"
                      />
                    </Field>
                    <Field label="端口 (SSL 465 / STARTTLS 587)" dirty={isDirtyKey("smtp_port")}>
                      <input
                        type="number"
                        value={text("smtp_port", "465")}
                        onChange={(e) => setValue("smtp_port", e.target.value)}
                        className="admin-input w-full"
                      />
                    </Field>
                    <Field label="发件账号" dirty={isDirtyKey("smtp_user")}>
                      <input
                        value={text("smtp_user")}
                        onChange={(e) => setValue("smtp_user", e.target.value)}
                        className="admin-input w-full"
                      />
                    </Field>
                    {secretField("smtp_password", "SMTP 密码 / 授权码", data.secret_configured.smtp_password)}
                    <Field label="显示发件人" dirty={isDirtyKey("smtp_from")}>
                      <input
                        value={text("smtp_from")}
                        onChange={(e) => setValue("smtp_from", e.target.value)}
                        placeholder="MOLIPLY <noreply@moliply.shop>"
                        className="admin-input w-full"
                      />
                    </Field>
                    <Field label="加密协议" dirty={isDirtyKey("smtp_use_ssl")}>
                      <select
                        value={bool("smtp_use_ssl", true) ? "true" : "false"}
                        onChange={(e) => setValue("smtp_use_ssl", e.target.value === "true")}
                        className="admin-input w-full"
                      >
                        <option value="true">SSL/TLS (465)</option>
                        <option value="false">STARTTLS (587)</option>
                      </select>
                    </Field>
                  </div>
                </AccordionCard>
              )}
            </>
          )}
        </div>
      </div>

      {/* ATTENTION MECHANISM: Floating Unsaved Changes Action Bar */}
      {dirtyCount > 0 && (
        <div className="fixed bottom-5 left-1/2 z-40 flex w-[calc(100%-32px)] max-w-[600px] -translate-x-1/2 items-center justify-between gap-4 rounded-2xl border border-sky-400/40 bg-[#081526]/95 px-5 py-3.5 shadow-[0_20px_50px_rgba(0,0,0,0.65)] backdrop-blur-xl lg:left-[calc(50%+128px)]">
          <div className="flex items-center gap-2.5 text-xs">
            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-sky-400" />
            <span className="font-semibold text-white">已修改 {dirtyCount} 项配置尚未保存</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={discardChanges}
              disabled={saving}
              className="inline-flex items-center gap-1 rounded-xl border border-white/15 px-3 py-2 text-xs text-slate-300 hover:bg-white/[0.06] hover:text-white"
            >
              <RotateCcw size={13} />
              放弃
            </button>
            <button
              type="button"
              onClick={() => void save(true)}
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-xl bg-sky-400 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-sky-300"
            >
              {saving ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
              <span>立即保存生效</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
