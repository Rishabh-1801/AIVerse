"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Bell, LogOut, Menu, Moon, Search, Sun, User as UserIcon } from "lucide-react";
import { useTheme } from "@/lib/theme";
import { useAuth } from "@/lib/auth";
import { apiFetch, formatRelativeTime } from "@/lib/api";

const QUICK_ROUTES = [
  { label: "Dashboard", href: "/", kw: "home overview kpi metrics" },
  { label: "Model Comparison Lab", href: "/compare", kw: "compare gpt gemini llama side by side" },
  { label: "AI Evaluation Lab", href: "/evaluate", kw: "evaluate accuracy semantic faithfulness safety" },
  { label: "Research Experiments", href: "/experiments", kw: "experiments runs reproduce regression" },
  { label: "Hallucination Detector", href: "/hallucination", kw: "hallucination grounding claims" },
  { label: "RAG Evaluation Lab", href: "/rag", kw: "rag pdf chunk embedding retrieval mrr" },
  { label: "Benchmarks & Drift", href: "/benchmarks", kw: "leaderboard drift recommend chart" },
  { label: "Datasets & Prompts", href: "/library", kw: "dataset csv json prompt version" },
  { label: "Research Reports", href: "/reports", kw: "pdf report export download" },
  { label: "Settings & Providers", href: "/settings", kw: "api key openrouter gemini groq pricing audit" },
];

export function TopBar({ onMenuClick }: { onMenuClick: () => void }) {
  const router = useRouter();
  const { theme, toggleTheme } = useTheme();
  const { user, logout } = useAuth();
  const handleLogout = () => {
    logout();
    window.location.replace("/login");
  };
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [activities, setActivities] = useState<Array<{ id: string; action: string; resource_type: string; created_at: string }>>([]);

  const matches = query.trim()
    ? QUICK_ROUTES.filter((r) => `${r.label} ${r.kw}`.toLowerCase().includes(query.toLowerCase()))
    : [];

  const openNotifications = () => {
    const next = !notifOpen;
    setNotifOpen(next);
    if (next) {
      apiFetch<{ activities: typeof activities }>("/dashboard/overview")
        .then((res) => setActivities(res.activities.slice(0, 6)))
        .catch(() => {});
    }
  };

  return (
    <header
      className="h-14 sm:h-[68px] sticky top-0 z-30 backdrop-blur-xl border-b px-3 sm:px-6 lg:px-7 flex items-center justify-between gap-2 sm:gap-4 min-w-0"
      style={{ background: "rgb(var(--bg-canvas) / 0.55)", borderColor: "var(--glass-border)" }}
    >
      <div className="flex items-center gap-2 sm:gap-3 flex-1 min-w-0 max-w-md relative">
        <button
          onClick={onMenuClick}
          className="lg:hidden p-2 rounded-xl border border-borderline bg-surface text-muted hover:text-ink shrink-0"
          aria-label="Open navigation"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="relative flex-1 min-w-0">
          <Search className="h-3.5 w-3.5 sm:h-4 sm:w-4 text-muted absolute left-3 sm:left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            value={query}
            onFocus={() => setSearchOpen(true)}
            onBlur={() => setTimeout(() => setSearchOpen(false), 160)}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search anything..."
            className="w-full min-w-0 rounded-xl bg-surface/60 border border-borderline/70 pl-9 sm:pl-10 pr-3 sm:pr-4 py-1.5 sm:py-2 text-xs sm:text-sm text-ink placeholder:text-muted/80 focus:outline-none focus:ring-2 focus:ring-indigo-400/40 focus:border-indigo-400/60 transition backdrop-blur-md"
          />
          {searchOpen && matches.length > 0 && (
            <div className="absolute top-12 left-0 right-0 rounded-2xl bg-surface border border-borderline shadow-card p-1.5 z-50">
              {matches.map((m) => (
                <button
                  key={m.href}
                  type="button"
                  onMouseDown={() => {
                    router.push(m.href);
                    setQuery("");
                    setSearchOpen(false);
                  }}
                  className="w-full text-left px-3 py-2 rounded-xl text-xs font-medium text-ink hover:bg-elevated flex items-center justify-between"
                >
                  <span>{m.label}</span>
                  <span className="text-[10px] font-mono text-muted">{m.href}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
        {/* Crisp Dark / White Theme Switch Pill */}
        <button
          onClick={toggleTheme}
          className="inline-flex items-center gap-1.5 rounded-full border border-borderline bg-surface hover:bg-elevated p-2 sm:px-3 sm:py-1.5 text-xs font-medium text-ink transition"
          title={`Switch to ${theme === "dark" ? "White (Light)" : "Dark"} theme`}
        >
          {theme === "dark" ? (
            <>
              <Sun className="h-3.5 w-3.5 text-amber-400" />
              <span className="hidden sm:inline">Light</span>
            </>
          ) : (
            <>
              <Moon className="h-3.5 w-3.5 text-indigo-500" />
              <span className="hidden sm:inline">Dark</span>
            </>
          )}
        </button>

        {/* Notifications Bell (real audit log events) */}
        <div className="relative">
          <button
            onClick={openNotifications}
            className="p-2 rounded-full border border-borderline bg-surface hover:bg-elevated text-muted hover:text-ink transition relative"
            aria-label="Recent notifications"
          >
            <Bell className="h-4 w-4" />
            <span className="absolute top-1.5 right-1.5 h-1.5 w-1.5 rounded-full bg-cyan-400" />
          </button>
          {notifOpen && (
            <div className="absolute right-0 top-12 w-72 rounded-2xl bg-surface border border-borderline shadow-card p-3 z-50">
              <div className="text-xs font-semibold text-ink mb-2">Recent Activity</div>
              {activities.length === 0 ? (
                <div className="text-[11px] text-muted py-3 text-center">No recent events yet.</div>
              ) : (
                <div className="space-y-2 max-h-60 overflow-y-auto">
                  {activities.map((a) => (
                    <div key={a.id} className="rounded-xl bg-elevated/60 px-2.5 py-2 text-[11px]">
                      <div className="font-mono text-ink font-medium">{a.action}</div>
                      <div className="text-muted flex justify-between mt-0.5">
                        <span>{a.resource_type}</span>
                        <span>{formatRelativeTime(a.created_at)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {user ? (
          <div className="flex items-center gap-2 pl-2 border-l border-borderline">
            <div className="h-8 w-8 rounded-full bg-gradient-to-br from-cyan-400 to-indigo-500 text-white text-xs font-semibold flex items-center justify-center">
              {user.full_name.slice(0, 1).toUpperCase()}
            </div>
            <button
              onClick={handleLogout}
              className="p-2 rounded-full border border-borderline bg-surface hover:bg-elevated text-muted hover:text-rose-400 transition"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        ) : (
          <Link href="/login" className="btn-primary text-xs py-1.5 px-3.5 rounded-full">
            <UserIcon className="h-3.5 w-3.5" />
            Sign in
          </Link>
        )}
      </div>
    </header>
  );
}
