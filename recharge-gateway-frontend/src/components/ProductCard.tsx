import Link from "next/link";
import { ArrowUpRight, Radar } from "lucide-react";
import { BrandTile } from "@/components/BrandTile";
import { formatMoney, formatNumber } from "@/lib/format";
import type { Product } from "@/lib/types";

const CHARACTER_MAP: Record<string, string> = {
  claude: "/characters/claude.webp",
  gpt: "/characters/gpt.webp",
  gemini: "/characters/gemini.webp",
  deepseek: "/characters/deepseek.webp",
  grok: "/characters/grok.webp",
  kimi: "/characters/kimi.webp",
  qwen: "/characters/qwen.webp",
  glm: "/characters/glm.webp",
};

export function ProductCard({ product }: { product: Product }) {
  const restocking =
    product.purchasable === false ||
    (product.purchasable === undefined && product.stock !== null && product.stock <= 0);
  const onBackorder = product.availability === "BACKORDER";
  const note = restocking
    ? "补货中 · 可咨询客服"
    : onBackorder
      ? "自动发放 MOLI 激活码 · 专属通道保障"
      : product.delivery_note || "24 小时自动交付";

  const charImg = CHARACTER_MAP[(product.logo_key || "").toLowerCase()];

  return (
    <Link
      href={`/products/${product.slug}`}
      className="surface surface-hover group relative flex min-h-[224px] flex-col overflow-hidden p-5"
    >
      {product.badge && (
        <span className="badge-soft absolute left-5 top-4 z-10 text-[10.5px]">
          {product.badge}
        </span>
      )}

      <div className="flex items-start gap-3.5 pt-6">
        {charImg ? (
          <span className="flex h-[54px] w-[54px] shrink-0 items-center justify-center overflow-hidden rounded-[15px] border border-[var(--line)] bg-[#EBF7FC] p-1">
            <img src={charImg} alt={product.name} className="h-full w-full object-contain" loading="lazy" />
          </span>
        ) : (
          <BrandTile logoKey={product.logo_key} size={54} />
        )}
        <div className="min-w-0 pt-0.5">
          <h3 className="truncate font-sans text-[15px] font-semibold text-[var(--ink)]">
            {product.name}
          </h3>
          <p className="mt-1 line-clamp-2 text-[12px] leading-5 text-[var(--ink-2)]">{product.subtitle}</p>
        </div>
      </div>

      <div className="mt-auto flex items-end justify-between gap-3 border-t border-[var(--line)] pt-4 mt-5">
        <div className="min-w-0">
          <div className="flex items-baseline gap-2">
            <span className="price text-[26px]">{formatMoney(product.price)}</span>
            {product.original_price && (
              <span className="font-mono text-[11px] text-[var(--ink-3)] line-through">
                {formatMoney(product.original_price)}
              </span>
            )}
          </div>
          <p className={`mt-1 line-clamp-1 text-[11px] ${restocking ? "text-amber-600" : "text-[var(--ink-3)]"}`}>
            {note}
          </p>
        </div>
        <div className="flex flex-col items-end gap-1.5">
          <span className="label-mono text-[10px]">已售 {formatNumber(product.sold_count)}</span>
          <span className="keep-light flex h-9 w-9 items-center justify-center rounded-full bg-[var(--accent)] text-[var(--accent-ink)] transition group-hover:scale-105">
            {restocking ? <Radar size={15} /> : <ArrowUpRight size={15} />}
          </span>
        </div>
      </div>
    </Link>
  );
}
