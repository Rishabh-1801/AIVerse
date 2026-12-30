"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Download, Eye, FileText, Loader2, Plus, Share2, X } from "lucide-react";
import { apiDownload, apiFetch } from "@/lib/api";
import type { Experiment } from "@/lib/types";
import { Badge, ToastBanner } from "@/components/ui";

interface ReportItem {
  id: string;
  title: string;
  objective: string;
  methodology: string;
  limitations: string;
  conclusions: string;
  has_pdf: boolean;
  is_demo: boolean;
  created_at: string;
  summary: {
    experiment_name?: string;
    models?: Array<{ model_name: string; accuracy: number | null; faithfulness: number | null; avg_latency_ms: number | null }>;
  };
}

export default function ReportsPage() {
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [preview, setPreview] = useState<ReportItem | null>(null);
  const [title, setTitle] = useState("");
  const [experimentId, setExperimentId] = useState("");
  const [objective, setObjective] = useState("");
  const [conclusions, setConclusions] = useState("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const load = async () => {
    const [rList, eList] = await Promise.all([apiFetch<ReportItem[]>("/reports"), apiFetch<Experiment[]>("/experiments")]);
    setReports(rList);
    setExperiments(eList);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const generate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const rep = await apiFetch<ReportItem>("/reports", {
        method: "POST",
        body: JSON.stringify({ title, experiment_id: experimentId || null, objective, conclusions }),
      });
      setTitle("");
      setObjective("");
      setConclusions("");
      setShowModal(false);
      setToast({ type: "success", message: `Generated PDF "${rep.title}".` });
      load();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Generation failed." });
    } finally {
      setBusy(false);
    }
  };

  const shareReport = (rep: ReportItem) => {
    const url = `${window.location.origin}/reports?id=${rep.id}`;
    navigator.clipboard?.writeText(url).then(() => {
      setToast({ type: "success", message: "Report link copied to clipboard." });
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-ink">Research Reports</h1>
          <p className="text-sm text-muted mt-1">Generate detailed downloadable PDF research reports with live charts and insights.</p>
        </div>
        <button onClick={() => setShowModal(true)} className="btn-primary w-full sm:w-auto">
          <Plus className="h-4 w-4" /> New Report
        </button>
      </div>

      {reports.length === 0 ? (
        <div className="panel p-12 text-center space-y-3 border-dashed">
          <FileText className="h-9 w-9 text-indigo-500 mx-auto" />
          <div className="text-sm font-semibold text-ink">No reports generated yet</div>
          <p className="text-xs text-muted max-w-sm mx-auto">Click &ldquo;+ New Report&rdquo; to compile your real experiment metrics into a formatted PDF report.</p>
          <button onClick={() => setShowModal(true)} className="btn-primary text-xs py-2">
            <Plus className="h-3.5 w-3.5" /> Generate First Report
          </button>
        </div>
      ) : (
        <div className="space-y-4">
          {reports.map((rep) => (
            /* Exact Photo-1 & Photo-2 Hero Report Card */
            <div key={rep.id} className="panel p-4 sm:p-6 grid grid-cols-1 lg:grid-cols-12 gap-5 lg:gap-6 items-center">
              <div className="lg:col-span-8 flex flex-col sm:flex-row items-start sm:items-center gap-5">
                <div className="h-20 w-16 rounded-2xl bg-gradient-to-br from-cyan-400/20 via-indigo-500/20 to-emerald-400/20 border border-cyan-400/35 flex items-center justify-center shrink-0 relative">
                  <FileText className="h-8 w-8 text-indigo-500 dark:text-cyan-300" />
                  <CheckCircle2 className="h-5 w-5 text-emerald-500 bg-surface rounded-full absolute -bottom-1 -right-1" />
                </div>
                <div className="space-y-2.5 min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-bold text-ink">{rep.title}</h2>
                    <Badge tone="emerald">Completed</Badge>
                  </div>
                  <div className="text-xs font-mono text-muted">
                    {rep.summary?.experiment_name} • {new Date(rep.created_at).toLocaleString()}
                  </div>
                  <div className="flex flex-wrap gap-2.5 pt-1">
                    {rep.has_pdf && (
                      <button
                        onClick={() =>
                          apiDownload(`/reports/${rep.id}/download`, `${rep.title.replace(/[^a-zA-Z0-9_-]+/g, "_")}.pdf`).catch((err) =>
                            setToast({ type: "error", message: err instanceof Error ? err.message : "Download failed." })
                          )
                        }
                        className="btn-primary text-xs py-2 px-4"
                      >
                        <Download className="h-3.5 w-3.5" /> Download PDF
                      </button>
                    )}
                    <button onClick={() => setPreview(rep)} className="btn-ghost text-xs py-2 px-4">
                      <Eye className="h-3.5 w-3.5" /> View Report
                    </button>
                    <button onClick={() => shareReport(rep)} className="btn-ghost text-xs py-2 px-4">
                      <Share2 className="h-3.5 w-3.5" /> Share
                    </button>
                  </div>
                </div>
              </div>

              <div className="lg:col-span-4 border-t lg:border-t-0 lg:border-l border-borderline pt-4 lg:pt-0 lg:pl-6 space-y-2">
                <div className="text-xs font-semibold text-ink mb-2">Report Includes:</div>
                {["Experiment Overview", "Performance Charts", "Key Insights", "Limitations & Conclusions"].map((item) => (
                  <div key={item} className="flex items-center gap-2 text-xs text-muted">
                    <CheckCircle2 className="h-4 w-4 text-emerald-500 dark:text-emerald-400 shrink-0" />
                    <span>{item}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Preview Modal */}
      {preview && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => setPreview(null)}>
          <div className="panel max-w-xl w-full p-6 space-y-4 max-h-[85vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-ink">{preview.title}</h3>
              <button onClick={() => setPreview(null)} className="text-muted"><X className="h-4 w-4" /></button>
            </div>
            <p className="text-xs text-muted">{preview.objective}</p>
            {preview.conclusions && <p className="text-xs text-ink bg-canvas p-3 rounded-xl border border-borderline">{preview.conclusions}</p>}
            {preview.summary?.models && preview.summary.models.length > 0 && (
              <div className="divide-y divide-borderline text-xs font-mono border border-borderline rounded-xl overflow-hidden">
                {preview.summary.models.map((m, i) => (
                  <div key={i} className="px-3 py-2 flex justify-between bg-canvas">
                    <span className="font-sans text-ink">{m.model_name}</span>
                    <span>{m.accuracy !== null ? `${(m.accuracy * 100).toFixed(1)}%` : "—"}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Create Report Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => setShowModal(false)}>
          <form onSubmit={generate} onClick={(e) => e.stopPropagation()} className="panel max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-ink">Generate Research PDF</h3>
              <button type="button" onClick={() => setShowModal(false)} className="text-muted"><X className="h-4 w-4" /></button>
            </div>
            <div><label className="block text-xs text-muted mb-1">Report Title</label><input required value={title} onChange={(e) => setTitle(e.target.value)} className="input-field" placeholder="AI Model Benchmark Report" /></div>
            <div>
              <label className="block text-xs text-muted mb-1">Experiment Scope</label>
              <select value={experimentId} onChange={(e) => setExperimentId(e.target.value)} className="input-field">
                <option value="">All completed experiments</option>
                {experiments.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
              </select>
            </div>
            <div><label className="block text-xs text-muted mb-1">Objective</label><textarea rows={2} value={objective} onChange={(e) => setObjective(e.target.value)} className="input-field text-xs" /></div>
            <div><label className="block text-xs text-muted mb-1">Conclusions</label><textarea rows={2} value={conclusions} onChange={(e) => setConclusions(e.target.value)} className="input-field text-xs" /></div>
            <button type="submit" disabled={busy} className="btn-primary w-full">
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
              Generate PDF
            </button>
          </form>
        </div>
      )}

      <ToastBanner toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
