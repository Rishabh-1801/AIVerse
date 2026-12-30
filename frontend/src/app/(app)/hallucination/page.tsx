"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Info, Loader2, ShieldAlert, ShieldCheck } from "lucide-react";
import { apiFetch, formatRatioPct } from "@/lib/api";
import { Badge, ToastBanner } from "@/components/ui";

interface ClaimAnalysis {
  index: number;
  claim: string;
  status: "SUPPORTED" | "PARTIAL" | "UNSUPPORTED" | "SUSPICIOUS";
  grounding_score: number;
  unverified_numbers: string[];
  evidence_passage: string;
  reason: string;
}

interface HallucinationReport {
  id: string;
  model_name: string;
  grounding_score: number;
  hallucination_risk: number;
  verdict: string;
  claims: ClaimAnalysis[];
  limitations_note: string;
  model_response: string;
  created_at: string;
}

export default function HallucinationPage() {
  const [modelName, setModelName] = useState("");
  const [referenceDoc, setReferenceDoc] = useState("");
  const [modelResponse, setModelResponse] = useState("");
  const [threshold, setThreshold] = useState(0.35);
  const [busy, setBusy] = useState(false);
  const [active, setActive] = useState<HallucinationReport | null>(null);
  const [history, setHistory] = useState<HallucinationReport[]>([]);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const loadHistory = () => {
    apiFetch<HallucinationReport[]>("/evaluations/hallucination/history")
      .then((rows) => {
        setHistory(rows);
        if (!active && rows.length > 0) setActive(rows[0]);
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const analyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await apiFetch<HallucinationReport>("/evaluations/hallucination/analyze", {
        method: "POST",
        body: JSON.stringify({
          model_name: modelName.trim() || "Manual Audit",
          reference_document: referenceDoc,
          model_response: modelResponse,
          threshold,
        }),
      });
      setActive(res);
      setToast({ type: "success", message: `Grounding check complete: ${res.verdict}` });
      loadHistory();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Analysis failed." });
    } finally {
      setBusy(false);
    }
  };

  const isGrounded = active?.verdict === "GROUNDED";

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-ink">Hallucination Detection Lab</h1>
          <p className="text-sm text-muted mt-1">Find unsupported claims, verify numbers, and inspect supporting source evidence.</p>
        </div>
      </div>

      {/* Exact Photo-2 Two-Column Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <form onSubmit={analyze} className="lg:col-span-6 panel p-6 space-y-4">
          <div>
            <label className="block text-xs font-semibold text-ink mb-1.5">Model / Run Label</label>
            <input value={modelName} onChange={(e) => setModelName(e.target.value)} className="input-field" placeholder="e.g. Gemini 2.5 Pro output" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-ink mb-1.5">Reference Document</label>
            <textarea
              required
              rows={5}
              value={referenceDoc}
              onChange={(e) => setReferenceDoc(e.target.value)}
              className="input-field text-xs leading-relaxed"
              placeholder="Paste the trusted source document text to verify against..."
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-ink mb-1.5">AI Response</label>
            <textarea
              required
              rows={4}
              value={modelResponse}
              onChange={(e) => setModelResponse(e.target.value)}
              className="input-field text-xs leading-relaxed"
              placeholder="Paste the AI-generated answer to check for hallucinations..."
            />
          </div>
          <div className="flex items-center justify-between gap-4">
            <div className="flex-1">
              <div className="flex justify-between text-[11px] text-muted mb-1">
                <span>Support Threshold</span>
                <span className="font-mono text-ink">{threshold.toFixed(2)}</span>
              </div>
              <input type="range" min={0.15} max={0.75} step={0.05} value={threshold} onChange={(e) => setThreshold(parseFloat(e.target.value))} className="w-full accent-indigo-500" />
            </div>
            <button type="submit" disabled={busy} className="btn-primary px-6">
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              Analyze
            </button>
          </div>
        </form>

        <div className="lg:col-span-6 panel p-6 flex flex-col gap-5">
          <h2 className="text-sm font-semibold text-ink">Analysis Results</h2>
          {!active ? (
            <div className="flex-1 min-h-[280px] flex flex-col items-center justify-center text-center gap-3 text-muted">
              <ShieldAlert className="h-10 w-10 text-muted/40" />
              <p className="text-xs max-w-xs">Submit a reference document and AI response on the left to inspect claim-level grounding and unsupported assertions.</p>
            </div>
          ) : (
            <>
              <div className={`rounded-2xl border p-6 text-center space-y-2 ${isGrounded ? "border-emerald-500/35 bg-emerald-500/10" : active.verdict === "PARTIAL" ? "border-amber-500/35 bg-amber-500/10" : "border-rose-500/35 bg-rose-500/10"}`}>
                <div className={`h-14 w-14 mx-auto rounded-2xl flex items-center justify-center ${isGrounded ? "bg-emerald-500/20 text-emerald-500 dark:text-emerald-300" : active.verdict === "PARTIAL" ? "bg-amber-500/20 text-amber-500 dark:text-amber-300" : "bg-rose-500/20 text-rose-500 dark:text-rose-300"}`}>
                  {isGrounded ? <ShieldCheck className="h-8 w-8" /> : <AlertTriangle className="h-8 w-8" />}
                </div>
                <div className={`text-xl font-bold ${isGrounded ? "text-emerald-600 dark:text-emerald-300" : active.verdict === "PARTIAL" ? "text-amber-600 dark:text-amber-300" : "text-rose-600 dark:text-rose-300"}`}>
                  {isGrounded ? "Grounded Output" : active.verdict === "PARTIAL" ? "Partial Grounding" : "Unsupported Claims Detected"}
                </div>
                <div className="text-xs font-mono text-muted">
                  Grounding Score: <strong className="text-ink">{formatRatioPct(active.grounding_score)}</strong> • Risk: <strong className="text-ink">{formatRatioPct(active.hallucination_risk)}</strong>
                </div>
              </div>

              <div className="space-y-2.5 max-h-64 overflow-y-auto pr-1">
                {active.claims.map((c) => (
                  <div key={c.index} className="rounded-xl border border-borderline bg-canvas/80 p-3 space-y-1.5 text-xs">
                    <div className="flex items-start justify-between gap-2">
                      <span className="flex items-start gap-1.5 text-ink font-medium">
                        {c.status === "SUPPORTED" ? <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" /> : <AlertTriangle className="h-4 w-4 text-rose-500 shrink-0 mt-0.5" />}
                        {c.claim}
                      </span>
                      <Badge tone={c.status === "SUPPORTED" ? "emerald" : c.status === "PARTIAL" ? "amber" : "rose"}>{c.status}</Badge>
                    </div>
                    {c.unverified_numbers?.length > 0 && (
                      <div className="text-[10.5px] font-mono text-rose-500 dark:text-rose-300 pl-5">
                        Unverified numbers: {c.unverified_numbers.join(", ")}
                      </div>
                    )}
                    {c.evidence_passage && (
                      <div className="pl-5 text-[11px] text-muted line-clamp-2">Evidence: {c.evidence_passage}</div>
                    )}
                  </div>
                ))}
              </div>

              <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 flex items-start gap-2 text-[11px] text-amber-800 dark:text-amber-200">
                <Info className="h-4 w-4 shrink-0 mt-0.5 text-amber-500" />
                <span>{active.limitations_note}</span>
              </div>
            </>
          )}
        </div>
      </div>

      {history.length > 0 && (
        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-ink mb-3">Saved Grounding Audits</h3>
          <div className="divide-y divide-borderline text-xs">
            {history.map((h) => (
              <div key={h.id} onClick={() => setActive(h)} className="py-2.5 px-2 rounded-lg flex items-center justify-between gap-4 cursor-pointer hover:bg-elevated/50">
                <div className="min-w-0">
                  <div className="font-semibold text-ink">{h.model_name}</div>
                  <div className="text-[11px] text-muted truncate">{h.model_response}</div>
                </div>
                <Badge tone={h.verdict === "GROUNDED" ? "emerald" : h.verdict === "PARTIAL" ? "amber" : "rose"}>{h.verdict}</Badge>
              </div>
            ))}
          </div>
        </div>
      )}

      <ToastBanner toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
