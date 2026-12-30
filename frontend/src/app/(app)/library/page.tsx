"use client";

import React, { useEffect, useState } from "react";
import { Database, FileUp, GitBranch, Plus } from "lucide-react";
import { apiFetch, getApiBase, getToken } from "@/lib/api";
import { Badge, PageHeader, ToastBanner } from "@/components/ui";

interface DatasetRow {
  id: string;
  name: string;
  description: string;
  category: string;
  is_demo: boolean;
  version_count: number;
  latest_version: string;
  latest_item_count: number;
  versions: Array<{ id: string; version: string; content_hash: string; item_count: number; changelog: string; created_at: string }>;
}

interface PromptRow {
  id: string;
  name: string;
  description: string;
  category: string;
  is_demo: boolean;
  versions: Array<{ id: string; version: string; system_prompt: string; user_template: string; content_hash: string; notes: string; created_at: string }>;
}

export default function LibraryPage() {
  const [tab, setTab] = useState<"datasets" | "prompts">("datasets");
  const [datasets, setDatasets] = useState<DatasetRow[]>([]);
  const [prompts, setPrompts] = useState<PromptRow[]>([]);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  // Dataset upload
  const [dsName, setDsName] = useState("");
  const [dsCat, setDsCat] = useState("QA");

  // Prompt creation
  const [ptName, setPtName] = useState("");
  const [ptVer, setPtVer] = useState("v1.0");
  const [ptSys, setPtSys] = useState("You are a rigorous AI research evaluator.");
  const [ptTpl, setPtTpl] = useState("Context:\n{context}\n\nQuestion:\n{prompt}");

  const load = async () => {
    const [d, p] = await Promise.all([apiFetch<DatasetRow[]>("/datasets"), apiFetch<PromptRow[]>("/prompts")]);
    setDatasets(d);
    setPrompts(p);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const uploadDataset = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!dsName.trim()) {
      setToast({ type: "error", message: "Enter a dataset name before uploading." });
      e.target.value = "";
      return;
    }
    try {
      const fd = new FormData();
      fd.append("name", dsName.trim());
      fd.append("category", dsCat);
      fd.append("file", file);
      const token = getToken();
      const resp = await fetch(`${getApiBase()}/datasets/upload`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : undefined,
        body: fd,
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ detail: "Upload failed" }));
        throw new Error(err.detail);
      }
      setDsName("");
      setToast({ type: "success", message: `Uploaded dataset from ${file.name}.` });
      load();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Upload failed." });
    } finally {
      e.target.value = "";
    }
  };

  const createPrompt = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/prompts", {
        method: "POST",
        body: JSON.stringify({
          name: ptName,
          version: ptVer,
          system_prompt: ptSys,
          user_template: ptTpl,
          notes: "Created in Library UI",
        }),
      });
      setPtName("");
      setToast({ type: "success", message: "Prompt template saved." });
      load();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Save failed." });
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Datasets & Prompt Versioning"
        description="Manage immutable hashed dataset snapshots (JSON, JSONL, CSV) and versioned prompt templates for reproducible evaluation."
      />

      <div className="inline-flex rounded-lg bg-surface border border-borderline p-1">
        <button
          onClick={() => setTab("datasets")}
          className={`px-4 py-1.5 rounded-md text-xs font-medium flex items-center gap-1.5 transition ${
            tab === "datasets" ? "bg-accent-violet text-white" : "text-muted hover:text-ink"
          }`}
        >
          <Database className="h-3.5 w-3.5" /> Datasets ({datasets.length})
        </button>
        <button
          onClick={() => setTab("prompts")}
          className={`px-4 py-1.5 rounded-md text-xs font-medium flex items-center gap-1.5 transition ${
            tab === "prompts" ? "bg-accent-violet text-white" : "text-muted hover:text-ink"
          }`}
        >
          <GitBranch className="h-3.5 w-3.5" /> Prompt Templates ({prompts.length})
        </button>
      </div>

      {tab === "datasets" ? (
        <div className="space-y-5">
          <div className="panel p-5 flex flex-col sm:flex-row sm:items-end gap-3">
            <div className="flex-1">
              <label className="block text-xs text-muted mb-1">Dataset Name</label>
              <input value={dsName} onChange={(e) => setDsName(e.target.value)} className="input-field" placeholder="e.g. Medical Factuality Eval Set" />
            </div>
            <div className="sm:w-40">
              <label className="block text-xs text-muted mb-1">Category</label>
              <select value={dsCat} onChange={(e) => setDsCat(e.target.value)} className="input-field">
                <option value="QA">QA</option>
                <option value="RAG">RAG</option>
                <option value="Reasoning">Reasoning</option>
                <option value="Safety">Safety</option>
                <option value="Factuality">Factuality</option>
              </select>
            </div>
            <label className="btn-primary text-xs cursor-pointer py-2.5">
              <FileUp className="h-4 w-4" /> Upload JSON / CSV
              <input type="file" accept=".json,.jsonl,.csv" onChange={uploadDataset} className="hidden" />
            </label>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {datasets.map((d) => (
              <div key={d.id} className="panel p-5 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 font-semibold text-sm text-ink">
                      <span>{d.name}</span>
                      {d.is_demo && <Badge tone="amber">DEMO</Badge>}
                    </div>
                    <p className="text-xs text-muted mt-1">{d.description}</p>
                  </div>
                  <Badge tone="blue">{d.category}</Badge>
                </div>
                <div className="space-y-1.5 pt-2 border-t border-borderline">
                  {d.versions.map((v) => (
                    <div key={v.id} className="flex items-center justify-between text-xs font-mono bg-canvas rounded-lg px-3 py-1.5 border border-borderline">
                      <span className="text-ink font-semibold">{v.version}</span>
                      <span className="text-muted">{v.item_count} items</span>
                      <span className="text-muted/80">sha:{v.content_hash.slice(0, 8)}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <form onSubmit={createPrompt} className="lg:col-span-5 panel p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink flex items-center gap-1.5">
              <Plus className="h-4 w-4 text-accent-violet" /> Create Prompt Template
            </h2>
            <div className="grid grid-cols-3 gap-2">
              <div className="col-span-2">
                <label className="block text-xs text-muted mb-1">Name</label>
                <input required value={ptName} onChange={(e) => setPtName(e.target.value)} className="input-field" placeholder="Strict Citation QA" />
              </div>
              <div>
                <label className="block text-xs text-muted mb-1">Version</label>
                <input required value={ptVer} onChange={(e) => setPtVer(e.target.value)} className="input-field font-mono" />
              </div>
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">System Prompt</label>
              <textarea rows={3} value={ptSys} onChange={(e) => setPtSys(e.target.value)} className="input-field text-xs" />
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">User Template (supports {"{context}"}, {"{prompt}"})</label>
              <textarea required rows={3} value={ptTpl} onChange={(e) => setPtTpl(e.target.value)} className="input-field text-xs font-mono" />
            </div>
            <button type="submit" className="btn-primary w-full text-xs">Save Prompt Version</button>
          </form>

          <div className="lg:col-span-7 space-y-4">
            {prompts.map((p) => (
              <div key={p.id} className="panel p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-sm text-ink">{p.name}</span>
                    {p.is_demo && <Badge tone="amber">DEMO</Badge>}
                  </div>
                  <Badge tone="slate">{p.versions.length} versions</Badge>
                </div>
                <div className="space-y-2">
                  {p.versions.map((v) => (
                    <div key={v.id} className="rounded-lg bg-canvas border border-borderline p-3 text-xs space-y-1.5">
                      <div className="flex items-center justify-between font-mono">
                        <Badge tone="violet">{v.version}</Badge>
                        <span className="text-[10px] text-muted">hash:{v.content_hash.slice(0, 8)}</span>
                      </div>
                      <div className="text-muted"><strong className="text-ink">System:</strong> {v.system_prompt}</div>
                      <div className="text-muted font-mono text-[11px] whitespace-pre-wrap">{v.user_template}</div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <ToastBanner toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
