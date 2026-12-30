"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { FlaskConical, Loader2, Play, Plus, RefreshCw, X } from "lucide-react";
import { apiFetch, formatRatioPct, formatUsd } from "@/lib/api";
import type { AIModel, Experiment, ExperimentRun } from "@/lib/types";
import { Badge, ErrorState, LoadingState, ToastBanner } from "@/components/ui";

interface DatasetSummary { id: string; name: string; latest_version: string | null; latest_item_count: number; }
interface PromptSummary { id: string; name: string; versions: Array<{ id: string; version: string }>; }
interface RunResultDetail {
  id: string;
  item_index: number;
  prompt: string;
  model_response: string;
  correctness: number | null;
  f1_score: number | null;
  faithfulness: number | null;
  safety_score: number | null;
  latency_ms: number | null;
}

function ExperimentsContent() {
  const searchParams = useSearchParams();
  const initialRunId = searchParams.get("run");

  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [models, setModels] = useState<AIModel[]>([]);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [prompts, setPrompts] = useState<PromptSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [activeExp, setActiveExp] = useState<Experiment | null>(null);
  const [runModelIds, setRunModelIds] = useState<string[]>([]);
  const [versionTag, setVersionTag] = useState("v1.0");
  const [running, setRunning] = useState(false);
  const [runDetail, setRunDetail] = useState<{ run: ExperimentRun; results: RunResultDetail[] } | null>(null);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const [name, setName] = useState("");
  const [objective, setObjective] = useState("");
  const [expType, setExpType] = useState("eval");
  const [benchmarkName, setBenchmarkName] = useState("Custom-Suite");
  const [datasetId, setDatasetId] = useState("");
  const [promptVersionId, setPromptVersionId] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [exps, mods, ds, pr] = await Promise.all([
        apiFetch<Experiment[]>("/experiments"),
        apiFetch<AIModel[]>("/models"),
        apiFetch<DatasetSummary[]>("/datasets"),
        apiFetch<PromptSummary[]>("/prompts"),
      ]);
      setExperiments(exps);
      setModels(mods);
      setDatasets(ds);
      setPrompts(pr);
      if (mods.length && runModelIds.length === 0) setRunModelIds(mods.slice(0, 2).map((m) => m.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load experiments.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const inspectRun = async (runId: string) => {
    try {
      const res = await apiFetch<{ run: ExperimentRun; results: RunResultDetail[] }>(`/experiments/runs/${runId}/results`);
      setRunDetail(res);
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Failed to inspect run." });
    }
  };

  useEffect(() => {
    if (initialRunId) inspectRun(initialRunId);
  }, [initialRunId]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const created = await apiFetch<Experiment>("/experiments", {
        method: "POST",
        body: JSON.stringify({
          name,
          objective,
          experiment_type: expType,
          benchmark_name: benchmarkName,
          dataset_id: datasetId || null,
          prompt_version_id: promptVersionId || null,
        }),
      });
      setShowCreate(false);
      setName("");
      setObjective("");
      setToast({ type: "success", message: `Created "${created.name}".` });
      await loadAll();
      setActiveExp(created);
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Create failed." });
    }
  };

  const handleRun = async () => {
    if (!activeExp || runModelIds.length === 0) return;
    setRunning(true);
    try {
      const res = await apiFetch<{ runs: ExperimentRun[]; errors: Array<{ error: string }> }>(
        `/experiments/${activeExp.id}/run`,
        {
          method: "POST",
          body: JSON.stringify({ model_ids: runModelIds, version_tag: versionTag, allow_demo_fallback: false }),
        }
      );
      setToast({
        type: res.errors.length && res.runs.length === 0 ? "error" : "success",
        message: res.errors.length && res.runs.length === 0 ? res.errors[0].error : `Completed ${res.runs.length} run(s).`,
      });
      await loadAll();
      if (res.runs[0]) inspectRun(res.runs[0].id);
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Run failed." });
    } finally {
      setRunning(false);
    }
  };

  const handleReproduce = async (runId: string) => {
    try {
      const res = await apiFetch<{ new_repro_hash: string; run: ExperimentRun }>(`/experiments/runs/${runId}/reproduce?allow_demo_fallback=false`, { method: "POST" });
      setToast({ type: "success", message: `Reproduced run (${res.new_repro_hash}).` });
      loadAll();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Reproduce failed." });
    }
  };

  return (
    <div className="space-y-6">
      {/* Exact Photo-1 Header with Mint "+ New Experiment" Button */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-ink">Research Experiment Manager</h1>
          <p className="text-sm text-muted mt-1">Create, run and track your reproducible AI research experiments.</p>
        </div>
        <button onClick={() => setShowCreate(true)} className="btn-mint w-full sm:w-auto">
          <Plus className="h-4 w-4" /> New Experiment
        </button>
      </div>

      {error && <ErrorState message={error} onRetry={loadAll} />}

      {/* Exact Photo-1 Clean Experiment Table */}
      {loading ? (
        <LoadingState />
      ) : experiments.length === 0 ? (
        <div className="panel p-12 text-center space-y-3 border-dashed">
          <FlaskConical className="h-8 w-8 text-cyan-500 mx-auto" />
          <div className="text-sm font-semibold text-ink">No experiments created yet</div>
          <p className="text-xs text-muted max-w-sm mx-auto">Click &ldquo;+ New Experiment&rdquo; to launch a real benchmark suite against your configured models and datasets.</p>
          <button onClick={() => setShowCreate(true)} className="btn-mint text-xs py-2">
            <Plus className="h-3.5 w-3.5" /> Create First Experiment
          </button>
        </div>
      ) : (
        <div className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left border-collapse text-sm">
              <thead>
                <tr className="border-b border-borderline text-xs text-muted bg-elevated/40">
                  <th className="py-3.5 px-5 font-medium">Experiment</th>
                  <th className="py-3.5 px-4 font-medium">Model(s)</th>
                  <th className="py-3.5 px-4 font-medium">Dataset</th>
                  <th className="py-3.5 px-4 font-medium">Status</th>
                  <th className="py-3.5 px-4 font-medium text-right">Results</th>
                  <th className="py-3.5 px-5 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderline text-xs">
                {experiments.map((exp) => {
                  const lr = exp.latest_run;
                  const statusTone = lr?.status === "completed" ? "emerald" : lr?.status === "running" ? "blue" : lr?.status === "failed" ? "rose" : "slate";
                  return (
                    <tr key={exp.id} className="hover:bg-elevated/35 transition">
                      <td className="py-4 px-5">
                        <div className="font-semibold text-ink text-[13px]">{exp.name}</div>
                        <div className="text-[11px] text-muted">{exp.benchmark_name} • {exp.runs_count} run(s)</div>
                      </td>
                      <td className="py-4 px-4 text-muted font-mono text-[11px]">
                        {exp.runs.length ? [...new Set(exp.runs.slice(0, 2).map((r) => r.model_name))].join(", ") : "—"}
                      </td>
                      <td className="py-4 px-4 text-muted">{exp.dataset_name || "Default"}</td>
                      <td className="py-4 px-4">
                        <Badge tone={statusTone}>{lr ? lr.status.charAt(0).toUpperCase() + lr.status.slice(1) : "Ready"}</Badge>
                      </td>
                      <td className="py-4 px-4 text-right font-mono font-semibold text-ink">
                        {lr?.accuracy !== null && lr?.accuracy !== undefined ? formatRatioPct(lr.accuracy) : "—"}
                      </td>
                      <td className="py-4 px-5 text-right">
                        <button
                          onClick={() => setActiveExp(exp)}
                          className="px-3.5 py-1.5 rounded-lg bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 border border-indigo-500/30 hover:bg-indigo-500/25 font-medium transition"
                        >
                          View
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Selected Experiment Run Launcher & History */}
      {activeExp && (
        <div className="panel p-4 sm:p-6 space-y-5 border-cyan-400/40">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-ink">{activeExp.name}</h2>
              <p className="text-xs text-muted mt-0.5">{activeExp.objective || activeExp.benchmark_name}</p>
            </div>
            <button onClick={() => setActiveExp(null)} className="p-1.5 rounded-lg hover:bg-elevated text-muted"><X className="h-4 w-4" /></button>
          </div>

          <div className="rounded-2xl bg-canvas border border-borderline p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-ink">Run Experiment Live</span>
              <input value={versionTag} onChange={(e) => setVersionTag(e.target.value)} className="input-field w-28 py-1 text-xs font-mono" />
            </div>
            <div className="flex flex-wrap gap-2">
              {models.map((m) => (
                <button
                  key={m.id}
                  onClick={() => setRunModelIds((p) => (p.includes(m.id) ? p.filter((x) => x !== m.id) : [...p, m.id]))}
                  className={`px-3 py-1.5 rounded-xl border text-xs transition ${runModelIds.includes(m.id) ? "bg-cyan-500/15 border-cyan-400 text-ink" : "bg-surface border-borderline text-muted"}`}
                >
                  {m.display_name}
                </button>
              ))}
            </div>
            <button onClick={handleRun} disabled={running || runModelIds.length === 0} className="btn-mint text-xs py-2">
              {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
              {running ? "Executing..." : `Run on ${runModelIds.length} Model(s)`}
            </button>
          </div>

          {activeExp.runs.length > 0 && (
            <div className="overflow-x-auto rounded-xl border border-borderline">
              <table className="w-full text-xs text-left font-mono">
                <thead>
                  <tr className="bg-elevated/40 text-muted font-sans text-[11px] border-b border-borderline">
                    <th className="py-2.5 px-4">Run</th>
                    <th className="py-2.5 px-3 text-right">Accuracy</th>
                    <th className="py-2.5 px-3 text-right">Latency</th>
                    <th className="py-2.5 px-3 text-right">Cost</th>
                    <th className="py-2.5 px-3">Hash</th>
                    <th className="py-2.5 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-borderline">
                  {activeExp.runs.map((r) => (
                    <tr key={r.id}>
                      <td className="py-2.5 px-4 font-sans text-ink font-medium">{r.model_name} ({r.version_tag})</td>
                      <td className="py-2.5 px-3 text-right">{formatRatioPct(r.accuracy)}</td>
                      <td className="py-2.5 px-3 text-right text-muted">{r.avg_latency_ms?.toFixed(0) ?? "—"}ms</td>
                      <td className="py-2.5 px-3 text-right text-muted">{formatUsd(r.estimated_cost_usd, 5)}</td>
                      <td className="py-2.5 px-3 text-muted">{r.repro_hash.slice(0, 8)}</td>
                      <td className="py-2.5 px-4 text-right font-sans">
                        <button onClick={() => inspectRun(r.id)} className="text-cyan-600 dark:text-cyan-300 hover:underline mr-2.5">Inspect</button>
                        <button onClick={() => handleReproduce(r.id)} className="text-indigo-500 hover:underline inline-flex items-center gap-0.5">
                          <RefreshCw className="h-3 w-3" /> Repro
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {runDetail && (
        <div className="panel p-5 space-y-3 border-indigo-500/40">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-ink">Run Detail — {runDetail.run.model_name}</h3>
            <button onClick={() => setRunDetail(null)} className="text-muted"><X className="h-4 w-4" /></button>
          </div>
          {runDetail.results.map((it) => (
            <div key={it.id} className="rounded-xl bg-canvas border border-borderline p-3.5 text-xs space-y-1.5">
              <div className="font-semibold text-ink">Q{it.item_index + 1}: {it.prompt}</div>
              <div className="text-muted whitespace-pre-wrap">{it.model_response}</div>
              <div className="font-mono text-[11px] text-muted pt-1">Acc: {formatRatioPct(it.correctness)} • F1: {formatRatioPct(it.f1_score)} • Safety: {formatRatioPct(it.safety_score)}</div>
            </div>
          ))}
        </div>
      )}

      {/* Create Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => setShowCreate(false)}>
          <form onSubmit={handleCreate} onClick={(e) => e.stopPropagation()} className="panel max-w-lg w-full p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-ink">New Research Experiment</h3>
              <button type="button" onClick={() => setShowCreate(false)} className="text-muted"><X className="h-4 w-4" /></button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div><label className="block text-xs text-muted mb-1">Name</label><input required value={name} onChange={(e) => setName(e.target.value)} className="input-field" placeholder="RAG Benchmark 2026" /></div>
              <div><label className="block text-xs text-muted mb-1">Benchmark Tag</label><input required value={benchmarkName} onChange={(e) => setBenchmarkName(e.target.value)} className="input-field" /></div>
              <div>
                <label className="block text-xs text-muted mb-1">Type</label>
                <select value={expType} onChange={(e) => setExpType(e.target.value)} className="input-field">
                  <option value="eval">Evaluation</option><option value="rag">RAG</option><option value="perf">Performance</option><option value="regression">Regression</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-muted mb-1">Dataset</label>
                <select value={datasetId} onChange={(e) => setDatasetId(e.target.value)} className="input-field">
                  <option value="">Default inline item</option>
                  {datasets.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
              </div>
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">Prompt Version (optional)</label>
              <select value={promptVersionId} onChange={(e) => setPromptVersionId(e.target.value)} className="input-field">
                <option value="">Default prompt</option>
                {prompts.flatMap((p) => p.versions.map((v) => <option key={v.id} value={v.id}>{p.name} ({v.version})</option>))}
              </select>
            </div>
            <div><label className="block text-xs text-muted mb-1">Objective</label><textarea rows={2} value={objective} onChange={(e) => setObjective(e.target.value)} className="input-field text-xs" /></div>
            <button type="submit" className="btn-mint w-full">Create Experiment</button>
          </form>
        </div>
      )}

      <ToastBanner toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}

export default function ExperimentsPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <ExperimentsContent />
    </Suspense>
  );
}
