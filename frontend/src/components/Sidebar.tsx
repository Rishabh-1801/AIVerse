"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  Database,
  FileText,
  FlaskConical,
  GitCompare,
  KeyRound,
  LayoutDashboard,
  Settings,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import { BrandLogo } from "./BrandLogo";
import { useAuth } from "@/lib/auth";
import { apiFetch } from "@/lib/api";
import type { Provider } from "@/lib/types";

const OVERVIEW_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/compare", label: "Model Comparison", icon: GitCompare },
  { href: "/evaluate", label: "Evaluation Lab", icon: Sparkles },
  { href: "/experiments", label: "Experiments", icon: FlaskConical },
];

const WORKSPACE_ITEMS = [
  { href: "/hallucination", label: "Hallucination Lab", icon: ShieldAlert },
  { href: "/rag", label: "RAG Evaluation", icon: BookOpen },
  { href: "/benchmarks", label: "Benchmarks", icon: BarChart3 },
  { href: "/library", label: "Datasets & Prompts", icon: Database },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  const pathname = usePathname();
  const { user } = useAuth();
  const [liveCount, setLiveCount] = useState<number>(0);
  const [totalProviders, setTotalProviders] = useState<number>(3);

  useEffect(() => {
    const refresh = () => {
      apiFetch<Provider[]>("/models/providers")
        .then((list) => {
          const real = list.filter((p) => p.provider_type !== "demo");
          setTotalProviders(real.length || 3);
          setLiveCount(real.filter((p) => p.availability === "live").length);
        })
        .catch(() => {});
    };
    refresh();
    window.addEventListener("aiverse:providers-updated", refresh);
    return () => window.removeEventListener("aiverse:providers-updated", refresh);
  }, [pathname]);

  const initials = user?.full_name
    ? user.full_name
        .split(" ")
        .map((n) => n[0])
        .join("")
        .slice(0, 2)
        .toUpperCase()
    : "AI";

  const renderNavItem = (item: (typeof OVERVIEW_ITEMS)[number]) => {
    const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
    const Icon = item.icon;
    return (
      <Link
        key={item.href}
        href={item.href}
        onClick={onClose}
        className={`group flex items-center gap-2.5 px-3 py-2 rounded-xl text-[13px] font-medium transition-all ${
          active
            ? "bg-gradient-to-r from-indigo-500/24 via-violet-500/18 to-fuchsia-500/10 text-ink border border-indigo-400/35 shadow-[inset_0_1px_0_rgba(255,255,255,0.14),0_6px_18px_rgba(79,70,229,0.18)]"
            : "text-muted hover:text-ink hover:bg-white/5 border border-transparent"
        }`}
      >
        <Icon
          className={`h-[16px] w-[16px] shrink-0 transition ${
            active ? "text-indigo-500 dark:text-indigo-300" : "text-muted group-hover:text-ink"
          }`}
        />
        <span className="truncate">{item.label}</span>
        {active && (
          <span className="ml-auto h-1.5 w-1.5 rounded-full bg-indigo-400 shadow-[0_0_8px_#818cf8]" />
        )}
      </Link>
    );
  };

  const content = (
    <aside
      className="flex flex-col h-full w-[264px] max-w-[85vw] lg:w-[248px] border-r shrink-0"
      style={{
        background: "var(--glass-sidebar)",
        borderColor: "var(--glass-border)",
        backdropFilter: "blur(24px)",
        WebkitBackdropFilter: "blur(24px)",
      }}
    >
      <div className="h-14 sm:h-16 px-4 sm:px-5 flex items-center justify-between border-b border-borderline/40 shrink-0">
        <Link href="/" onClick={onClose}>
          <BrandLogo />
        </Link>
        <button
          type="button"
          onClick={onClose}
          className="lg:hidden p-1.5 rounded-lg border border-borderline bg-surface text-muted hover:text-ink"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-3 space-y-4">
        <div className="space-y-0.5">
          <div className="px-3 pb-1 text-[10px] font-semibold tracking-[0.12em] text-muted/75 uppercase">
            Overview
          </div>
          {OVERVIEW_ITEMS.map(renderNavItem)}
        </div>
        <div className="space-y-0.5">
          <div className="px-3 pb-1 text-[10px] font-semibold tracking-[0.12em] text-muted/75 uppercase">
            Workspace
          </div>
          {WORKSPACE_ITEMS.map(renderNavItem)}
        </div>
      </nav>

      {/* Bottom Live Provider Status Card */}
      <div className="p-3 space-y-2 border-t border-borderline/40 shrink-0">
        <div className="rounded-xl p-3 bg-gradient-to-br from-indigo-500/18 via-violet-500/10 to-fuchsia-500/12 border border-indigo-400/25 shadow-[inset_0_1px_0_rgba(255,255,255,0.1)]">
          <div className="flex items-center gap-2 text-xs font-semibold text-ink">
            <KeyRound className="h-3.5 w-3.5 text-emerald-500 dark:text-emerald-300" />
            <span>{liveCount > 0 ? "Live Providers Active" : "Connect Live API"}</span>
          </div>
          <p className="text-[11px] text-muted mt-0.5 leading-snug">
            {liveCount > 0
              ? `${liveCount} of ${totalProviders} LLM providers connected.`
              : `0/${totalProviders} API keys set. Add keys for real inference.`}
          </p>
          <Link href="/settings" onClick={onClose} className="btn-primary w-full mt-2 py-1.5 text-xs rounded-lg">
            <span>{liveCount > 0 ? "Manage Keys" : "Configure Keys"}</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <Link
          href={user ? "/settings" : "/login"}
          onClick={onClose}
          className="flex items-center gap-3 px-2 py-1.5 rounded-xl hover:bg-white/5 transition"
        >
          <div className="h-9 w-9 rounded-full bg-gradient-to-br from-indigo-500 via-violet-500 to-fuchsia-500 text-white font-semibold text-xs flex items-center justify-center shrink-0 shadow-[0_0_14px_rgba(139,92,246,0.35)]">
            {initials}
          </div>
          <div className="min-w-0 leading-tight">
            <div className="text-[13px] font-semibold text-ink truncate">{user ? user.full_name : "Guest Researcher"}</div>
            <div className="text-[11px] text-muted capitalize truncate">{user ? user.role : "Sign in for Admin"}</div>
          </div>
        </Link>
      </div>
    </aside>
  );

  return (
    <>
      <div className="hidden lg:flex h-screen sticky top-0">{content}</div>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div className="fixed inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
          <div className="relative z-50 h-full">{content}</div>
        </div>
      )}
    </>
  );
}
