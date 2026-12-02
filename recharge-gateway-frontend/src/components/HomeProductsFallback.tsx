"use client";

import { useCallback, useEffect, useState } from "react";
import { ProductCard } from "@/components/ProductCard";
import { api } from "@/lib/api";
import type { Product, ProductsResponse } from "@/lib/types";

export function HomeProductsFallback() {
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    api<ProductsResponse>("/api/v1/store/products?sort=popular&page_size=5")
      .then((data) => setProducts(data.items))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (error) {
    return (
      <div className="surface flex flex-col items-center justify-center gap-3 px-6 py-16 text-center">
        <p className="text-sm text-[var(--ink-2)]">商品列表暂时没有加载出来：{error}</p>
        <button type="button" onClick={load} className="btn-soft">
          重新加载
        </button>
      </div>
    );
  }

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
      {loading
        ? Array.from({ length: 5 }).map((_, index) => (
            <div key={index} className="surface min-h-[230px] p-5">
              <div className="skeleton h-14 w-14" />
              <div className="skeleton mt-5 h-4 w-28" />
              <div className="skeleton mt-2 h-3 w-36" />
              <div className="skeleton mt-8 h-6 w-20" />
            </div>
          ))
        : products.map((product) => <ProductCard key={product.id} product={product} />)}
    </div>
  );
}
