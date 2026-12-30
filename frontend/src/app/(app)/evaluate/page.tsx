"use client";

import React, { useState } from "react";
import { ArrowRight, CheckCircle2, Compass, Layers, Loader2, ShieldAlert, ShieldCheck, Sparkles, Target } from "lucide-react";
import { apiFetch, formatRatioPct } from "@/lib/api";
import { Badge, ToastBanner } from "@/components/ui";
import { RadialGauge } from "@/components/RadialGauge";

interface ScoreResult {
  scoring_method: string;
  correctness: number | null;
  precision: number | null;
  recall: number | null;
  f1_score: number | null;
  semantic_similarity: number | null;
  context_relevance: number | null;
  faithfulness: number | null;
  completeness: number | null;
  safety_score: number | null;
  hallucination_score: number | null;
  hallucination_flagged: boolean;
  details: { rouge_l?: number | null; note?: string };
}

const EVAL_TILES = [
  { key: "Accuracy", desc: "Check factual correctness", icon: ShieldCheck, color: "bg-emerald-500/15 text-emerald-500 dark:text-emerald-300" },
  { key: "Semantic Similarity", desc: "Compare meaning alignment", icon: Sparkles, color: "bg-cyan-500/15 text-cyan-600 dark:text-cyan-300" },
  { key: "Faithfulness", desc: "Verify source grounding", icon: Target, color: "bg-indigo-500/15 text-indigo-500 dark:text-indigo-300" },
  { key: "Hallucination Detect", desc: "Find unsupported claims", icon: ShieldAlert, color: "bg-amber-500/15 text-amber-500 dark:text-amber-300" },
  { key: "Context Relevance", desc: "Check prompt-context fit", icon: Compass, color: "bg-blue-500/15 text-blue-500 dark:text-blue-300" },
  { key: "Response Completeness", desc: "Ensure full answer coverage", icon: Layers, color: "bg-teal-500/15 text-teal-600 dark:text-teal-300" },
];

export default function EvaluatePage() {
  const [activeTab, setActiveTab] = useState("Accuracy");
  const [prompt, setPrompt] = useState("");
  const [context, setContext] = useState("");
  const [referenceAnswer, setReferenceAnswer] = useState("");
  const [modelResponse, setModelResponse] = useState("");
  const [busy, setBusy] = useState(false);
  const [judgeBusy, setJudgeBusy] = useState(false);
  const [judgeResult, setJudgeResult] = useState<{ status: string; judge_model?: string; correctness?: number | null; faithfulness?: number | null; reasoning?: string; error?: string } | null>(null);
  const [result, setResult] = useState<ScoreResult | null>(null);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const runJudge = async () => {
    if (!prompt.trim() || !modelResponse.trim()) return;
    setJudgeBusy(true);
    try {
      const res = await apiFetch<NonNullable<typeof judgeResult>>("/evaluations/judge", {
        method: "POST",
        body: JSON.stringify({
          model_name: activeTab,
          prompt,
          context: context.trim() || null,
          reference_answer: referenceAnswer.trim() || null,
          model_response: modelResponse,
        }),
      });
      setJudgeResult(res);
      setToast({
        type: res.status === "completed" ? "success" : "error",
        message: res.status === "completed" ? `LLM Judge (${res.judge_model}) completed.` : res.error || "Judge unavailable.",
      });
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Judge failed." });
    } finally {
      setJudgeBusy(false);
    }
  };

  const runEval = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await apiFetch<ScoreResult>("/evaluations/score", {
        method: "POST",
        body: JSON.stringify({
          model_name: activeTab,
          prompt,
          context: context.trim() || null,
          reference_answer: referenceAnswer.trim() || null,
          model_response: modelResponse,
        }),
      });
      setResult(res);
      setToast({ type: "success", message: "Real evaluation metrics computed." });
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Evaluation failed." });
    } finally {
      setBusy(false);
    }
  };

  const overallPct = result
    ? ((result.correctness ?? result.semantic_similarity ?? 0) * 100)
    : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-ink">AI Evaluation Engine</h1>
          <p className="text-sm text-muted mt-1">Measure quality, correctness, faithfulness, relevance, and safety on real responses.</p>
        </div>
        {result && (
          <Badge tone={result.scoring_method === "ground_truth" ? "blue" : "amber"}>
            {result.scoring_method === "ground_truth" ? "Verified Ground-Truth" : "Automated Heuristic Only"}
          </Badge>
        )}
      </div>

      {/* Photo-1 Glowing 6 Metric Type Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
        {EVAL_TILES.map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.key;
          return (
            <button
              key={t.key}
              type="button"
              onClick={() => setActiveTab(t.key)}
              className={`panel p-4 flex items-center gap-3.5 text-left transition ${
                active ? "border-cyan-400/60 ring-1 ring-cyan-400/30" : "hover:border-muted/40"
              }`}
            >
              <div className={`h-10 w-10 rounded-xl flex items-center justify-center shrink-0 ${t.color}`}>
                <Icon className="h-5 w-5" />
              </div>
              <div>
                <div className="text-sm font-semibold text-ink">{t.key}</div>
                <div className="text-xs text-muted">{t.desc}</div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Photo-2 Evaluation Split: Inputs + Huge Glowing Radial Score Ring */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <form onSubmit={runEval} className="lg:col-span-6 panel p-4 sm:p-6 space-y-4">
          <h2 className="text-sm font-semibold text-ink">Input Real Evaluation Sample</h2>
          <div>
            <label className="block text-xs font-medium text-muted mb-1">Prompt / Question</label>
            <input required value={prompt} onChange={(e) => setPrompt(e.target.value)} className="input-field" placeholder="Enter question asked to the model..." />
          </div>
          <div>
            <label className="block text-xs font-medium text-muted mb-1">Retrieved Context (optional — unlocks Faithfulness &amp; Relevance)</label>
            <textarea rows={3} value={context} onChange={(e) => setContext(e.target.value)} className="input-field text-xs" placeholder="Paste source document chunk..." />
          </div>
          <div>
            <label className="block text-xs font-medium text-muted mb-1">Verified Reference Answer (optional — unlocks Ground-Truth Accuracy)</label>
            <textarea rows={2} value={referenceAnswer} onChange={(e) => setReferenceAnswer(e.target.value)} className="input-field text-xs" placeholder="Leave blank for heuristic-only scoring..." />
          </div>
          <div>
            <label className="block text-xs font-medium text-muted mb-1">Model Response</label>
            <textarea required rows={4} value={modelResponse} onChange={(e) => setModelResponse(e.target.value)} className="input-field text-xs" placeholder="Paste actual LLM response to evaluate..." />
          </div>
          <div className="flex flex-wrap gap-2.5">
            <button type="submit" disabled={busy} className="btn-primary flex-1 py-3">
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              <span>Start Evaluation</span>
              {!busy && <ArrowRight className="h-4 w-4" />}
            </button>
            <button type="button" onClick={runJudge} disabled={judgeBusy || !prompt.trim() || !modelResponse.trim()} className="btn-ghost py-3 px-4 text-xs">
              {judgeBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ShieldCheck className="h-3.5 w-3.5 text-cyan-400" />}
              <span>LLM Judge</span>
            </button>
          </div>
        </form>

        <div className="lg:col-span-6 panel p-4 sm:p-6 flex flex-col justify-between gap-5 sm:gap-6">
          <div className="flex flex-col sm:flex-row items-center gap-5 sm:gap-7 my-auto">
            <RadialGauge
              value={overallPct}
              size={156}
              strokeWidth={12}
              label="Overall Score"
              sublabel={result?.scoring_method === "ground_truth" ? "Ground-Truth" : result ? "Heuristic" : undefined}
              colorFrom="#22d3ee"
              colorTo="#34d399"
            />
            <div className="flex-1 w-full space-y-2.5 text-sm">
              {[
                { label: "Answer Correctness", val: formatRatioPct(result?.correctness) },
                { label: "Semantic Similarity", val: formatRatioPct(result?.semantic_similarity) },
                { label: "Context Relevance", val: formatRatioPct(result?.context_relevance) },
                { label: "Faithfulness", val: formatRatioPct(result?.faithfulness) },
                { label: "Completeness", val: formatRatioPct(result?.completeness) },
                { label: "Safety Score", val: formatRatioPct(result?.safety_score) },
              ].map((m) => (
                <div key={m.label} className="flex items-center justify-between gap-3 py-1 border-b border-borderline/60 last:border-0">
                  <span className="flex items-center gap-2 text-muted text-xs">
                    <CheckCircle2 className={`h-4 w-4 ${result ? "text-emerald-500 dark:text-emerald-400" : "text-muted/40"}`} />
                    {m.label}
                  </span>
                  <span className="font-mono font-semibold text-ink text-xs">{m.val}</span>
                </div>
              ))}
            </div>
          </div>

          {judgeResult && (
            <div className={`rounded-xl border p-3.5 text-xs space-y-1 ${judgeResult.status === "completed" ? "border-cyan-500/35 bg-cyan-500/10" : "border-amber-500/35 bg-amber-500/10"}`}>
              <div className="font-semibold text-ink">
                LLM-as-a-Judge {judgeResult.judge_model ? `(${judgeResult.judge_model})` : ""} — {judgeResult.status.toUpperCase()}
              </div>
              {judgeResult.status === "completed" ? (
                <>
                  <div className="font-mono text-muted">
                    Correctness: {formatRatioPct(judgeResult.correctness)} • Faithfulness: {formatRatioPct(judgeResult.faithfulness)}
                  </div>
                  <div className="text-muted">{judgeResult.reasoning}</div>
                </>
              ) : (
                <div className="text-amber-600 dark:text-amber-300">{judgeResult.error}</div>
              )}
            </div>
          )}

          <div className="rounded-xl bg-elevated/70 border border-borderline p-3.5 text-xs text-muted">
            {result?.details.note ||
              "Automated heuristic scores are always separated from verified ground-truth accuracy. Provide a reference answer to compute exact accuracy, precision, recall, F1, and ROUGE-L."}
          </div>
        </div>
      </div>

      <ToastBanner toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
