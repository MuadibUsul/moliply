"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";

export function CopyButton({
  value,
  label = "复制",
  compact = false,
  className = "",
}: {
  value: string;
  label?: string;
  compact?: boolean;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(value);
      } else {
        const area = document.createElement("textarea");
        area.value = value;
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.appendChild(area);
        area.select();
        document.execCommand("copy");
        document.body.removeChild(area);
      }
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <button
      type="button"
      onClick={copy}
      className={`menu-pill ${compact ? "h-8 w-8 px-0" : "px-3.5 py-1.5 text-xs"} ${className}`}
      aria-label={copied ? "已复制" : label}
    >
      {copied ? <Check size={13} /> : <Copy size={13} />}
      {!compact && <span>{copied ? "已复制" : label}</span>}
    </button>
  );
}
