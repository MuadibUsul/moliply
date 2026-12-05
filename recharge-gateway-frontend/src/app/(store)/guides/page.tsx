import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, BookOpen, Clock3 } from "lucide-react";
import { BRAND } from "@/config/brand";
import { GUIDES } from "@/config/guides";

export const metadata: Metadata = {
  title: "AI 账号与充能实战指南 · 防封、免密核销与接码教程",
  description:
    "MOLIPLY 官方实战教程：ChatGPT Plus 免密充能安全原理、Claude Pro 成品号防封指南、Session JSON 提取步骤、Non-VoIP 实体接码及 AI 编程方案对比。",
  alternates: {
    canonical: `${BRAND.storeUrl}/guides`,
  },
  openGraph: {
    title: `AI 账号与充能实战指南 — ${BRAND.nameEn}`,
    description: "免密充能、成品号防封、Session 提取与美区 Non-VoIP 接码教程。",
    url: `${BRAND.storeUrl}/guides`,
    siteName: BRAND.nameEn,
    type: "website",
    locale: "zh_CN",
    images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: "MOLIPLY 实战指南" }],
  },
};

export default function GuidesIndexPage() {
  const itemListJsonLd = {
    "@context": "https://schema.org",
    "@type": "ItemList",
    name: "MOLIPLY AI 会员与数字服务实战指南",
    numberOfItems: GUIDES.length,
    itemListElement: GUIDES.map((g, i) => ({
      "@type": "ListItem",
      position: i + 1,
      url: `${BRAND.storeUrl}/guides/${g.slug}`,
      name: g.title,
    })),
  };

  return (
    <div className="container-page pb-20 pt-28">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(itemListJsonLd) }}
      />

      <div className="max-w-3xl">
        <p className="eyebrow">MOLIPLY FIELD GUIDES</p>
        <h1 className="section-title mt-3 text-[var(--ink)]">
          AI 会员充能与账号实战指南.
        </h1>
        <p className="mt-3 text-[15px] leading-relaxed text-[var(--ink-2)]">
          基于 MOLIPLY 真实交付机制撰写的操作手顺：覆盖免密 Session 核销、成品号防封、美区 Non-VoIP 接码与 30 天质保细则。
        </p>
      </div>

      <div className="mt-10 grid gap-5 md:grid-cols-2">
        {GUIDES.map((guide) => (
          <Link
            key={guide.slug}
            href={`/guides/${guide.slug}`}
            className="surface surface-hover group flex flex-col justify-between p-6"
          >
            <div>
              <div className="flex items-center justify-between gap-2 text-[11px] text-[var(--ink-3)]">
                <span className="badge">{guide.category}</span>
                <span className="inline-flex items-center gap-1 font-mono">
                  <Clock3 size={12} />
                  {guide.readMinutes} min · {guide.updatedAt}
                </span>
              </div>
              <h2 className="mt-4 text-lg font-semibold leading-snug text-[var(--ink)] group-hover:text-[var(--status-good)]">
                {guide.title}
              </h2>
              <p className="mt-2.5 text-xs leading-6 text-[var(--ink-2)]">{guide.description}</p>
            </div>
            <span className="mt-5 inline-flex items-center gap-1.5 text-xs font-medium text-[var(--status-good)]">
              <BookOpen size={13} />
              阅读完整指南
              <ArrowRight size={13} className="transition group-hover:translate-x-0.5" />
            </span>
          </Link>
        ))}
      </div>
    </div>
  );
}
