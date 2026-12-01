"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type AuthProviders = {
  google: boolean;
  github: boolean;
  email_register?: boolean;
};

type Props = {
  nextPath?: string;
  compact?: boolean;
};

export function OAuthButtons({ nextPath = "/orders", compact = false }: Props) {
  const [providers, setProviders] = useState<AuthProviders | null>(null);

  useEffect(() => {
    let active = true;
    api<AuthProviders>("/api/v1/auth/providers")
      .then((res) => {
        if (active) setProviders(res);
      })
      .catch(() => {
        if (active) setProviders({ google: false, github: false });
      });
    return () => {
      active = false;
    };
  }, []);

  if (!providers || (!providers.google && !providers.github)) {
    return null;
  }

  const encodedNext = encodeURIComponent(nextPath);

  return (
    <div className={compact ? "space-y-2" : "space-y-3"}>
      <div className="relative flex items-center justify-center">
        <div className="h-px flex-1 bg-white/[0.08]" />
        <span className="px-3 text-[11px] text-slate-500">或使用快捷登录</span>
        <div className="h-px flex-1 bg-white/[0.08]" />
      </div>
      <div className={`grid gap-2.5 ${providers.google && providers.github ? "sm:grid-cols-2" : "grid-cols-1"}`}>
        {providers.google && (
          <a
            href={`/api/v1/auth/oauth/google/start?next=${encodedNext}`}
            className="flex items-center justify-center gap-2 rounded-xl border border-white/[0.1] bg-white/[0.04] px-4 py-2.5 text-xs font-medium text-slate-100 transition hover:border-white/20 hover:bg-white/[0.08]"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true">
              <path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z" />
              <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z" />
              <path fill="#FBBC05" d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z" />
              <path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z" />
            </svg>
            使用 Google 登录
          </a>
        )}
        {providers.github && (
          <a
            href={`/api/v1/auth/oauth/github/start?next=${encodedNext}`}
            className="flex items-center justify-center gap-2 rounded-xl border border-white/[0.1] bg-white/[0.04] px-4 py-2.5 text-xs font-medium text-slate-100 transition hover:border-white/20 hover:bg-white/[0.08]"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.58.11.79-.25.79-.56 0-.28-.01-1.02-.02-2-3.2.7-3.88-1.54-3.88-1.54-.52-1.33-1.28-1.69-1.28-1.69-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.76 2.7 1.25 3.36.96.1-.75.4-1.25.73-1.54-2.55-.29-5.24-1.28-5.24-5.69 0-1.26.45-2.29 1.19-3.09-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.18 1.18a11.05 11.05 0 0 1 5.79 0c2.21-1.49 3.18-1.18 3.18-1.18.63 1.59.23 2.76.11 3.05.74.8 1.19 1.83 1.19 3.09 0 4.42-2.69 5.39-5.25 5.68.41.36.78 1.06.78 2.14 0 1.55-.01 2.79-.01 3.17 0 .31.21.68.8.56A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z" />
            </svg>
            使用 GitHub 登录
          </a>
        )}
      </div>
    </div>
  );
}
