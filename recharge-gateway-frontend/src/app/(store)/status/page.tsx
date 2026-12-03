import type { Metadata } from "next";
import { PublicStatusClient, type StatusResponse } from "@/components/PublicStatusClient";
import { BRAND } from "@/config/brand";
import { getSsrApiOrigin } from "@/lib/ssr";

export const revalidate = 30;

export const metadata: Metadata = {
  title: "平台实时运行状态 · 商城与 AI 网关监控",
  description:
    "实时查看 MOLIPLY 数字商城、MOLIPLY.COM 统一 AI API 网关、CCE Claude 号池与 24 小时自动充能集群的在线健康度与 SLA 状态。",
  alternates: {
    canonical: `${BRAND.storeUrl}/status`,
  },
  openGraph: {
    title: `平台实时运行状态 — ${BRAND.nameEn}`,
    description: "MOLIPLY 商城收单、AI API 网关、Claude 号池与自动履约集群实时运行状态。",
    url: `${BRAND.storeUrl}/status`,
    siteName: BRAND.nameEn,
    type: "website",
    locale: "zh_CN",
    images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: "MOLIPLY 系统状态" }],
  },
};

async function fetchInitialStatus(): Promise<StatusResponse | null> {
  try {
    const res = await fetch(`${getSsrApiOrigin()}/api/v1/store/status`, {
      next: { revalidate: 30 },
      signal: AbortSignal.timeout(3500),
    });
    if (res.ok) {
      return (await res.json()) as StatusResponse;
    }
  } catch {
    // Fallback to client hydration when backend unreachable during build
  }
  return null;
}

export default async function PublicStatusPage() {
  const initialData = await fetchInitialStatus();
  return <PublicStatusClient initialData={initialData} />;
}
