"use client";

import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  ArrowUpRight,
  ChevronDown,
  FileJson,
  KeyRound,
  MessageCircle,
  PackageCheck,
  ReceiptText,
  Search,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { CopyButton } from "@/components/CopyButton";
import { Modal } from "@/components/Modal";
import { BRAND } from "@/config/brand";
import { api } from "@/lib/api";
import type { BrandInfo } from "@/lib/types";

const ICONS = {
  receipt: ReceiptText,
  key: KeyRound,
  json: FileJson,
  alert: AlertCircle,
  package: PackageCheck,
  shield: ShieldCheck,
} as const;

export type HelpTopic = {
  id: string;
  number: string;
  title: string;
  desc: string;
  icon: keyof typeof ICONS;
  paragraphs: string[];
  faqs: { q: string; a: string }[];
};

export type HelpPolicy = {
  id: string;
  title: string;
  paragraphs: string[];
};

export function HelpCenterClient({
  topics,
  policies,
}: {
  topics: HelpTopic[];
  policies: HelpPolicy[];
}) {
  const [query, setQuery] = useState("");
  const [openTopic, setOpenTopic] = useState<string | null>("orders");
  const [openPolicy, setOpenPolicy] = useState<string | null>(null);
  const [contactOpen, setContactOpen] = useState(false);
  const [contactWechat, setContactWechat] = useState<string>(BRAND.contactWechat);
  const [supportHours, setSupportHours] = useState("每日 09:00–24:00");

  useEffect(() => {
    const syncHash = () => {
      const raw = window.location.hash.replace(/^#/, "");
      const hash = raw === "help-warranty" ? "warranty" : raw;
      if (hash === "terms" || hash === "privacy" || hash === "warranty") {
        setOpenPolicy(hash);
      } else if (hash === "contact") {
        setContactOpen(true);
      }
    };
    syncHash();
    window.addEventListener("hashchange", syncHash);
    return () => window.removeEventListener("hashchange", syncHash);
  }, []);

  useEffect(() => {
    api<BrandInfo>("/api/v1/brand")
      .then((data) => {
        if (data.support_wechat) setContactWechat(data.support_wechat);
        if (data.support_hours) setSupportHours(data.support_hours);
      })
      .catch(() => undefined);
  }, []);

  const filteredTopics = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    if (!keyword) return topics;
    return topics.filter((topic) => {
      const haystack = [
        topic.title,
        topic.desc,
        ...topic.paragraphs,
        ...topic.faqs.map((item) => `${item.q} ${item.a}`),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(keyword);
    });
  }, [query, topics]);

  function scrollToTopic(id: string) {
    setOpenTopic(id);
    window.setTimeout(() => {
      document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 50);
  }

  return (
    <div className="relative">
      <div className="container-page relative pb-16 pt-28">
        <div className="mx-auto max-w-2xl text-center">
          <p className="eyebrow justify-center">MOLIPLY SUPPORT CENTER</p>
          <h1 className="section-title mt-4 text-[var(--ink)]">
            有什么可以帮你？
          </h1>
          <p className="mt-4 text-sm text-[var(--ink-2)]">订单、交付、核销、售后 — 快速找到需要的答案。</p>
          <div className="relative mx-auto mt-7 max-w-xl">
            <Search size={17} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-500" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="搜索使用教程、订单问题或售后政策"
              className="field py-4 pl-12 pr-12"
              aria-label="搜索帮助内容"
            />
            <span className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 rounded border border-white/10 px-1.5 py-0.5 text-[9px] text-slate-600">
              ↵
            </span>
          </div>
          {query && (
            <p className="mt-3 text-[11px] text-slate-600">
              {filteredTopics.length > 0 ? `找到 ${filteredTopics.length} 个相关主题` : "没有找到相关主题，试试其他关键词"}
            </p>
          )}
        </div>

        <div className="mt-10 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {filteredTopics.map((topic) => {
            const Icon = ICONS[topic.icon];
            return (
              <button
                key={topic.id}
                type="button"
                onClick={() => scrollToTopic(topic.id)}
                className="surface surface-hover group p-5 text-left"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] text-slate-600">{topic.number}</span>
                  <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-brand-400/15 bg-brand-500/[0.07] text-brand-300">
                    <Icon size={16} />
                  </span>
                </div>
                <h2 className="mt-4 text-sm font-semibold text-slate-100">{topic.title}</h2>
                <p className="mt-2 text-[11px] leading-5 text-slate-500">{topic.desc}</p>
                <span className="mt-4 inline-flex items-center gap-1 text-[10px] text-slate-600 transition group-hover:text-brand-300">
                  查看指南
                  <ArrowRight size={11} />
                </span>
              </button>
            );
          })}
        </div>

        {filteredTopics.length === 0 && (
          <div className="mt-10 flex flex-col items-center rounded-2xl border border-white/[0.06] bg-white/[0.02] px-6 py-14 text-center">
            <Search size={24} className="text-slate-600" />
            <p className="mt-4 text-sm text-slate-400">没有找到匹配的内容</p>
            <p className="mt-1.5 text-xs text-slate-600">可以换个关键词，或直接联系在线客服。</p>
            <button type="button" onClick={() => setContactOpen(true)} className="btn-soft mt-5">联系客服</button>
          </div>
        )}

        <div className="mt-12 grid gap-5 lg:grid-cols-[1.55fr_0.85fr]">
          <div className="space-y-3">
            <h2 className="text-lg font-semibold text-slate-100">详细说明</h2>
            {filteredTopics.map((topic) => {
              const isOpen = openTopic === topic.id;
              return (
                <div key={topic.id} id={topic.id} className="scroll-mt-28 overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.02]">
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    onClick={() => setOpenTopic(isOpen ? null : topic.id)}
                    className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
                  >
                    <span className="flex items-center gap-3">
                      <span className="font-mono text-[10px] text-slate-600">{topic.number}</span>
                      <span className="text-sm font-medium text-slate-200">{topic.title}</span>
                    </span>
                    <ChevronDown
                      size={16}
                      className={`shrink-0 text-slate-500 transition ${isOpen ? "rotate-180" : ""}`}
                    />
                  </button>
                  <div className={isOpen ? "border-t border-white/[0.05] px-5 py-5" : "hidden"}>
                    <div className="space-y-3 text-[11px] leading-6 text-slate-500">
                      {topic.paragraphs.map((paragraph) => (
                        <p key={paragraph}>{paragraph}</p>
                      ))}
                    </div>
                    {topic.faqs.length > 0 && (
                      <div className="mt-5 space-y-2">
                        {topic.faqs.map((faq) => (
                          <div key={faq.q} className="rounded-xl border border-white/[0.05] bg-white/[0.02] p-3.5">
                            <h3 className="text-[11px] font-medium text-slate-300">{faq.q}</h3>
                            <p className="mt-1.5 text-[10px] leading-5 text-slate-500">{faq.a}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}

            <div className="pt-4">
              <h2 className="text-lg font-semibold text-slate-100">服务条款与政策</h2>
              <div className="mt-3 space-y-2">
                {policies.map((policy) => {
                  const isOpen = openPolicy === policy.id;
                  return (
                    <div
                      key={`${policy.id}-${policy.title}`}
                      id={policy.id === "warranty" ? "help-warranty" : policy.id}
                      className="scroll-mt-28 overflow-hidden rounded-xl border border-white/[0.06] bg-white/[0.015]"
                    >
                      <button
                        type="button"
                        aria-expanded={isOpen}
                        onClick={() => setOpenPolicy(isOpen ? null : policy.id)}
                        className="flex w-full items-center justify-between gap-4 px-4 py-3.5 text-left"
                      >
                        <span className="text-xs text-slate-300">{policy.title}</span>
                        <ChevronDown
                          size={14}
                          className={`text-slate-500 transition ${isOpen ? "rotate-180" : ""}`}
                        />
                      </button>
                      <div
                        className={
                          isOpen
                            ? "space-y-3 border-t border-white/[0.05] px-4 py-4 text-[10px] leading-5 text-slate-500"
                            : "hidden"
                        }
                      >
                        {policy.paragraphs.map((paragraph) => (
                          <p key={paragraph}>{paragraph}</p>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          <aside className="space-y-4">
            <div id="contact" className="tone-mint relative scroll-mt-28 overflow-hidden rounded-[26px] p-6">
              <MessageCircle size={26} className="relative text-[#0284C7]" />
              <h2 className="relative mt-4 font-display text-2xl font-semibold text-[#062338]">没有找到答案？</h2>
              <p className="relative mt-2 text-xs leading-6 text-[#062338]/75">
                联系 MOLIPLY 客服，我们将协助处理订单问题。客服在线时间：{supportHours}。
              </p>
              <button type="button" onClick={() => setContactOpen(true)} className="btn-primary relative mt-5 w-full">
                联系在线客服
                <ArrowUpRight size={14} />
              </button>
            </div>

            <div className="surface p-5">
              <p className="text-xs font-medium text-slate-300">常见入口</p>
              <div className="mt-3 grid gap-2 text-[11px]">
                <Link href="/orders" className="flex items-center justify-between text-slate-500 hover:text-brand-300">
                  我的订单 <ArrowRight size={12} />
                </Link>
                <Link href="/redeem" className="flex items-center justify-between text-slate-500 hover:text-brand-300">
                  自助充能中心 <ArrowRight size={12} />
                </Link>
                <Link href="/products" className="flex items-center justify-between text-slate-500 hover:text-brand-300">
                  浏览商品 <ArrowRight size={12} />
                </Link>
              </div>
            </div>

            <div className="rounded-2xl border border-white/[0.06] bg-white/[0.02] p-5">
              <p className="text-xs font-medium text-slate-300">我们不会索要</p>
              <ul className="mt-3 space-y-2 text-[10px] text-slate-500">
                <li>· 账号登录密码</li>
                <li>· 短信验证码或支付密码</li>
                <li>· 银行卡完整卡号与 CVV</li>
              </ul>
              <p className="mt-3 text-[10px] leading-5 text-slate-600">如遇索要以上信息的“客服”，请立即停止沟通并联系我们核实。</p>
            </div>
          </aside>
        </div>
      </div>

      <Modal open={contactOpen} onClose={() => setContactOpen(false)} title="联系 MOLIPLY 客服">
        <div className="space-y-4">
          <div className="rounded-xl border border-white/[0.07] bg-white/[0.025] p-4">
            <p className="text-[10px] uppercase tracking-[0.16em] text-slate-600">企业微信 / 客服微信</p>
            <div className="mt-2 flex items-center gap-3">
              <code className="flex-1 font-mono text-sm text-slate-200">{contactWechat}</code>
              <CopyButton value={contactWechat} label="复制" />
            </div>
          </div>
          <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-4 text-[11px] leading-6 text-slate-500">
            添加时请备注「订单咨询」，并准备好订单编号或 MOLI 激活码，方便客服快速定位。
            服务时间：{supportHours}；自助充能中心 24 小时可用。
          </div>
          <div className="flex justify-end">
            <button type="button" onClick={() => setContactOpen(false)} className="btn-secondary">知道了</button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
