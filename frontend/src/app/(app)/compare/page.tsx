"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, ArrowRight, Check, Download, Loader2, Plus, Sparkles, X } from "lucide-react";
import { apiDownload, apiFetch, formatRatioPct, formatUsd } from "@/lib/api";
import type { AIModel, ComparisonResult, Provider } from "@/lib/types";
import { Badge, ErrorState, ToastBanner } from "@/components/ui";
import { RadialGauge } from "@/components/RadialGauge";

interface CompareSession {
  id: string;
  prompt: string;
  is_demo: boolean;
  results: ComparisonResult[];
  created_at: string;
}

export default function ComparePage() {
  const [models, setModels] = useState<AIModel[]>([]);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [prompt, setPrompt] = useState("");
  const [referenceAnswer, setReferenceAnswer] = useState("");
  const [showRef, setShowRef] = useState(false);
  const [temperature, setTemperature] = useState(0.2);
  const [maxTokens, setMaxTokens] = useState(512);
  const [running, setRunning] = useState(false);
  const [session, setSession] = useState<CompareSession | null>(null);
  const [inspectResult, setInspectResult] = useState<ComparisonResult | null>(null);
  const [showAddModel, setShowAddModel] = useState(false);
  const [customProviderId, setCustomProviderId] = useState("");
  const [customModelId, setCustomModelId] = useState("");
  const [customDisplayName, setCustomDisplayName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const loadModels = async () => {
    const [mList, pList] = await Promise.all([apiFetch<AIModel[]>("/models"), apiFetch<Provider[]>("/models/providers")]);
    // Order live providers (Groq, Gemini, OpenRouter) first
    const ordered = [...mList].sort((a, b) => {
      const rank = (t: string) => (t === "groq" ? 0 : t === "gemini" ? 1 : t === "openrouter" ? 2 : 3);
      return rank(a.provider_type) - rank(b.provider_type);
    });
    setModels(ordered);
    setProviders(pList);
    if (pList.length && !customProviderId) setCustomProviderId(pList[0].id);
    if (ordered.length && selectedIds.length === 0) {
      const preferred = ordered.filter((m) => m.availability === "live");
      setSelectedIds((preferred.length ? preferred : ordered).slice(0, 3).map((m) => m.id));
    }
  };

  useEffect(() => {
    loadModels().catch((err) => setError(err instanceof Error ? err.message : "Failed to load models."));
  }, []);

  const toggleModel = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : prev.length < 6 ? [...prev, id] : prev));
  };

  const runComparison = async () => {
    if (!prompt.trim()) {
      setToast({ type: "error", message: "Enter a prompt before running comparison." });
      return;
    }
    if (selectedIds.length === 0) {
      setToast({ type: "error", message: "Select at least one model." });
      return;
    }
    setRunning(true);
    setError(null);
    try {
      const res = await apiFetch<CompareSession>("/compare", {
        method: "POST",
        body: JSON.stringify({
          prompt,
          reference_answer: referenceAnswer.trim() || null,
          model_ids: selectedIds,
          temperature,
          max_tokens: maxTokens,
          allow_demo_fallback: false,
        }),
      });
      setSession(res);
      const okCount = res.results.filter((r) => r.status === "success").length;
      setToast({
        type: okCount > 0 ? "success" : "error",
        message: okCount > 0 ? `Compared ${okCount} model(s) live.` : res.results[0]?.error || "API key missing.",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Comparison failed.";
      setError(msg);
      setToast({ type: "error", message: msg });
    } finally {
      setRunning(false);
    }
  };

  const addCustomModel = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/models", {
        method: "POST",
        body: JSON.stringify({
          provider_id: customProviderId,
          model_id: customModelId.trim(),
          display_name: customDisplayName.trim(),
        }),
      });
      setShowAddModel(false);
      setCustomModelId("");
      setCustomDisplayName("");
      setToast({ type: "success", message: "Custom model added." });
      loadModels();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Sign in as Researcher/Admin to add models." });
    }
  };

  const activeStep = session ? 3 : prompt.trim().length > 0 ? 2 : 1;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-ink">Model Comparison Lab</h1>
          <p className="text-sm text-muted mt-1">Compare multiple AI models side by side with the same real prompt.</p>
        </div>
        {session && (
          <div className="flex gap-2">
            <button
              onClick={() =>
                apiDownload(`/compare/${session.id}/export?fmt=csv`, `aiverse-compare-${session.id.slice(0, 8)}.csv`).catch((err) =>
                  setToast({ type: "error", message: err instanceof Error ? err.message : "CSV export failed." })
                )
              }
              className="btn-ghost text-xs"
            >
              <Download className="h-3.5 w-3.5" /> CSV
            </button>
            <button
              onClick={() =>
                apiDownload(`/compare/${session.id}/export?fmt=json`, `aiverse-compare-${session.id.slice(0, 8)}.json`).catch((err) =>
                  setToast({ type: "error", message: err instanceof Error ? err.message : "JSON export failed." })
                )
              }
              className="btn-primary text-xs py-2"
            >
              <Download className="h-3.5 w-3.5" /> Export Results
            </button>
          </div>
        )}
      </div>

      {/* Exact Photo-1 Step Indicator Bar */}
      <div className="panel px-3.5 sm:px-5 py-3 flex items-center justify-between gap-2 sm:gap-4 overflow-x-auto">
        {[
          { num: 1, label: "Select Models" },
          { num: 2, label: "Add Prompt" },
          { num: 3, label: "Compare Results" },
        ].map((step, idx) => (
          <React.Fragment key={step.num}>
            <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
              <span
                className={`h-6 w-6 sm:h-7 sm:w-7 rounded-full flex items-center justify-center text-[11px] sm:text-xs font-bold transition ${
                  activeStep >= step.num
                    ? "bg-gradient-to-r from-cyan-400 to-indigo-500 text-white shadow-glowCyan"
                    : "bg-elevated text-muted border border-borderline"
                }`}
              >
                {activeStep > step.num ? <Check className="h-3.5 w-3.5" /> : step.num}
              </span>
              <span className={`text-[11px] sm:text-xs font-semibold whitespace-nowrap ${activeStep >= step.num ? "text-ink" : "text-muted"}`}>
                {step.label}
              </span>
            </div>
            {idx < 2 && <div className="hidden sm:block flex-1 h-px bg-borderline mx-2" />}
          </React.Fragment>
        ))}
      </div>

      {error && <ErrorState message={error} />}

      {/* Exact Photo-1 Dual Input Panel + Glowing AI Chip Graphic */}
      <div className="panel p-5 sm:p-6 grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink">Choose Models</h2>
            <span className="text-[11px] font-mono text-muted">{selectedIds.length}/6 selected</span>
          </div>
          <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
            {models.map((m) => {
              const checked = selectedIds.includes(m.id);
              return (
                <label
                  key={m.id}
                  className={`flex items-center gap-3 p-2.5 rounded-xl border cursor-pointer transition ${
                    checked ? "bg-cyan-500/10 border-cyan-500/50" : "bg-canvas/70 border-borderline hover:bg-elevated/60"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleModel(m.id)}
                    className="h-4 w-4 rounded accent-cyan-400"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-semibold text-ink truncate">{m.display_name}</div>
                    <div className="text-[10.5px] text-muted">{m.provider_name}</div>
                  </div>
                  <Badge tone={m.availability === "live" ? "emerald" : "rose"} className="text-[9px]">
                    {m.availability === "live" ? "LIVE" : "KEY"}
                  </Badge>
                </label>
              );
            })}
          </div>
          <button type="button" onClick={() => setShowAddModel(true)} className="btn-ghost w-full text-xs py-2">
            <Plus className="h-3.5 w-3.5" /> Add Custom Model
          </button>
        </div>

        <div className="lg:col-span-6 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink">Your Prompt</h2>
            <button type="button" onClick={() => setShowRef(!showRef)} className="text-xs text-cyan-600 dark:text-cyan-300 hover:underline">
              {showRef ? "Hide Reference Answer" : "+ Ground-Truth Reference"}
            </button>
          </div>
          <textarea
            rows={5}
            maxLength={12000}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Explain the concept of Artificial General Intelligence in simple terms..."
            className="input-field resize-y text-sm leading-relaxed"
          />
          {showRef && (
            <textarea
              rows={2}
              value={referenceAnswer}
              onChange={(e) => setReferenceAnswer(e.target.value)}
              placeholder="Optional verified answer to compute exact ground-truth accuracy..."
              className="input-field text-xs"
            />
          )}
                <div className="text-[11px] font-mono text-muted flex flex-wrap items-center justify-between gap-2">
            <span>{prompt.length}/12000 chars</span>
            <div className="flex items-center gap-2.5 sm:gap-3">
              <label className="font-sans">Temp: <span className="font-mono text-ink">{temperature}</span></label>
              <input type="range" min={0} max={1.5} step={0.1} value={temperature} onChange={(e) => setTemperature(parseFloat(e.target.value))} className="w-20 accent-cyan-400" />
              <input type="number" min={64} max={4096} value={maxTokens} onChange={(e) => setMaxTokens(parseInt(e.target.value || "512", 10))} className="input-field w-20 py-1 px-2 text-xs font-mono" />
            </div>
          </div>
          <button onClick={runComparison} disabled={running} className="btn-mint w-full py-3">
            {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            <span>{running ? "Running Live Comparison..." : "Run Comparison"}</span>
            {!running && <ArrowRight className="h-4 w-4" />}
          </button>
        </div>

        <div className="hidden lg:flex lg:col-span-2 items-center justify-center h-full pt-8">
          <div className="h-32 w-32 rounded-3xl bg-gradient-to-br from-indigo-500/20 via-cyan-500/15 to-violet-500/20 border border-cyan-400/30 flex items-center justify-center shadow-glowCyan">
            <span className="text-3xl font-extrabold bg-gradient-to-br from-cyan-300 to-violet-300 bg-clip-text text-transparent">AI</span>
          </div>
        </div>
      </div>

      {/* Exact Photo-1 Comparison Results Cards with Radial Progress Rings */}
      <div className="space-y-4">
        <h2 className="text-base font-semibold text-ink">Comparison Results</h2>
        {!session ? (
          <div className="panel p-10 text-center space-y-2 border-dashed">
            <div className="text-sm font-semibold text-ink">No comparison run yet</div>
            <p className="text-xs text-muted">Select your models, enter a prompt, and click Run Comparison to inspect live latency, tokens, cost, and radial quality scores.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {session.results.map((r) => {
              const hasGT = r.metrics?.correctness !== null && r.metrics?.correctness !== undefined;
              const scorePct = hasGT
                ? r.metrics!.correctness! * 100
                : r.metrics?.semantic_similarity && r.metrics.semantic_similarity > 0
                ? r.metrics.semantic_similarity * 100
                : r.metrics?.completeness !== null && r.metrics?.completeness !== undefined
                ? r.metrics.completeness * 100
                : null;
              const ringLabel = hasGT
                ? "Accuracy"
                : r.metrics?.semantic_similarity && r.metrics.semantic_similarity > 0
                ? "Semantic"
                : "Complete";
              return (
                <div key={r.model_db_id} className="panel p-4 sm:p-5 flex flex-col justify-between gap-4 hover:border-cyan-400/50 transition min-w-0">
                  <div className="flex flex-col-reverse sm:flex-row items-start justify-between gap-3">
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-ink text-sm truncate">{r.display_name}</span>
                        <Badge tone={r.status === "error" ? "rose" : "emerald"}>
                          {r.status === "error" ? "ERROR" : "LIVE"}
                        </Badge>
                      </div>
                      <div className="text-[11px] text-muted">{r.provider_name}</div>

                      {r.status === "success" ? (
                        <div className="space-y-1 pt-2 text-xs font-mono text-muted">
                          <div>Response · <span className="text-ink font-semibold">{(r.latency_ms / 1000).toFixed(2)}s</span></div>
                          <div>Tokens · <span className="text-ink font-semibold">{r.total_tokens}</span></div>
                          <div>Cost · <span className="text-emerald-600 dark:text-emerald-400 font-semibold">{formatUsd(r.estimated_cost_usd, 5)}</span></div>
                        </div>
                      ) : (
                        <div className="mt-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-2.5 text-[11px] text-rose-500 dark:text-rose-300 flex items-start gap-1.5">
                          <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                          <div className="space-y-1">
                            <span>{r.error}</span>
                            {r.error?.includes("platform.openai.com") && (
                              <div>
                                <a href="https://platform.openai.com/settings/organization/billing/" target="_blank" rel="noreferrer" className="underline font-semibold hover:text-ink">
                                  Open OpenAI Billing →
                                </a>
                              </div>
                            )}
                          </div>
                        </div>
                      )}
                    </div>

                    {r.status === "success" && (
                      <RadialGauge
                        value={scorePct}
                        size={86}
                        strokeWidth={7}
                        label={ringLabel}
                        colorFrom="#22d3ee"
                        colorTo="#34d399"
                      />
                    )}
                  </div>

                  {r.status === "success" && (
                    <div className="space-y-2.5">
                      <p className="text-xs text-muted line-clamp-2 bg-canvas/70 border border-borderline/70 rounded-xl px-3 py-2 leading-relaxed">
                        {r.response_text}
                      </p>
                      <button onClick={() => setInspectResult(r)} className="btn-ghost w-full text-xs py-2">
                        View Response →
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Response Inspection Modal */}
      {inspectResult && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => setInspectResult(null)}>
          <div className="panel max-w-2xl w-full p-6 space-y-4 max-h-[85vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-base font-bold text-ink">{inspectResult.display_name}</h3>
                <p className="text-xs font-mono text-muted">{inspectResult.model_id}</p>
              </div>
              <button onClick={() => setInspectResult(null)} className="p-1.5 rounded-lg hover:bg-elevated text-muted">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="rounded-xl bg-canvas border border-borderline p-4 text-xs leading-relaxed whitespace-pre-wrap text-ink">
              {inspectResult.response_text}
            </div>
            {inspectResult.metrics && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs font-mono">
                <div className="rounded-lg bg-elevated p-2.5"><div className="text-[10px] text-muted font-sans">Accuracy</div>{formatRatioPct(inspectResult.metrics.correctness)}</div>
                <div className="rounded-lg bg-elevated p-2.5"><div className="text-[10px] text-muted font-sans">F1 Score</div>{formatRatioPct(inspectResult.metrics.f1_score)}</div>
                <div className="rounded-lg bg-elevated p-2.5"><div className="text-[10px] text-muted font-sans">Semantic</div>{formatRatioPct(inspectResult.metrics.semantic_similarity)}</div>
                <div className="rounded-lg bg-elevated p-2.5"><div className="text-[10px] text-muted font-sans">Safety</div>{formatRatioPct(inspectResult.metrics.safety_score)}</div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Add Custom Model Modal */}
      {showAddModel && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => setShowAddModel(false)}>
          <form onSubmit={addCustomModel} onClick={(e) => e.stopPropagation()} className="panel max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-ink">Add Custom Model</h3>
              <button type="button" onClick={() => setShowAddModel(false)} className="text-muted"><X className="h-4 w-4" /></button>
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">Provider</label>
              <select value={customProviderId} onChange={(e) => setCustomProviderId(e.target.value)} className="input-field">
                {providers.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">Model ID</label>
              <input required value={customModelId} onChange={(e) => setCustomModelId(e.target.value)} className="input-field font-mono" placeholder="e.g. gpt-4.1-mini" />
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">Display Name</label>
              <input required value={customDisplayName} onChange={(e) => setCustomDisplayName(e.target.value)} className="input-field" placeholder="e.g. GPT-4.1 mini" />
            </div>
            <button type="submit" className="btn-mint w-full">Save Model</button>
          </form>
        </div>
      )}

      <ToastBanner toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
