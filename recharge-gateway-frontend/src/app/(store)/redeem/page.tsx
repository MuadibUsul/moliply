import type { Metadata } from "next";
import { Activity, Headphones, ShieldCheck, Zap } from "lucide-react";
import { Suspense } from "react";
import { LiveSupplyTelemetry } from "@/components/LiveSupplyTelemetry";
import { RedeemWizard } from "@/components/RedeemWizard";
import { RedeemWizardQueryBridge } from "@/components/RedeemWizardQueryBridge";
import { BRAND } from "@/config/brand";

export const metadata: Metadata = {
  title: "免密自助充能中心 · MOLI 激活码自动核销",
  description:
    "MOLIPLY 24 小时免密自助充能与接码核销中心：输入 MOLI 激活码，无需提供账号密码，AES-256-GCM 临时会话加密，完成后 5 分钟自动销毁。",
  alternates: {
    canonical: `${BRAND.storeUrl}/redeem`,
  },
  openGraph: {
    title: `免密自助充能中心 — ${BRAND.nameEn}`,
    description:
      "输入 MOLI 激活码，24 小时免密自助完成 ChatGPT Plus/Pro、Claude Pro 订阅升级与海外 Non-VoIP 接码核销。",
    url: `${BRAND.storeUrl}/redeem`,
    siteName: BRAND.nameEn,
    type: "website",
    locale: "zh_CN",
    images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: "MOLIPLY 免密自助充能中心" }],
  },
};

const FEATURES = [
  { icon: ShieldCheck, label: "安全核销", desc: "凭证加密，任务结束即清除" },
  { icon: Activity, label: "实时进度", desc: "任务状态自动轮询更新" },
  { icon: Headphones, label: "专业售后", desc: "异常任务转人工复核" },
  { icon: Zap, label: "24 小时服务", desc: "免密自助，随时充能" },
];

const HOWTO_JSON_LD = {
  "@context": "https://schema.org",
  "@type": "HowTo",
  name: "如何使用 MOLI 激活码完成免密自助充能",
  description: "使用商城发放的一次性 MOLI-XXXX-XXXX-XXXX 激活码，无需提供账号密码即可自动完成订阅升级或接码核销。",
  totalTime: "PT3M",
  step: [
    {
      "@type": "HowToStep",
      position: 1,
      name: "验证 MOLI 激活码",
      text: "在免密自助充能中心输入格式为 MOLI-XXXX-XXXX-XXXX 的一次性激活码并点击验证。",
    },
    {
      "@type": "HowToStep",
      position: 2,
      name: "提交加密临时会话或选择接码服务",
      text: "按页面指引粘贴目标账号临时 Session JSON / sessionKey（AES-256-GCM 加密存储，任务结束 5 分钟内清除），或选择 Non-VoIP 接码地区。",
    },
    {
      "@type": "HowToStep",
      position: 3,
      name: "实时追踪自动交付结果",
      text: "系统每 2 秒自动同步充能进度，1–3 分钟内完成订阅激活；可恢复异常自动释放激活码不扣费。",
    },
  ],
};

export default function RedeemPage() {
  return (
    <div className="relative">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(HOWTO_JSON_LD) }}
      />
      <div className="container-page relative pb-16 pt-28">
        <div className="text-center">
          <p className="eyebrow justify-center">MOLIPLY AUTO-RECHARGE GATEWAY</p>
          <h1 className="section-title mt-4 text-[var(--ink)]">
            MOLIPLY · 免密自助充能中心
          </h1>
          <p className="mx-auto mt-3 max-w-xl text-sm text-[var(--ink-2)]">
            输入 MOLI 激活码，按指引完成核销，实时查看自动充能进度。
          </p>
        </div>

        <LiveSupplyTelemetry className="mx-auto mt-8 max-w-3xl" />

        <Suspense fallback={<RedeemWizard initialCode="" />}>
          <RedeemWizardQueryBridge />
        </Suspense>

        <div className="surface mt-8 grid gap-2 p-3 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((feature) => {
            const Icon = feature.icon;
            return (
              <div key={feature.label} className="flex items-center gap-3 rounded-xl px-3 py-3">
                <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--panel-2)] text-[var(--status-good)]">
                  <Icon size={15} />
                </span>
                <div>
                  <p className="text-xs font-medium text-[var(--ink)]">{feature.label}</p>
                  <p className="mt-0.5 text-[11px] text-[var(--ink-3)]">{feature.desc}</p>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
