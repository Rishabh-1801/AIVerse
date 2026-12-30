"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, KeyRound, Lock, Server, Shield, XCircle } from "lucide-react";
import { apiFetch, formatRelativeTime, formatUsd } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AIModel, Provider } from "@/lib/types";
import { Badge, PageHeader, ToastBanner } from "@/components/ui";

interface SystemStatus {
  database_backend: string;
  cache_backend: string;
  demo_mode_enabled: boolean;
  mlflow_configured: boolean;
  optional_ml_frameworks: Record<string, boolean>;
  organizations: number;
  projects: number;
  users: number;
}

interface UsageData {
  summary_by_provider: Array<{ provider: string; calls: number; input_tokens: number; output_tokens: number; cost_usd: number }>;
  entries: Array<{ id: string; provider_name: string; model_id: string; endpoint: string; input_tokens: number; output_tokens: number; latency_ms: number; estimated_cost_usd: number; execution_mode: string; is_demo: boolean; created_at: string }>;
}

interface AuditItem {
  id: string;
  user_email: string;
  action: string;
  resource_type: string;
  created_at: string;
}

export default function SettingsPage() {
  const { user } = useAuth();
  const [providers, setProviders] = useState<Provider[]>([]);
  const [models, setModels] = useState<AIModel[]>([]);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [usage, setUsage] = useState<UsageData | null>(null);
  const [audits, setAudits] = useState<AuditItem[]>([]);
  const [keyInputs, setKeyInputs] = useState<Record<string, string>>({});
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const load = async () => {
    const [p, m, s, u] = await Promise.all([
      apiFetch<Provider[]>("/models/providers"),
      apiFetch<AIModel[]>("/models"),
      apiFetch<SystemStatus>("/admin/system-status"),
      apiFetch<UsageData>("/admin/usage"),
    ]);
    setProviders(p);
    setModels(m);
    setStatus(s);
    setUsage(u);
    if (user && (user.role === "admin" || user.role === "researcher")) {
      apiFetch<AuditItem[]>("/admin/audit-logs").then(setAudits).catch(() => {});
    }
  };

  useEffect(() => {
    load().catch(() => {});
  }, [user]);

  const saveProviderKey = async (providerId: string) => {
    const key = keyInputs[providerId]?.trim();
    if (!key) return;
    try {
      await apiFetch(`/models/providers/${providerId}`, {
        method: "PATCH",
        body: JSON.stringify({ api_key: key }),
      });
      setKeyInputs((prev) => ({ ...prev, [providerId]: "" }));
      setToast({ type: "success", message: "Provider API key encrypted and saved." });
      window.dispatchEvent(new Event("aiverse:providers-updated"));
      load();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Sign in as Researcher or Admin to update API keys." });
    }
  };

  const probeProvider = async (providerId: string, name: string) => {
    try {
      const res = await apiFetch<{ ok: boolean; mode?: string; latency_ms?: number; error?: string }>(`/models/providers/${providerId}/probe`, {
        method: "POST",
      });
      if (res.ok) setToast({ type: "success", message: `${name} reachable (${res.mode} · ${res.latency_ms}ms).` });
      else setToast({ type: "error", message: `${name}: ${res.error}` });
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Sign in required to probe provider." });
    }
  };

  const updatePricing = async (m: AIModel, inputCost: number, outputCost: number) => {
    try {
      await apiFetch(`/models/${m.id}`, {
        method: "PATCH",
        body: JSON.stringify({ input_cost_per_1m: inputCost, output_cost_per_1m: outputCost }),
      });
      setToast({ type: "success", message: `Updated pricing for ${m.display_name}.` });
      load();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Sign in as Researcher/Admin to update pricing." });
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Providers, Pricing & Administration"
        description="Manage encrypted API keys, configurable token pricing, API expenditure ledger, optional ML frameworks, and RBAC audit logs."
        actions={
          !user && (
            <Link href="/login" className="btn-primary text-xs">
              <Lock className="h-3.5 w-3.5" /> Sign in for Admin Actions
            </Link>
          )
        }
      />

      {/* Provider Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {providers.map((p) => (
          <div key={p.id} className="panel p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-ink flex items-center gap-2">
                  <KeyRound className="h-4 w-4 text-accent-violet" /> {p.name}
                </h3>
                <div className="text-[11px] font-mono text-muted mt-0.5">
                  type: {p.provider_type} • {p.model_count} model(s)
                </div>
              </div>
              <Badge tone={p.availability === "live" ? "emerald" : p.availability === "demo_ready" ? "blue" : "amber"}>
                {p.availability.replace("_", " ").toUpperCase()}
              </Badge>
            </div>

            {p.provider_type !== "demo" && (
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="password"
                  value={keyInputs[p.id] || ""}
                  onChange={(e) => setKeyInputs((prev) => ({ ...prev, [p.id]: e.target.value }))}
                  placeholder={p.has_api_key ? `Configured: ${p.api_key_masked}` : "Paste API key (stored Fernet-encrypted)..."}
                  className="input-field text-xs font-mono"
                />
                <button onClick={() => saveProviderKey(p.id)} className="btn-primary text-xs shrink-0 w-full sm:w-auto">
                  Save
                </button>
              </div>
            )}

            <div className="flex items-center justify-between text-[11px] text-muted pt-1">
              <span>{p.env_key_configured ? "Detected via .env variable" : p.has_api_key ? "Stored encrypted in DB" : "No live key — using demo fallback"}</span>
              <button onClick={() => probeProvider(p.id, p.name)} className="text-accent-violet hover:underline">
                Test probe
              </button>
            </div>
          </div>
        ))}
      </div>

      {/* System Status & Optional ML Integrations */}
      {status && (
        <div className="panel p-5 space-y-4">
          <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
            <Server className="h-4 w-4 text-blue-400" /> Runtime &amp; Optional ML Framework Status
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
            <div className="rounded-lg bg-canvas border border-borderline p-3">
              <div className="text-muted font-sans text-[11px]">Database</div>
              <div className="text-ink font-semibold mt-0.5 uppercase">{status.database_backend}</div>
            </div>
            <div className="rounded-lg bg-canvas border border-borderline p-3">
              <div className="text-muted font-sans text-[11px]">Cache</div>
              <div className="text-ink font-semibold mt-0.5 uppercase">{status.cache_backend}</div>
            </div>
            <div className="rounded-lg bg-canvas border border-borderline p-3">
              <div className="text-muted font-sans text-[11px]">MLflow Tracking</div>
              <div className="text-ink font-semibold mt-0.5">{status.mlflow_configured ? "CONNECTED" : "OPTIONAL"}</div>
            </div>
            <div className="rounded-lg bg-canvas border border-borderline p-3">
              <div className="text-muted font-sans text-[11px]">Users / Orgs</div>
              <div className="text-ink font-semibold mt-0.5">{status.users} / {status.organizations}</div>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            {Object.entries(status.optional_ml_frameworks).map(([pkg, ok]) => (
              <Badge key={pkg} tone={ok ? "emerald" : "slate"} className="font-mono">
                {ok ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
                {pkg}
              </Badge>
            ))}
          </div>
        </div>
      )}

      {/* Configurable Pricing Table */}
      <div className="panel overflow-hidden">
        <div className="px-5 py-3.5 border-b border-borderline">
          <h2 className="text-sm font-semibold text-ink">Configurable Model Pricing ($ / 1M Tokens)</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-borderline text-[11px] text-muted bg-elevated/40">
                <th className="py-2.5 px-4">Model</th>
                <th className="py-2.5 px-3">Provider</th>
                <th className="py-2.5 px-3 text-right">Input / 1M</th>
                <th className="py-2.5 px-3 text-right">Output / 1M</th>
                <th className="py-2.5 px-4 text-right">Quick Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-borderline font-mono">
              {models.map((m) => (
                <tr key={m.id} className="hover:bg-elevated/30">
                  <td className="py-2.5 px-4 font-sans font-medium text-ink">{m.display_name}</td>
                  <td className="py-2.5 px-3 font-sans text-muted">{m.provider_name}</td>
                  <td className="py-2.5 px-3 text-right text-ink">${m.input_cost_per_1m.toFixed(2)}</td>
                  <td className="py-2.5 px-3 text-right text-ink">${m.output_cost_per_1m.toFixed(2)}</td>
                  <td className="py-2.5 px-4 text-right">
                    <button
                      onClick={() => {
                        const nextIn = prompt(`Input USD per 1M tokens for ${m.display_name}:`, String(m.input_cost_per_1m));
                        const nextOut = prompt(`Output USD per 1M tokens for ${m.display_name}:`, String(m.output_cost_per_1m));
                        if (nextIn !== null && nextOut !== null) updatePricing(m, parseFloat(nextIn) || 0, parseFloat(nextOut) || 0);
                      }}
                      className="text-accent-violet hover:underline font-sans"
                    >
                      Edit pricing
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* API Usage Summary */}
      {usage && (
        <div className="panel p-5 space-y-3">
          <h2 className="text-sm font-semibold text-ink">API Usage &amp; Expenditure Summary</h2>
          {usage.summary_by_provider.length === 0 ? (
            <div className="text-xs text-muted py-4">No live API calls recorded yet. Usage and cost ledger updates automatically after each provider call.</div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              {usage.summary_by_provider.map((s) => (
                <div key={s.provider} className="rounded-xl bg-canvas border border-borderline p-3.5 text-xs">
                  <div className="font-semibold text-ink">{s.provider}</div>
                  <div className="font-mono text-muted mt-1">{s.calls} calls • {(s.input_tokens + s.output_tokens).toLocaleString()} tokens</div>
                  <div className="font-mono text-emerald-400 font-semibold mt-1">{formatUsd(s.cost_usd, 5)}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* RBAC Audit Log */}
      <div className="panel p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-ink flex items-center gap-2">
            <Shield className="h-4 w-4 text-emerald-400" /> Audit Logs (RBAC Protected)
          </h2>
          {!user && <Badge tone="amber">Sign in as Researcher/Admin to view</Badge>}
        </div>
        {audits.length > 0 && (
          <div className="divide-y divide-borderline text-xs max-h-64 overflow-y-auto">
            {audits.map((a) => (
              <div key={a.id} className="py-2 flex items-center justify-between gap-4">
                <div className="flex items-center gap-2">
                  <Badge tone="slate" className="font-mono text-[10px]">{a.action}</Badge>
                  <span className="text-muted">{a.user_email}</span>
                </div>
                <span className="font-mono text-[11px] text-muted">{formatRelativeTime(a.created_at)}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      <ToastBanner toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
