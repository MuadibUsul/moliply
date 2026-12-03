"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowRight,
  ArrowUpRight,
  Braces,
  ChevronDown,
  Code2,
  Gem,
  HelpCircle,
  Layers3,
  Palette,
  Search,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { ProductCard } from "@/components/ProductCard";
import { api, queryString } from "@/lib/api";
import type { ProductsResponse } from "@/lib/types";

const TABS = [
  { key: "all", label: "全部" },
  { key: "ai", label: "AI 会员" },
  { key: "accounts", label: "独享成品号" },
  { key: "software", label: "软件订阅" },
  { key: "developer", label: "开发工具" },
  { key: "api", label: "API 额度" },
] as const;

const CATEGORY_ICONS: Record<string, typeof Sparkles> = {
  AI_MEMBERSHIP: Sparkles,
  SOFTWARE: Layers3,
  DEVELOPER: Code2,
  DESIGN: Palette,
  DIGITAL: Gem,
  API: Braces,
};

const SORT_ITEMS = [
  { value: "default", label: "默认排序" },
  { value: "popular", label: "销量优先" },
  { value: "price-asc", label: "价格从低到高" },
  { value: "price-desc", label: "价格从高到低" },
  { value: "newest", label: "最新上架" },
] as const;

function CatalogUrlParamsSync({
  onSync,
}: {
  onSync: (category: string, q: string) => void;
}) {
  const searchParams = useSearchParams();
  const urlCategory = searchParams.get("category") || "";
  const urlQuery = searchParams.get("q") || "";

  useEffect(() => {
    onSync(urlCategory, urlQuery);
  }, [urlCategory, urlQuery, onSync]);

  return null;
}

export function ProductsCatalogClient({
  initialData,
  initialCategory = "",
  headingTitle = "探索所有数字服务.",
  headingSubtitle = "找到适合你的 AI 工具、会员订阅与数字权益。",
}: {
  initialData: ProductsResponse | null;
  initialCategory?: string;
  headingTitle?: string;
  headingSubtitle?: string;
}) {
  const [category, setCategory] = useState(initialCategory);
  const [delivery, setDelivery] = useState("");
  const [tab, setTab] = useState(
    initialCategory === "AI_MEMBERSHIP"
      ? "ai"
      : initialCategory === "SOFTWARE"
        ? "software"
        : initialCategory === "DEVELOPER"
          ? "developer"
          : initialCategory === "API"
            ? "api"
            : "all",
  );
  const [query, setQuery] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [sort, setSort] = useState("default");
  const [sortOpen, setSortOpen] = useState(false);
  const [data, setData] = useState<ProductsResponse | null>(initialData);
  const [loading, setLoading] = useState<boolean>(!initialData);
  const [error, setError] = useState<string | null>(null);
  const skippedHydratedLoad = useRef(false);

  const handleUrlSync = useCallback(
    (urlCategory: string, urlQuery: string) => {
      if (urlCategory) {
        setCategory((prev) => (prev === urlCategory ? prev : urlCategory));
      } else if (!initialCategory) {
        setCategory("");
      }
      setQuery((prev) => (prev === urlQuery ? prev : urlQuery));
      setSubmittedQuery((prev) => (prev === urlQuery ? prev : urlQuery));
    },
    [initialCategory],
  );

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api<ProductsResponse>(
      `/api/v1/store/products${queryString({
        category: category || undefined,
        delivery: delivery || undefined,
        q: submittedQuery || undefined,
        sort,
        page_size: 24,
      })}`,
    )
      .then(setData)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [category, delivery, submittedQuery, sort]);

  useEffect(() => {
    if (
      !skippedHydratedLoad.current &&
      initialData &&
      category === initialCategory &&
      !delivery &&
      !submittedQuery &&
      sort === "default"
    ) {
      skippedHydratedLoad.current = true;
      return;
    }
    skippedHydratedLoad.current = true;
    load();
  }, [load, initialData, initialCategory, category, delivery, submittedQuery, sort]);

  function selectTab(key: string) {
    setTab(key);
    if (key === "all") {
      setCategory("");
      setDelivery("");
    } else if (key === "accounts") {
      setCategory("");
      setDelivery("ACCOUNT_CREDENTIALS");
    } else {
      const categoryKey =
        key === "ai" ? "AI_MEMBERSHIP" : key === "software" ? "SOFTWARE" : key === "developer" ? "DEVELOPER" : "API";
      setCategory(categoryKey);
      setDelivery("");
    }
  }

  function selectCategory(key: string) {
    setCategory(key);
    setTab("all");
    setDelivery("");
  }

  const activeTab = tab;
  const products = data?.items || [];
  const allCount = (data?.categories || []).reduce((sum, item) => sum + item.count, 0) || (data?.total ?? 0);

  return (
    <div className="relative overflow-hidden">
      <Suspense fallback={null}>
        <CatalogUrlParamsSync onSync={handleUrlSync} />
      </Suspense>
      <div className="container-page relative pb-16 pt-28">
        <div className="max-w-2xl">
          <p className="eyebrow">MOLIPLY STORE</p>
          <h1 className="section-title mt-3 text-[var(--ink)]">
            {headingTitle}
          </h1>
          <p className="mt-3 text-[15px] text-[var(--ink-2)]">{headingSubtitle}</p>
        </div>

        <div className="mt-10 grid gap-6 md:grid-cols-[236px_1fr]">
          {/* Sidebar */}
          <aside className="hidden md:block">
            <div className="sticky top-24 space-y-4">
              <div className="surface p-4">
                <div className="flex items-center justify-between px-2 pb-3">
                  <span className="text-xs font-semibold text-[var(--ink)]">商品分类</span>
                  <span className="label-mono text-[10px]">全部 {allCount}</span>
                </div>
                <div className="grid gap-1">
                  <button
                    type="button"
                    onClick={() => selectCategory("")}
                    className={`flex items-center justify-between rounded-full px-3.5 py-2.5 text-left text-xs font-medium transition ${
                      !category ? "keep-light bg-[var(--accent)] text-[var(--accent-ink)]" : "text-[var(--ink-2)] hover:bg-[var(--panel-2)]"
                    }`}
                  >
                    <span className="flex items-center gap-2.5">
                      <SlidersHorizontal size={14} />
                      全部商品
                    </span>
                    <span className={!category ? "keep-light opacity-80" : "text-[var(--ink-3)]"}>{allCount}</span>
                  </button>
                  {(data?.categories || []).map((item) => {
                    const Icon = CATEGORY_ICONS[item.key] || Sparkles;
                    const active = category === item.key;
                    return (
                      <button
                        key={item.key}
                        type="button"
                        onClick={() => selectCategory(item.key)}
                        className={`flex items-center justify-between rounded-full px-3.5 py-2.5 text-left text-xs font-medium transition ${
                          active
                            ? "keep-light bg-[var(--accent)] text-[var(--accent-ink)]"
                            : "text-[var(--ink-2)] hover:bg-[var(--panel-2)]"
                        }`}
                      >
                        <span className="flex items-center gap-2.5">
                          <Icon size={14} className={active ? "keep-light opacity-90" : "text-[var(--ink-3)]"} />
                          {item.label}
                        </span>
                        <span className={active ? "keep-light opacity-80" : "text-[var(--ink-3)]"}>{item.count}</span>
                      </button>
                    );
                  })}
                </div>

                <div className="my-4 h-px bg-[var(--line)]" />
                <p className="px-2 pb-2 text-[11px] font-medium text-[var(--ink-3)]">交付方式</p>
                <div className="grid gap-1">
                  {[
                    { key: "", label: "全部交付" },
                    { key: "ACTIVATION_CODE", label: "激活码核销" },
                    { key: "ACCOUNT_CREDENTIALS", label: "账密直发" },
                  ].map((item) => (
                    <button
                      key={item.label}
                      type="button"
                      onClick={() => setDelivery(item.key)}
                      className={`flex items-center gap-2.5 rounded-full px-3.5 py-2 text-left text-xs transition ${
                        delivery === item.key
                          ? "bg-[var(--accent-soft)] font-medium text-[var(--status-good)]"
                          : "text-[var(--ink-2)] hover:bg-[var(--panel-2)]"
                      }`}
                    >
                      <span
                        className={`h-2.5 w-2.5 rounded-full border ${
                          delivery === item.key
                            ? "border-[var(--status-good)] bg-[var(--status-good)]"
                            : "border-[var(--line)]"
                        }`}
                      />
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="surface p-5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--panel-2)] text-[var(--status-good)]">
                  <HelpCircle size={16} />
                </div>
                <p className="mt-4 text-sm font-semibold text-[var(--ink)]">需要帮助？</p>
                <p className="mt-1.5 text-[11.5px] leading-5 text-[var(--ink-2)]">
                  我们随时为你解答购买、核销和售后问题。
                </p>
                <Link href="/help" className="btn-soft mt-4 w-full">
                  联系支持
                  <ArrowRight size={13} />
                </Link>
              </div>
            </div>
          </aside>

          {/* Main */}
          <section>
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-3">
                <span className="eyebrow">PRODUCTS</span>
                <span className="text-[10px] text-[var(--ink-3)]">/</span>
                <span className="label-mono text-[10.5px]">{activeTab}</span>
              </div>
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                <form
                  onSubmit={(event) => {
                    event.preventDefault();
                    setSubmittedQuery(query.trim());
                  }}
                  className="relative"
                >
                  <Search size={14} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--ink-3)]" />
                  <input
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="搜索商品"
                    className="h-10 w-full rounded-full border border-[var(--line)] bg-[var(--panel)] pl-9 pr-4 text-xs text-[var(--ink)] outline-none transition placeholder:text-[var(--ink-3)] focus:border-[var(--status-good)] sm:w-[210px]"
                    aria-label="搜索商品"
                  />
                </form>
                <div className="relative">
                  <button
                    type="button"
                    onClick={() => setSortOpen((v) => !v)}
                    aria-expanded={sortOpen}
                    aria-label="排序方式"
                    className="flex h-10 w-full items-center justify-between gap-2 rounded-full border border-[var(--line)] bg-[var(--panel)] px-4 text-xs font-medium text-[var(--ink)] outline-none transition hover:border-[var(--ink)] sm:w-[144px]"
                  >
                    <span>{SORT_ITEMS.find((s) => s.value === sort)?.label || "默认排序"}</span>
                    <ChevronDown size={13} className={`text-[var(--ink-3)] transition ${sortOpen ? "rotate-180" : ""}`} />
                  </button>
                  {sortOpen && (
                    <div className="surface absolute right-0 top-12 z-30 w-[160px] rounded-2xl p-1.5 shadow-xl">
                      {SORT_ITEMS.map((opt) => (
                        <button
                          key={opt.value}
                          type="button"
                          onClick={() => {
                            setSort(opt.value);
                            setSortOpen(false);
                          }}
                          className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-xs transition ${
                            sort === opt.value
                              ? "bg-[var(--accent-soft)] font-semibold text-[var(--status-good)]"
                              : "text-[var(--ink-2)] hover:bg-[var(--panel-2)] hover:text-[var(--ink)]"
                          }`}
                        >
                          <span>{opt.label}</span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>

            <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
              <h2 className="font-display text-[28px] font-semibold tracking-tight text-[var(--ink)]">
                全部商品 <span className="ml-1.5 font-mono text-sm font-normal text-[var(--ink-3)]">{data?.total ?? 0}</span>
              </h2>
            </div>

            <div className="scrollbar-thin mt-4 flex gap-2 overflow-x-auto pb-1">
              {TABS.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => selectTab(item.key)}
                  className={`shrink-0 rounded-full border px-4 py-2 text-xs font-medium transition ${
                    activeTab === item.key
                      ? "keep-light border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-ink)]"
                      : "border-[var(--line)] bg-[var(--panel)] text-[var(--ink-2)] hover:border-[var(--ink)] hover:text-[var(--ink)]"
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>

            <div className="mt-5">
              {error ? (
                <div className="surface flex flex-col items-center gap-3 px-6 py-16 text-center">
                  <p className="text-sm text-[var(--ink-2)]">加载失败：{error}</p>
                  <button type="button" onClick={load} className="btn-soft">重新加载</button>
                </div>
              ) : loading ? (
                <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                  {Array.from({ length: 6 }).map((_, index) => (
                    <div key={index} className="surface min-h-[210px] p-5">
                      <div className="skeleton h-14 w-14" />
                      <div className="skeleton mt-5 h-4 w-28" />
                      <div className="skeleton mt-2 h-3 w-40" />
                      <div className="skeleton mt-8 h-6 w-24" />
                    </div>
                  ))}
                </div>
              ) : products.length === 0 ? (
                <div className="surface flex flex-col items-center gap-3 px-6 py-16 text-center">
                  <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] text-[var(--ink-3)]">
                    <Search size={20} />
                  </div>
                  <p className="text-sm text-[var(--ink)]">没有找到匹配的商品</p>
                  <p className="text-xs text-[var(--ink-2)]">试试其他关键词，或查看全部商品。</p>
                  <button
                    type="button"
                    onClick={() => {
                      setQuery("");
                      setSubmittedQuery("");
                      setCategory("");
                      setDelivery("");
                      setTab("all");
                    }}
                    className="btn-soft"
                  >
                    清空筛选
                  </button>
                </div>
              ) : (
                <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                  {products.map((product) => (
                    <ProductCard key={product.id} product={product} />
                  ))}
                </div>
              )}
            </div>

            <div className="mt-8 flex items-center justify-between rounded-2xl border border-[var(--line)] bg-[var(--panel)] px-5 py-4">
              <p className="text-[11.5px] text-[var(--ink-2)]">所有商品均支持 24 小时自动交付与订单状态查询</p>
              <Link href="/redeem" className="link-arrow">
                激活码核销
                <ArrowUpRight size={12} />
              </Link>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
