"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ArrowRight, Minus, Plus, ShoppingBag, Sparkles, Trash2, X } from "lucide-react";
import { useEffect } from "react";
import { BrandTile } from "@/components/BrandTile";
import { useCart } from "@/lib/cart";
import { formatMoney } from "@/lib/format";

export function CartDrawer() {
  const router = useRouter();
  const pathname = usePathname();
  const { items, count, subtotal, drawerOpen, closeDrawer, setQuantity, removeItem, clear } = useCart();

  useEffect(() => {
    closeDrawer();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname]);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") closeDrawer();
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [drawerOpen, closeDrawer]);

  if (!drawerOpen) return null;

  return (
    <div
      className="fixed inset-0 z-[9998] flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label="购物车抽屉"
    >
      <div
        className="fixed inset-0 bg-[#062338]/35 backdrop-blur-sm transition-opacity"
        onClick={closeDrawer}
      />

      <aside className="relative z-10 flex h-full w-full max-w-[420px] flex-col border-l border-[var(--line)] bg-[var(--panel)] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[var(--line)] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-full border border-[var(--line)] bg-[var(--panel-2)] text-[var(--status-good)]">
              <ShoppingBag size={16} />
            </span>
            <div>
              <h2 className="text-sm font-semibold text-[var(--ink)]">购物车</h2>
              <p className="font-mono text-[10.5px] text-[var(--ink-3)]">
                {count > 0 ? `已选 ${count} 件数字服务` : "24H 自动发货"}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={closeDrawer}
            className="round-btn"
            aria-label="关闭购物车"
          >
            <X size={15} />
          </button>
        </div>

        {items.length === 0 ? (
          <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] text-[var(--ink-3)]">
              <ShoppingBag size={24} />
            </div>
            <p className="mt-4 font-display text-xl font-semibold text-[var(--ink)]">购物车还是空的</p>
            <p className="mt-1.5 text-xs leading-5 text-[var(--ink-2)]">
              挑选需要的 AI 会员、独享账号或 API 算力包，支付后自动秒发。
            </p>
            <div className="mt-6 flex w-full flex-col gap-2.5 max-w-[240px]">
              <Link href="/products" onClick={closeDrawer} className="btn-primary w-full">
                浏览全部商品
                <ArrowRight size={14} />
              </Link>
              <Link href="/products?category=API" onClick={closeDrawer} className="btn-secondary w-full">
                <Sparkles size={14} />
                选购 API 算力额度
              </Link>
            </div>
          </div>
        ) : (
          <>
            <div className="scrollbar-thin flex-1 divide-y divide-[var(--line)] overflow-y-auto px-5 py-2">
              {items.map((item) => (
                <div key={`${item.productId}-${item.variantId}`} className="flex gap-3.5 py-4">
                  <Link href={`/products/${item.slug}`} onClick={closeDrawer} className="shrink-0">
                    <BrandTile logoKey={item.logoKey} size={50} />
                  </Link>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <Link
                        href={`/products/${item.slug}`}
                        onClick={closeDrawer}
                        className="truncate text-xs font-semibold text-[var(--ink)] hover:text-[var(--status-good)]"
                      >
                        {item.name}
                      </Link>
                      <button
                        type="button"
                        onClick={() => removeItem(item.productId, item.variantId)}
                        className="shrink-0 text-[var(--ink-3)] transition hover:text-rose-500"
                        aria-label={`移除 ${item.name}`}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                    <p className="mt-0.5 truncate text-[11px] text-[var(--ink-3)]">
                      {item.specLabel || "标准规格"} · {item.deliveryType === "ACTIVATION_CODE" ? "激活码" : "自动交付"}
                    </p>
                    <div className="mt-2.5 flex items-center justify-between">
                      <div className="flex h-7 items-center rounded-full border border-[var(--line)] bg-[var(--panel-2)] px-1">
                        <button
                          type="button"
                          onClick={() => setQuantity(item.productId, item.variantId, item.quantity - 1)}
                          className="flex h-5 w-5 items-center justify-center rounded-full text-[var(--ink-2)] hover:text-[var(--ink)]"
                          aria-label="减少数量"
                        >
                          <Minus size={11} />
                        </button>
                        <span className="w-5 text-center font-mono text-[11px] font-semibold text-[var(--ink)]">
                          {item.quantity}
                        </span>
                        <button
                          type="button"
                          onClick={() => setQuantity(item.productId, item.variantId, item.quantity + 1)}
                          className="flex h-5 w-5 items-center justify-center rounded-full text-[var(--ink-2)] hover:text-[var(--ink)]"
                          aria-label="增加数量"
                        >
                          <Plus size={11} />
                        </button>
                      </div>
                      <span className="font-mono text-xs font-semibold text-[var(--ink)]">
                        {formatMoney(item.price * item.quantity)}
                      </span>
                    </div>
                  </div>
                </div>
              ))}
            </div>

            <div className="border-t border-[var(--line)] bg-[var(--panel-2)]/60 p-5">
              <div className="flex items-end justify-between">
                <div>
                  <span className="text-xs text-[var(--ink-2)]">商品小计</span>
                  <button
                    type="button"
                    onClick={clear}
                    className="ml-3 text-[11px] text-[var(--ink-3)] underline-offset-2 hover:text-rose-500 hover:underline"
                  >
                    清空
                  </button>
                </div>
                <span className="price text-[26px]">{formatMoney(subtotal)}</span>
              </div>
              <p className="mt-1.5 text-[11px] text-[var(--ink-3)]">支持微信、支付宝、国际银行卡及优惠码核销</p>
              <button
                type="button"
                onClick={() => {
                  closeDrawer();
                  router.push("/checkout");
                }}
                className="btn-primary mt-4 w-full"
              >
                去结算 ({count})
                <ArrowRight size={15} />
              </button>
            </div>
          </>
        )}
      </aside>
    </div>
  );
}
