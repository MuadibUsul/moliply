import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ArrowUpRight, CheckCircle2, ShieldCheck } from "lucide-react";
import { BRAND } from "@/config/brand";
import { GUIDES, getGuideBySlug } from "@/config/guides";

export function generateStaticParams() {
  return GUIDES.map((g) => ({ slug: g.slug }));
}

type Props = {
  params: Promise<{ slug: string }>;
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const guide = getGuideBySlug(slug);
  if (!guide) return { title: "指南未找到" };
  const canonical = `${BRAND.storeUrl}/guides/${guide.slug}`;
  return {
    title: guide.seoTitle,
    description: guide.description,
    alternates: { canonical },
    openGraph: {
      title: `${guide.seoTitle} — ${BRAND.nameEn}`,
      description: guide.description,
      url: canonical,
      siteName: BRAND.nameEn,
      type: "article",
      locale: "zh_CN",
      images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: guide.title }],
    },
    twitter: {
      card: "summary_large_image",
      title: guide.seoTitle,
      description: guide.description,
      images: ["/opengraph-image"],
    },
  };
}

export default async function GuideDetailPage({ params }: Props) {
  const { slug } = await params;
  const guide = getGuideBySlug(slug);
  if (!guide) notFound();

  const canonical = `${BRAND.storeUrl}/guides/${guide.slug}`;
  const isExternalSecondary = Boolean(guide.secondaryHref?.startsWith("http"));

  const articleJsonLd = {
    "@context": "https://schema.org",
    "@type": "Article",
    headline: guide.title,
    description: guide.description,
    dateModified: guide.updatedAt,
    datePublished: guide.updatedAt,
    mainEntityOfPage: canonical,
    author: { "@type": "Organization", name: BRAND.nameEn, legalName: BRAND.companyName },
    publisher: { "@id": `${BRAND.storeUrl}/#organization` },
  };

  const faqJsonLd = {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: guide.faqs.map((f) => ({
      "@type": "Question",
      name: f.q,
      acceptedAnswer: { "@type": "Answer", text: f.a },
    })),
  };

  const breadcrumbJsonLd = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: [
      { "@type": "ListItem", position: 1, name: "首页", item: BRAND.storeUrl },
      { "@type": "ListItem", position: 2, name: "实战指南", item: `${BRAND.storeUrl}/guides` },
      { "@type": "ListItem", position: 3, name: guide.title, item: canonical },
    ],
  };

  return (
    <article className="container-page pb-20 pt-28">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(articleJsonLd) }} />
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(faqJsonLd) }} />
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(breadcrumbJsonLd) }} />

      <div className="mx-auto max-w-3xl">
        <Link href="/guides" className="link-arrow mb-5 inline-flex">
          <ArrowLeft size={13} />
          返回全部实战指南
        </Link>

        <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--ink-3)]">
          <span className="badge">{guide.category}</span>
          <span className="font-mono">更新于 {guide.updatedAt} · 阅读约 {guide.readMinutes} 分钟</span>
        </div>

        <h1 className="mt-4 font-display text-[28px] font-bold leading-tight tracking-tight text-[var(--ink)] sm:text-[36px]">
          {guide.title}
        </h1>

        {/* Answer-First Summary Card for Human Readers & AI Search Citations */}
        <div className="tone-mint mt-6 rounded-2xl p-5 sm:p-6">
          <div className="flex items-center gap-2 font-mono text-[11px] font-semibold uppercase tracking-[0.12em] text-[#0284C7]">
            <ShieldCheck size={14} />
            核心结论（TL;DR）
          </div>
          <p className="mt-2.5 text-sm leading-7 text-[#062338]">{guide.answerFirst}</p>
        </div>

        <div className="mt-8 space-y-8">
          {guide.sections.map((sec) => (
            <section key={sec.heading} className="surface p-6">
              <h2 className="text-lg font-semibold text-[var(--ink)]">{sec.heading}</h2>
              <div className="mt-3 space-y-3 text-sm leading-7 text-[var(--ink-2)]">
                {sec.paragraphs.map((p) => (
                  <p key={p}>{p}</p>
                ))}
              </div>
              {sec.codeBlock && (
                <pre className="mt-4 overflow-x-auto rounded-xl bg-[#041726] p-4 font-mono text-xs text-[#E0F2FE]">
                  <code>{sec.codeBlock}</code>
                </pre>
              )}
              {sec.bullets && (
                <ul className="mt-4 space-y-2.5">
                  {sec.bullets.map((b) => (
                    <li key={b} className="flex items-start gap-2.5 text-xs leading-6 text-[var(--ink-2)]">
                      <CheckCircle2 size={14} className="mt-1 shrink-0 text-[var(--status-good)]" />
                      <span>{b}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          ))}

          {guide.faqs.length > 0 && (
            <section className="surface p-6">
              <h2 className="text-lg font-semibold text-[var(--ink)]">常见问题</h2>
              <div className="mt-4 space-y-3">
                {guide.faqs.map((faq) => (
                  <div key={faq.q} className="rounded-xl border border-[var(--line)] bg-[var(--panel-2)] p-4">
                    <h3 className="text-xs font-semibold text-[var(--ink)]">{faq.q}</h3>
                    <p className="mt-1.5 text-xs leading-6 text-[var(--ink-2)]">{faq.a}</p>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>

        <div className="mt-8 flex flex-wrap items-center gap-3 rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5">
          <Link href={guide.targetHref} className="btn-primary">
            {guide.targetLabel}
            <ArrowUpRight size={14} />
          </Link>
          {guide.secondaryHref &&
            (isExternalSecondary ? (
              <a href={guide.secondaryHref} target="_blank" rel="noreferrer" className="btn-secondary">
                {guide.secondaryLabel}
                <ArrowUpRight size={14} />
              </a>
            ) : (
              <Link href={guide.secondaryHref} className="btn-secondary">
                {guide.secondaryLabel}
                <ArrowUpRight size={14} />
              </Link>
            ))}
        </div>
      </div>
    </article>
  );
}
