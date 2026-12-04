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
] as const;

const LOGO_KEYS = ["gpt", "claude", "cursor", "midjourney", "github", "notion", "api", "default"] as const;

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
    sku_type: product.variants[0]?.sku_type || "",
    variant_label: product.variants[0]?.label || "1 个月标准版",
    months: String(product.variants[0]?.months ?? 1),
  };
}

/**
 * Create/edit a catalogue product.
 *
 * Only the fields the API accepts are exposed. ``slug`` freezes after creation
 * because published links and the sitemap already reference it; a variant is
 * always kept because orders resolve through one even when the product has a
 * single price.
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
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm(product ? fromProduct(product) : EMPTY);
    setError(null);
  }, [open, product]);

  const needsSku = form.delivery_type === "ACTIVATION_CODE";
  const title = editing ? "编辑商品" : "新建商品";

  const invalid = useMemo(() => {
    if (!form.name.trim()) return "请填写商品名称";
    if (!editing && !form.slug.trim()) return "请填写商品 slug";
    if (!form.price || Number(form.price) <= 0) return "请填写有效售价";
    if (!form.variant_label.trim()) return "请填写规格名称";
    if (needsSku) {
      if (!form.sku_type) return "激活码商品必须选择 SKU";
      if (editing && product?.variants.length && !product.variants.some((v) => v.sku_type === form.sku_type)) {
        return "已有变体无法改 SKU，请到卡密页调整或新建商品";
      }
    }
    return null;
  }, [form, editing, needsSku, product]);

  function set<K extends keyof Form>(key: K, value: Form[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit() {
    if (invalid) {
      setError(invalid);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      if (editing) {
        await api(`/api/v1/admin/products/${product.id}`, {
          method: "PATCH",
          body: {
            name: form.name.trim(),
            subtitle: form.subtitle.trim(),
            price: Number(form.price),
            original_price: form.original_price ? Number(form.original_price) : 0,
            badge: form.badge.trim(),
            warranty: form.warranty.trim(),
            delivery_note: form.delivery_note.trim(),
            description: form.description,
            base_sales_count: Number(form.base_sales_count || 0),
            fulfillment_strategy: form.fulfillment_strategy,
          },
        });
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
            <select value={form.category} onChange={(e) => set("category", e.target.value)} disabled={editing} className="admin-input w-full disabled:opacity-60">
              {CATEGORIES.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
            </select>
          </div>
          <div>
            <label className="admin-label">交付方式</label>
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
            <select value={form.logo_key} onChange={(e) => set("logo_key", e.target.value)} disabled={editing} className="admin-input w-full disabled:opacity-60">
              {LOGO_KEYS.map((key) => <option key={key} value={key}>{key}</option>)}
            </select>
          </div>
        </div>

        {needsSku && (
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="admin-label">SKU（决定进哪个库存池）</label>
              <select value={form.sku_type} onChange={(e) => set("sku_type", e.target.value)} disabled={editing} className="admin-input w-full disabled:opacity-60">
                <option value="">请选择</option>
                {skuOptions.map((option) => <option key={option.key} value={option.key}>{option.label} · {option.key}</option>)}
              </select>
            </div>
            <div>
              <label className="admin-label">规格名称</label>
              <input value={form.variant_label} onChange={(e) => set("variant_label", e.target.value)} className="admin-input w-full" placeholder="1 个月标准版" />
            </div>
          </div>
        )}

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
