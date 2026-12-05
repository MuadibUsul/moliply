"use client";

import { Loader2, Save } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Modal } from "@/components/Modal";
import { api } from "@/lib/api";
import { handleAdminError } from "@/lib/admin";
import type { AdminProduct } from "@/lib/types";

const CATEGORIES = [
  { key: "AI_MEMBERSHIP", label: "AI 会员" },
  { key: "SOFTWARE", label: "软件订阅" },
  { key: "DEVELOPER", label: "开发工具" },
  { key: "DESIGN", label: "设计创作" },
  { key: "DIGITAL", label: "数字商品" },
  { key: "API", label: "API 额度" },
] as const;

const DELIVERY_TYPES = [
  { key: "ACTIVATION_CODE", label: "MOLI 激活码" },
  { key: "ACCOUNT_CREDENTIALS", label: "账密直发" },
] as const;

const STRATEGIES = [
  { key: "STOCK", label: "库存直发" },
  { key: "JIT_ACCOUNT_RECHARGE", label: "JIT 下单即充" },
  { key: "CCE_ACCOUNT_KEY", label: "CCE 账号交付" },
  { key: "RELAY_API_KEY", label: "API 密钥直发" },
] as const;

const LOGO_KEYS = ["gpt", "claude", "gemini", "cursor", "midjourney", "github", "notion", "api", "default"] as const;

type EditableVariant = {
  id: number;
  label: string;
  months: string;
  price: string;
  original_price: string;
  sku_type: string | null;
  active: boolean;
};

type Form = {
  slug: string;
  name: string;
  subtitle: string;
  category: string;
  brand: string;
  logo_key: string;
  delivery_type: string;
  fulfillment_strategy: string;
  price: string;
  original_price: string;
  badge: string;
  warranty: string;
  delivery_note: string;
  description: string;
  base_sales_count: string;
  sort_order: string;
  sku_type: string;
  variant_label: string;
  months: string;
};

const EMPTY: Form = {
  slug: "",
  name: "",
  subtitle: "",
  category: "AI_MEMBERSHIP",
  brand: "MOLIPLY",
  logo_key: "gpt",
  delivery_type: "ACTIVATION_CODE",
  fulfillment_strategy: "STOCK",
  price: "",
  original_price: "",
  badge: "",
  warranty: "30 天质保",
  delivery_note: "支付后自动发货",
  description: "",
  base_sales_count: "0",
  sort_order: "0",
  sku_type: "",
  variant_label: "1 个月标准版",
  months: "1",
};

function fromProduct(product: AdminProduct): Form {
  return {
    slug: product.slug,
    name: product.name,
    subtitle: product.subtitle,
    category: product.category,
    brand: product.brand,
    logo_key: product.logo_key,
    delivery_type: product.delivery_type,
    fulfillment_strategy: product.fulfillment_strategy || "STOCK",
    price: String(product.price),
    original_price: product.original_price ? String(product.original_price) : "",
    badge: product.badge || "",
    warranty: product.warranty,
    delivery_note: product.delivery_note,
    description: product.description,
    base_sales_count: String(product.base_sales_count ?? 0),
    sort_order: String(product.sort_order ?? 0),
    sku_type: product.variants[0]?.sku_type || "",
    variant_label: product.variants[0]?.label || "1 个月标准版",
    months: String(product.variants[0]?.months ?? 1),
  };
}

function variantsFromProduct(product: AdminProduct): EditableVariant[] {
  return product.variants.map((v) => ({
    id: v.id,
    label: v.label,
    months: String(v.months),
    price: String(v.price),
    original_price: v.original_price ? String(v.original_price) : "",
    sku_type: v.sku_type,
    active: v.active,
  }));
}

/**
 * Create/edit a catalogue product and its variants.
 *
 * ``slug`` freezes after creation because published links and the sitemap already
 * reference it. Single-variant price edits and multi-variant edits both sync
 * directly to ``ProductVariant`` so storefront checkout and detail pages always
 * reflect the updated price.
 */
export function ProductEditorModal({
  open,
  product,
  skuOptions,
  onClose,
  onSaved,
}: {
  open: boolean;
  product: AdminProduct | null;
  skuOptions: { key: string; label: string }[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const editing = product !== null;
  const [form, setForm] = useState<Form>(EMPTY);
  const [variants, setVariants] = useState<EditableVariant[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm(product ? fromProduct(product) : EMPTY);
    setVariants(product ? variantsFromProduct(product) : []);
    setError(null);
  }, [open, product]);

  const needsSku = form.delivery_type === "ACTIVATION_CODE";
  const multiVariant = editing && variants.length > 1;
  const title = editing ? "编辑商品" : "新建商品";

  const invalid = useMemo(() => {
    if (!form.name.trim()) return "请填写商品名称";
    if (!editing && !form.slug.trim()) return "请填写商品 slug";
    if (!editing && !/^[a-z0-9](?:[a-z0-9-]{0,94}[a-z0-9])?$/.test(form.slug.trim().toLowerCase())) {
      return "商品 slug 仅支持小写字母、数字和连字符（-）";
    }
    if (multiVariant) {
      for (const v of variants) {
        if (!v.label.trim()) return "请填写所有规格名称";
        if (!v.price || Number(v.price) <= 0) return `规格「${v.label || "未命名"}」售价必须大于 0`;
        const m = Number(v.months || 1);
        if (!Number.isInteger(m) || m < 1 || m > 36) return `规格「${v.label}」有效月数需为 1–36 的整数`;
      }
    } else {
      if (!form.price || Number(form.price) <= 0) return "请填写有效售价";
      if (!form.variant_label.trim()) return "请填写规格名称";
      const m = Number(form.months || 1);
      if (!Number.isInteger(m) || m < 1 || m > 36) return "有效月数需为 1–36 的整数";
    }
    if (needsSku && !editing && !form.sku_type) {
      return "激活码商品必须选择 SKU";
    }
    return null;
  }, [form, editing, multiVariant, variants, needsSku]);

  function set<K extends keyof Form>(key: K, value: Form[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function updateVariantField(idx: number, patch: Partial<EditableVariant>) {
    setVariants((prev) => prev.map((v, i) => (i === idx ? { ...v, ...patch } : v)));
  }

  async function submit() {
    if (invalid) {
      setError(invalid);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      if (editing && product) {
        const activeVariantPrices = multiVariant
          ? variants.filter((v) => v.active).map((v) => Number(v.price))
          : [];
        const basePrice = multiVariant
          ? (activeVariantPrices.length ? Math.min(...activeVariantPrices) : Number(variants[0].price))
          : Number(form.price);
        const baseOrigPrice = multiVariant
          ? undefined
          : form.original_price
            ? Number(form.original_price)
            : 0;

        await api(`/api/v1/admin/products/${product.id}`, {
          method: "PATCH",
          body: {
            name: form.name.trim(),
            subtitle: form.subtitle.trim(),
            category: form.category,
            brand: form.brand.trim(),
            logo_key: form.logo_key,
            sort_order: Number(form.sort_order || 0),
            price: basePrice,
            ...(baseOrigPrice !== undefined ? { original_price: baseOrigPrice } : {}),
            badge: form.badge.trim(),
            warranty: form.warranty.trim(),
            delivery_note: form.delivery_note.trim(),
            description: form.description,
            base_sales_count: Number(form.base_sales_count || 0),
            fulfillment_strategy: form.fulfillment_strategy,
          },
        });

        if (multiVariant) {
          for (const v of variants) {
            await api(`/api/v1/admin/variants/${v.id}`, {
              method: "PATCH",
              body: {
                label: v.label.trim(),
                months: Number(v.months || 1),
                price: Number(v.price),
                original_price: v.original_price ? Number(v.original_price) : 0,
                active: v.active,
              },
            });
          }
        } else if (product.variants.length === 1) {
          const sole = product.variants[0];
          await api(`/api/v1/admin/variants/${sole.id}`, {
            method: "PATCH",
            body: {
              label: form.variant_label.trim(),
              months: Number(form.months || 1),
              price: Number(form.price),
              original_price: form.original_price ? Number(form.original_price) : 0,
            },
          });
        }
      } else {
        await api("/api/v1/admin/products", {
          method: "POST",
          body: {
            slug: form.slug.trim().toLowerCase(),
            name: form.name.trim(),
            subtitle: form.subtitle.trim(),
            category: form.category,
            brand: form.brand.trim(),
            logo_key: form.logo_key,
            delivery_type: form.delivery_type,
            fulfillment_strategy: form.fulfillment_strategy,
            price: Number(form.price),
            original_price: form.original_price ? Number(form.original_price) : null,
            badge: form.badge.trim() || null,
            warranty: form.warranty.trim(),
            delivery_note: form.delivery_note.trim(),
            description: form.description,
            base_sales_count: Number(form.base_sales_count || 0),
            sort_order: Number(form.sort_order || 0),
            sku_type: needsSku ? form.sku_type : null,
            variant_label: form.variant_label.trim(),
            months: Number(form.months || 1),
          },
        });
      }
      onSaved();
      onClose();
    } catch (err) {
      setError(handleAdminError(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal open={open} onClose={onClose} title={title} maxWidth="max-w-3xl">
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="admin-label">商品名称</label>
            <input value={form.name} onChange={(e) => set("name", e.target.value)} className="admin-input w-full" placeholder="ChatGPT Plus" />
          </div>
          <div>
            <label className="admin-label">商品 slug{editing && "（不可改）"}</label>
            <input
              value={form.slug}
              onChange={(e) => set("slug", e.target.value)}
              disabled={editing}
              className="admin-input w-full font-mono disabled:opacity-60"
              placeholder="chatgpt-plus-1m-recharge"
            />
          </div>
        </div>

        <div>
          <label className="admin-label">副标题</label>
          <input value={form.subtitle} onChange={(e) => set("subtitle", e.target.value)} className="admin-input w-full" placeholder="1个月代充 · MOLI 激活码" />
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="admin-label">分类</label>
            <select value={form.category} onChange={(e) => set("category", e.target.value)} className="admin-input w-full">
              {CATEGORIES.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
            </select>
          </div>
          <div>
            <label className="admin-label">交付方式{editing && "（不可改）"}</label>
            <select value={form.delivery_type} onChange={(e) => set("delivery_type", e.target.value)} disabled={editing} className="admin-input w-full disabled:opacity-60">
              {DELIVERY_TYPES.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
            </select>
          </div>
          <div>
            <label className="admin-label">履约策略</label>
            <select value={form.fulfillment_strategy} onChange={(e) => set("fulfillment_strategy", e.target.value)} className="admin-input w-full">
              {STRATEGIES.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
            </select>
          </div>
        </div>

        {!multiVariant ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="admin-label">售价（元）</label>
                <input value={form.price} onChange={(e) => set("price", e.target.value)} inputMode="decimal" className="admin-input w-full" placeholder="133.00" />
              </div>
              <div>
                <label className="admin-label">原价（元，留空不显示）</label>
                <input value={form.original_price} onChange={(e) => set("original_price", e.target.value)} inputMode="decimal" className="admin-input w-full" placeholder="199.00" />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              {needsSku && (
                <div>
                  <label className="admin-label">SKU（决定库存池）</label>
                  <select value={form.sku_type} onChange={(e) => set("sku_type", e.target.value)} disabled={editing} className="admin-input w-full disabled:opacity-60">
                    <option value="">请选择</option>
                    {skuOptions.map((option) => <option key={option.key} value={option.key}>{option.label} · {option.key}</option>)}
                  </select>
                </div>
              )}
              <div>
                <label className="admin-label">规格名称</label>
                <input value={form.variant_label} onChange={(e) => set("variant_label", e.target.value)} className="admin-input w-full" placeholder="1 个月标准版" />
              </div>
              <div>
                <label className="admin-label">有效时长（月）</label>
                <input value={form.months} onChange={(e) => set("months", e.target.value)} inputMode="numeric" className="admin-input w-full" placeholder="1" />
              </div>
            </div>
          </>
        ) : (
          <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-3.5">
            <div className="mb-2.5 flex items-center justify-between">
              <span className="admin-label mb-0">多规格定价（保存后主售价自动对齐最低在售规格）</span>
            </div>
            <div className="space-y-2.5">
              {variants.map((v, idx) => (
                <div key={v.id} className="grid gap-2 rounded-lg border border-white/[0.06] bg-[#0a111e]/70 p-2.5 sm:grid-cols-[1.3fr_0.5fr_0.8fr_0.8fr_auto] sm:items-center">
                  <input
                    value={v.label}
                    onChange={(e) => updateVariantField(idx, { label: e.target.value })}
                    className="admin-input w-full text-xs"
                    placeholder="规格名称"
                  />
                  <input
                    value={v.months}
                    onChange={(e) => updateVariantField(idx, { months: e.target.value })}
                    inputMode="numeric"
                    className="admin-input w-full text-xs"
                    placeholder="月数"
                    title="有效月数"
                  />
                  <input
                    value={v.price}
                    onChange={(e) => updateVariantField(idx, { price: e.target.value })}
                    inputMode="decimal"
                    className="admin-input w-full text-xs"
                    placeholder="售价 ¥"
                  />
                  <input
                    value={v.original_price}
                    onChange={(e) => updateVariantField(idx, { original_price: e.target.value })}
                    inputMode="decimal"
                    className="admin-input w-full text-xs"
                    placeholder="原价 ¥"
                  />
                  <label className="flex items-center gap-1.5 text-[11px] text-slate-400">
                    <input
                      type="checkbox"
                      checked={v.active}
                      onChange={(e) => updateVariantField(idx, { active: e.target.checked })}
                      className="rounded border-white/20"
                    />
                    启用
                  </label>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-4">
          <div>
            <label className="admin-label">徽章</label>
            <input value={form.badge} onChange={(e) => set("badge", e.target.value)} className="admin-input w-full" placeholder="热销" />
          </div>
          <div>
            <label className="admin-label">品牌</label>
            <input value={form.brand} onChange={(e) => set("brand", e.target.value)} className="admin-input w-full" />
          </div>
          <div>
            <label className="admin-label">图标</label>
            <select value={form.logo_key} onChange={(e) => set("logo_key", e.target.value)} className="admin-input w-full">
              {LOGO_KEYS.map((key) => <option key={key} value={key}>{key}</option>)}
            </select>
          </div>
          <div>
            <label className="admin-label">排序权重（小在前）</label>
            <input value={form.sort_order} onChange={(e) => set("sort_order", e.target.value)} inputMode="numeric" className="admin-input w-full" />
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="admin-label">质保说明</label>
            <input value={form.warranty} onChange={(e) => set("warranty", e.target.value)} className="admin-input w-full" />
          </div>
          <div>
            <label className="admin-label">交付说明</label>
            <input value={form.delivery_note} onChange={(e) => set("delivery_note", e.target.value)} className="admin-input w-full" />
          </div>
          <div>
            <label className="admin-label">展示销量偏移</label>
            <input value={form.base_sales_count} onChange={(e) => set("base_sales_count", e.target.value)} inputMode="numeric" className="admin-input w-full" />
          </div>
        </div>

        <div>
          <label className="admin-label">商品描述（空行分段）</label>
          <textarea value={form.description} onChange={(e) => set("description", e.target.value)} className="admin-input min-h-[130px] w-full resize-y" />
        </div>

        {error && (
          <div className="rounded-xl border border-rose-400/20 bg-rose-400/[0.07] px-4 py-3 text-[11px] text-rose-200">{error}</div>
        )}

        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="btn-secondary py-2.5">取消</button>
          <button type="button" disabled={saving} onClick={() => void submit()} className="btn-primary py-2.5">
            {saving ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
            {editing ? "保存修改" : "创建商品"}
          </button>
        </div>
      </div>
    </Modal>
  );
}
