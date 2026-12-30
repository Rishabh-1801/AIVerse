"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, Info, Loader2 } from "lucide-react";

export function Badge({
  children,
  tone = "slate",
  className = "",
}: {
  children: React.ReactNode;
  tone?: "violet" | "blue" | "emerald" | "amber" | "rose" | "slate";
  className?: string;
}) {
  const styles: Record<string, string> = {
    violet: "bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 border-indigo-500/30",
    blue: "bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-500/30",
    emerald: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
    amber: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30",
    rose: "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30",
    slate: "bg-elevated text-muted border-borderline",
  };
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap ${styles[tone]} ${className}`}>
      {children}
    </span>
  );
}

export function DemoBanner({ compact = false }: { compact?: boolean }) {
  return (
    <div
      className={`flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 text-amber-300 ${
        compact ? "px-3 py-2 text-xs" : "px-4 py-2.5 text-xs"
      }`}
    >
      <Info className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
      <p className="leading-relaxed">
        <span className="font-semibold text-amber-200">Local Demo Mode Active:</span>{" "}
        Records tagged <span className="font-mono font-semibold text-amber-200">DEMO</span> are deterministic local fixtures.
        Configure live provider keys in <span className="font-medium underline">Settings → Providers</span> to run real Gemini, OpenAI, or Hugging Face inference.
      </p>
    </div>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">{title}</h1>
        <p className="text-sm text-muted mt-1">{description}</p>
      </div>
      {actions && <div className="flex items-center gap-2.5 flex-wrap">{actions}</div>}
    </div>
  );
}

export function LoadingState({ label = "Loading research data..." }: { label?: string }) {
  return (
    <div className="panel p-12 flex flex-col items-center justify-center gap-3 text-muted">
      <Loader2 className="h-6 w-6 animate-spin text-accent-violet" />
      <p className="text-sm">{label}</p>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="panel border-rose-500/30 bg-rose-500/5 p-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
      <div className="flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-rose-400 shrink-0 mt-0.5" />
        <div>
          <p className="text-sm font-medium text-ink">Unable to load data</p>
          <p className="text-xs text-muted mt-1">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button onClick={onRetry} className="btn-ghost text-xs">
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="panel p-10 text-center flex flex-col items-center justify-center gap-3">
      <div className="h-11 w-11 rounded-xl bg-elevated border border-borderline flex items-center justify-center text-muted">
        {icon}
      </div>
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      <p className="text-xs text-muted max-w-sm">{description}</p>
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ToastBanner({
  toast,
  onClose,
}: {
  toast: { type: "success" | "error"; message: string } | null;
  onClose: () => void;
}) {
  if (!toast) return null;
  return (
    <div
      className={`fixed bottom-5 right-5 z-50 flex items-center gap-2.5 rounded-xl border px-4 py-3 text-sm shadow-2xl ${
        toast.type === "success"
          ? "bg-surface border-emerald-500/40 text-emerald-300"
          : "bg-surface border-rose-500/40 text-rose-300"
      }`}
    >
      {toast.type === "success" ? <CheckCircle2 className="h-4 w-4 text-emerald-400" /> : <AlertTriangle className="h-4 w-4 text-rose-400" />}
      <span>{toast.message}</span>
      <button onClick={onClose} className="ml-2 text-xs text-muted hover:text-ink">
        Dismiss
      </button>
    </div>
  );
}
