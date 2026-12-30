"use client";

import React, { useEffect, useState } from "react";
import { ArrowRight, BookOpen, CheckCircle2, FileUp, Loader2, Sliders } from "lucide-react";
import { apiFetch, formatRatioPct, getApiBase, getToken } from "@/lib/api";
import type { AIModel } from "@/lib/types";
import { Badge, ToastBanner } from "@/components/ui";
import { RadialGauge } from "@/components/RadialGauge";

interface RAGDoc {
  id: string;
  filename: string;
  char_count: number;
  chunk_count: number;
  chunk_size: number;
  chunk_overlap: number;
  embedding_model: string;
}

interface RAGQueryResp {
  embedding_engine_used: string;
  retrieved_chunks: Array<{ rank: number; chunk_index: number; score: number; text: string; filename: string }>;
  retrieval_metrics: { precision_at_k: number | null; recall_at_k: number | null; mrr: number | null; avg_similarity: number };
  generated_answer: string;
  model_name: string;
  faithfulness: number | null;
  citations: Array<{ citation_id: string; answer_overlap: number; supported: boolean }>;
}

interface ConfigRow {
  chunk_size: number;
  top_k: number;
  total_chunks: number;
  top1_score: number;
  precision_at_k: number | null;
  recall_at_k: number | null;
  mrr: number | null;
  context_tokens_est: number;
}

export default function RAGPage() {
  const [docs, setDocs] = useState<RAGDoc[]>([]);
  const [models, setModels] = useState<AIModel[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");
  const [selectedModelId, setSelectedModelId] = useState("");
  const [query, setQuery] = useState("");
  const [keywords, setKeywords] = useState("");
  const [chunkSize, setChunkSize] = useState(500);
  const [overlap, setOverlap] = useState(80);
  const [embeddingModel, setEmbeddingModel] = useState("tfidf-char-word");
  const [topK, setTopK] = useState(4);
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [querying, setQuerying] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [result, setResult] = useState<RAGQueryResp | null>(null);
  const [sweep, setSweep] = useState<ConfigRow[]>([]);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const load = async () => {
    const [dList, mList] = await Promise.all([apiFetch<RAGDoc[]>("/rag/documents"), apiFetch<AIModel[]>("/models")]);
    setDocs(dList);
    setModels(mList);
    if (dList.length && !selectedDocId) setSelectedDocId(dList[0].id);
    if (!selectedModelId) {
      const live = mList.find((m) => m.availability === "live");
      if (live) setSelectedModelId(live.id);
    }
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const uploadFile = async (file: File) => {
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("chunk_size", String(chunkSize));
      fd.append("chunk_overlap", String(overlap));
      fd.append("embedding_model", embeddingModel);
      const token = getToken();
      const resp = await fetch(`${getApiBase()}/rag/documents/upload`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : undefined,
        body: fd,
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ detail: "Upload failed" }));
        throw new Error(err.detail || "Upload failed");
      }
      const doc = (await resp.json()) as RAGDoc;
      setToast({ type: "success", message: `Indexed "${doc.filename}" (${doc.chunk_count} chunks).` });
      await load();
      setSelectedDocId(doc.id);
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Upload failed." });
    } finally {
      setUploading(false);
    }
  };

  const runRagTest = async () => {
    if (!selectedDocId) {
      setToast({ type: "error", message: "Upload and select a document first." });
      return;
    }
    if (!query.trim()) {
      setToast({ type: "error", message: "Enter a query to evaluate retrieval." });
      return;
    }
    setQuerying(true);
    try {
      const res = await apiFetch<RAGQueryResp>("/rag/query", {
        method: "POST",
        body: JSON.stringify({
          document_ids: [selectedDocId],
          query,
          top_k: topK,
          model_id: selectedModelId || null,
          expected_keywords: keywords.split(",").map((k) => k.trim()).filter(Boolean),
          allow_demo_fallback: false,
        }),
      });
      setResult(res);
      setToast({ type: "success", message: `Retrieved ${res.retrieved_chunks.length} relevant chunks.` });
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "RAG test failed." });
    } finally {
      setQuerying(false);
    }
  };

  const runSweep = async () => {
    if (!selectedDocId || !query.trim()) return;
    setComparing(true);
    try {
      const res = await apiFetch<{ results: ConfigRow[] }>("/rag/compare-configs", {
        method: "POST",
        body: JSON.stringify({
          document_id: selectedDocId,
          query,
          chunk_sizes: [220, 500, 900],
          top_k_values: [2, 4],
          embedding_model: embeddingModel,
          expected_keywords: keywords.split(",").map((k) => k.trim()).filter(Boolean),
        }),
      });
      setSweep(res.results);
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Sweep failed." });
    } finally {
      setComparing(false);
    }
  };

  const ringValue = result
    ? ((result.retrieval_metrics.recall_at_k ?? result.retrieval_metrics.avg_similarity) * 100)
    : null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl sm:text-[26px] font-bold tracking-tight text-ink">RAG Evaluation Lab</h1>
        <p className="text-sm text-muted mt-1">Test your document retrieval and generation pipeline with real uploaded files.</p>
      </div>

      {/* Exact Photo-1 & Photo-2 Three-Column Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Col 1: Upload Documents Dropzone */}
        <div className="lg:col-span-4 panel p-5 flex flex-col gap-4">
          <h2 className="text-sm font-semibold text-ink">Upload Documents</h2>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              const f = e.dataTransfer.files?.[0];
              if (f) uploadFile(f);
            }}
            className={`flex-1 min-h-[190px] rounded-2xl border-2 border-dashed flex flex-col items-center justify-center text-center p-5 transition ${
              dragActive ? "border-cyan-400 bg-cyan-500/10" : "border-borderline bg-canvas/60"
            }`}
          >
            <div className="h-12 w-12 rounded-2xl bg-indigo-500/15 border border-indigo-500/25 flex items-center justify-center mb-3">
              {uploading ? <Loader2 className="h-6 w-6 animate-spin text-indigo-400" /> : <FileUp className="h-6 w-6 text-indigo-500 dark:text-indigo-300" />}
            </div>
            <div className="text-xs font-semibold text-ink">Drag &amp; drop files here</div>
            <div className="text-[11px] text-muted mt-0.5 mb-4">Supports PDF, TXT, MD, JSON, CSV</div>
            <label className="btn-primary text-xs py-2 px-4 cursor-pointer">
              Browse Files
              <input
                type="file"
                accept=".pdf,.txt,.md,.json,.csv"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) uploadFile(f);
                  e.target.value = "";
                }}
              />
            </label>
          </div>

          {docs.length > 0 && (
            <div className="space-y-1.5 max-h-36 overflow-y-auto">
              {docs.map((d) => (
                <button
                  key={d.id}
                  onClick={() => setSelectedDocId(d.id)}
                  className={`w-full text-left px-3 py-2 rounded-xl border text-xs flex items-center justify-between gap-2 transition ${
                    selectedDocId === d.id ? "bg-cyan-500/10 border-cyan-400/60" : "bg-canvas border-borderline hover:bg-elevated"
                  }`}
                >
                  <span className="truncate font-medium text-ink flex items-center gap-1.5">
                    <BookOpen className="h-3.5 w-3.5 text-cyan-500 shrink-0" /> {d.filename}
                  </span>
                  <span className="font-mono text-[10px] text-muted shrink-0">{d.chunk_count}c</span>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Col 2: Configuration */}
        <div className="lg:col-span-4 panel p-5 space-y-3.5">
          <h2 className="text-sm font-semibold text-ink">Configuration</h2>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] font-medium text-muted mb-1">Chunk Size</label>
              <input type="number" value={chunkSize} onChange={(e) => setChunkSize(parseInt(e.target.value || "500", 10))} className="input-field font-mono text-xs" />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-muted mb-1">Overlap</label>
              <input type="number" value={overlap} onChange={(e) => setOverlap(parseInt(e.target.value || "80", 10))} className="input-field font-mono text-xs" />
            </div>
          </div>
          <div>
            <label className="block text-[11px] font-medium text-muted mb-1">Embedding Model</label>
            <select value={embeddingModel} onChange={(e) => setEmbeddingModel(e.target.value)} className="input-field text-xs">
              <option value="tfidf-char-word">TF-IDF Word (1–2 gram, local)</option>
              <option value="tfidf-word-unigram">TF-IDF Unigram (local)</option>
              <option value="tfidf-char-ngram">TF-IDF Char (3–5 gram, local)</option>
              <option value="sentence-transformers/all-MiniLM-L6-v2">SentenceTransformers MiniLM</option>
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] font-medium text-muted mb-1">Top K Results</label>
              <input type="number" min={1} max={12} value={topK} onChange={(e) => setTopK(parseInt(e.target.value || "4", 10))} className="input-field font-mono text-xs" />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-muted mb-1">Generator</label>
              <select value={selectedModelId} onChange={(e) => setSelectedModelId(e.target.value)} className="input-field text-xs">
                <option value="">Retrieval only</option>
                {models.map((m) => <option key={m.id} value={m.id}>{m.display_name}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="block text-[11px] font-medium text-muted mb-1">Research Query</label>
            <input value={query} onChange={(e) => setQuery(e.target.value)} className="input-field text-xs" placeholder="Ask a question about your uploaded document..." />
          </div>
          <div>
            <label className="block text-[11px] font-medium text-muted mb-1">Expected Keywords (optional, for P@K/R@K/MRR)</label>
            <input value={keywords} onChange={(e) => setKeywords(e.target.value)} className="input-field text-xs" placeholder="keyword1, keyword2" />
          </div>
          <div className="flex flex-col sm:flex-row gap-2 pt-1">
            <button onClick={runRagTest} disabled={querying} className="btn-primary flex-1 text-xs py-2.5">
              {querying ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
              <span>Run RAG Test</span>
              {!querying && <ArrowRight className="h-3.5 w-3.5" />}
            </button>
            <button onClick={runSweep} disabled={comparing || !selectedDocId || !query.trim()} className="btn-ghost text-xs py-2.5 px-3 justify-center" title="Sweep chunk sizes">
              <Sliders className="h-4 w-4" />
              <span className="sm:hidden ml-1">Sweep Configs</span>
            </button>
          </div>
        </div>

        {/* Col 3: Results Radial Gauge (exact Photo 1!) */}
        <div className="lg:col-span-4 panel p-4 sm:p-5 flex flex-col items-center justify-center gap-4 sm:gap-5 text-center">
          <h2 className="text-sm font-semibold text-ink self-start">Results</h2>
          <RadialGauge
            value={ringValue}
            size={150}
            strokeWidth={12}
            label={result?.retrieval_metrics.recall_at_k !== null ? "Retrieval Recall" : "Avg Similarity"}
            sublabel={result ? `${result.retrieved_chunks.length} chunks` : undefined}
            colorFrom="#22d3ee"
            colorTo="#34d399"
          />
          <div className="w-full grid grid-cols-3 gap-2 text-xs font-mono">
            <div className="rounded-xl bg-elevated/70 p-2.5">
              <div className="text-[10px] text-muted font-sans">Precision@K</div>
              <div className="text-ink font-semibold mt-0.5">{formatRatioPct(result?.retrieval_metrics.precision_at_k)}</div>
            </div>
            <div className="rounded-xl bg-elevated/70 p-2.5">
              <div className="text-[10px] text-muted font-sans">Recall@K</div>
              <div className="text-emerald-600 dark:text-emerald-400 font-semibold mt-0.5">{formatRatioPct(result?.retrieval_metrics.recall_at_k)}</div>
            </div>
            <div className="rounded-xl bg-elevated/70 p-2.5">
              <div className="text-[10px] text-muted font-sans">MRR</div>
              <div className="text-cyan-600 dark:text-cyan-300 font-semibold mt-0.5">{result?.retrieval_metrics.mrr?.toFixed(2) ?? "—"}</div>
            </div>
          </div>
        </div>
      </div>

      {/* Retrieved Passages & Generated Response */}
      {result && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {result.generated_answer && (
            <div className="lg:col-span-5 panel p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-ink">Grounded Answer</h3>
                <Badge tone="blue">{result.model_name}</Badge>
              </div>
              <p className="text-xs leading-relaxed text-ink bg-canvas border border-borderline rounded-xl p-3.5 whitespace-pre-wrap">
                {result.generated_answer}
              </p>
              <div className="flex flex-wrap gap-2">
                {result.citations.map((c) => (
                  <Badge key={c.citation_id} tone={c.supported ? "emerald" : "amber"}>
                    <CheckCircle2 className="h-3 w-3" /> {c.citation_id} ({Math.round(c.answer_overlap * 100)}%)
                  </Badge>
                ))}
              </div>
            </div>
          )}

          <div className={`${result.generated_answer ? "lg:col-span-7" : "lg:col-span-12"} panel p-5 space-y-3`}>
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-ink">Retrieved Chunks</h3>
              <span className="font-mono text-[11px] text-muted">{result.embedding_engine_used}</span>
            </div>
            <div className="space-y-2.5">
              {result.retrieved_chunks.map((c) => (
                <div key={c.rank} className="rounded-xl border border-borderline bg-canvas p-3.5 space-y-1.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-mono font-semibold text-ink">[C{c.rank}] {c.filename} · chunk #{c.chunk_index}</span>
                    <Badge tone={c.score >= 0.35 ? "emerald" : "amber"}>{Math.round(c.score * 100)}% match</Badge>
                  </div>
                  <p className="text-xs text-muted leading-relaxed">{c.text}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {sweep.length > 0 && (
        <div className="panel overflow-hidden">
          <div className="px-5 py-3.5 border-b border-borderline text-sm font-semibold text-ink">Chunk Size × Top-K Sweep Comparison</div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs font-mono text-left">
              <thead>
                <tr className="border-b border-borderline bg-elevated/40 text-muted font-sans text-[11px]">
                  <th className="py-2.5 px-4">Chunk Size</th>
                  <th className="py-2.5 px-3">Top-K</th>
                  <th className="py-2.5 px-3 text-right">Chunks</th>
                  <th className="py-2.5 px-3 text-right">Top-1</th>
                  <th className="py-2.5 px-3 text-right">R@K</th>
                  <th className="py-2.5 px-4 text-right">MRR</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderline">
                {sweep.map((r, i) => (
                  <tr key={i} className={i === 0 ? "bg-emerald-500/10" : ""}>
                    <td className="py-2.5 px-4 text-ink">{r.chunk_size} chars {i === 0 && <Badge tone="emerald" className="ml-1 font-sans">Best</Badge>}</td>
                    <td className="py-2.5 px-3">{r.top_k}</td>
                    <td className="py-2.5 px-3 text-right">{r.total_chunks}</td>
                    <td className="py-2.5 px-3 text-right">{Math.round(r.top1_score * 100)}%</td>
                    <td className="py-2.5 px-3 text-right text-emerald-600 dark:text-emerald-400">{formatRatioPct(r.recall_at_k)}</td>
                    <td className="py-2.5 px-4 text-right text-cyan-600 dark:text-cyan-300">{r.mrr?.toFixed(2) ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <ToastBanner toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
