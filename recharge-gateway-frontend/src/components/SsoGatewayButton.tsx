"use client";

import { ArrowUpRight, Loader2 } from "lucide-react";
import { useState } from "react";
import { api, getUserToken } from "@/lib/api";

export function SsoGatewayButton({
  label = "免密进入 moliply.com 控制台",
  nextPath = "/workspace",
  className = "menu-pill px-3 py-1.5 text-xs",
}: {
  label?: string;
  nextPath?: string;
  className?: string;
}) {
  const [loading, setLoading] = useState(false);

  async function jump() {
    if (!getUserToken()) {
      window.open(`https://moliply.com${nextPath}`, "_blank", "noopener,noreferrer");
      return;
    }
    setLoading(true);
    try {
      const res = await api<{ url: string }>("/api/v1/auth/sso-gateway", {
        method: "POST",
        body: { next_path: nextPath },
      });
      window.open(res.url || `https://moliply.com${nextPath}`, "_blank", "noopener,noreferrer");
    } catch {
      window.open(`https://moliply.com${nextPath}`, "_blank", "noopener,noreferrer");
    } finally {
      setLoading(false);
    }
  }

  return (
    <button
      type="button"
      onClick={() => void jump()}
      disabled={loading}
      className={className}
    >
      <span>{loading ? "正在签发登录凭证…" : label}</span>
      {loading ? <Loader2 size={12} className="animate-spin" /> : <ArrowUpRight size={12} />}
    </button>
  );
}
