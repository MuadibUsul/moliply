"use client";

import Link from "next/link";
import { RefreshCw, ShieldAlert } from "lucide-react";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="flex min-h-[70vh] items-center justify-center px-4">
      <div className="surface max-w-md p-7 text-center">
        <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl border border-rose-400/25 bg-rose-400/10 text-rose-300">
          <ShieldAlert size={22} />
        </span>
        <h2 className="mt-4 font-display text-lg font-bold text-white">页面加载遇到临时波动</h2>
        <p className="mt-2 text-xs leading-6 text-slate-400">
          {error?.message || "网络连接或服务端响应超时，请点击下方按钮重试。"}
        </p>
        <div className="mt-5 flex items-center justify-center gap-2.5">
          <button type="button" onClick={() => reset()} className="btn-primary py-2 text-xs">
            <RefreshCw size={13} />
            重新加载
          </button>
          <Link href="/" className="btn-secondary py-2 text-xs">
            返回首页
          </Link>
        </div>
      </div>
    </div>
  );
}
