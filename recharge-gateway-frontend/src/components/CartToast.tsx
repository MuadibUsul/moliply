"use client";

import { CheckCircle2 } from "lucide-react";
import { useCart } from "@/lib/cart";

export function CartToast() {
  const { notice } = useCart();
  if (!notice) return null;
  return (
    <div className="keep-light fixed bottom-6 right-6 z-[10020] flex items-center gap-2 rounded-full bg-[var(--accent)] px-5 py-3 text-[13px] font-medium text-[var(--accent-ink)] shadow-xl animate-fade-up">
      <CheckCircle2 size={16} />
      {notice}
    </div>
  );
}
