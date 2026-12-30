"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Clock, DollarSign, ShieldCheck, Star, TrendingDown, TrendingUp, Zap } from "lucide-react";
import { apiFetch, formatPct, formatUsd } from "@/lib/api";
import type { BenchmarkModel } from "@/lib/types";
import { Badge, DemoBanner, ErrorState, LoadingState, PageHeader } from "@/components/ui";

const SERIES_COLORS = ["#7c6af6", "#3b82f6", "#22c55e", "#f59e0b", "#ec4899", "#06b6d4"];

export default function BenchmarksPage() {
  const [models, setModels] = useState<BenchmarkModel[]>([]);
  const [driftSeries, setDriftSeries] = useState<Record<string, Array<{ date: string; accuracy: number; hallucination_rate: number }>>>({});
  const [insights, setInsights] = useState<string[]>([]);
  const [containsDemo, setContainsDemo] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Recommender criteria weights
  const [wAcc, setWAcc] = useState(0.4);
  const [wHal, setWHal] = useState(0.25);
  const [wLat, setWLat] = useState(0.2);
  const [wCost, setWCost] = useState(0.15);
  const [ranked, setRanked] = useState<BenchmarkModel[]>([]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const lb = await apiFetch<{
        models: BenchmarkModel[];
        contains_demo_data: boolean;
        drift_series: typeof driftSeries;
        insights: string[];
      }>("/benchmarks/leaderboard");
      setModels(lb.models);
      setContainsDemo(lb.contains_demo_data);
      setDriftSeries(lb.drift_series);
      setInsights(lb.insights);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load benchmarks.");
    } finally {
      setLoading(false);
    }
  }, []);

  const runRecommend = useCallback(async () => {
    try {
      const res = await apiFetch<BenchmarkModel[]>("/benchmarks/recommend", {
        method: "POST",
        body: JSON.stringify({ accuracy: wAcc, hallucination_safety: wHal, latency: wLat, cost: wCost }),
      });
      setRanked(res);
    } catch {
      // handled by main load error state
    }
  }, [wAcc, wHal, wLat, wCost]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (models.length) runRecommend();
  }, [models, runRecommend]);

  if (loading) return <LoadingState label="Computing leaderboard and drift telemetry..." />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  const maxLat = Math.max(...models.map((m) => m.avg_latency_ms || 1), 1);
  const maxCost = Math.max(...models.map((m) => m.avg_cost_usd || 0.0001), 0.0001);

  // Merge drift series into index-aligned points for Recharts LineChart
  const modelNames = Object.keys(driftSeries).slice(0, 5);
  const maxLen = Math.max(...modelNames.map((n) => driftSeries[n]?.length || 0), 0);
  const driftChartData = Array.from({ length: maxLen }, (_, idx) => {
    const pt: Record<string, string | number> = { step: `R${idx + 1}` };
    for (const n of modelNames) {
      const item = driftSeries[n][idx];
      if (item) pt[n] = item.accuracy;
    }
    return pt;
  });

  const displayList = ranked.length ? ranked : models;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Model Performance Benchmarks & Drift"
        description="Compare accuracy, precision/recall/F1, latency, throughput, token cost, drift alerts, and weighted model recommendations."
      />

      {containsDemo && <DemoBanner compact />}

      {/* VoiceWatch AI-inspired Horizontal Comparison Bars */}
      <div className="panel p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-borderline">
          <div>
            <h2 className="text-base font-semibold text-ink">Research Leaderboard</h2>
            <p className="text-xs text-muted">Ranked by your weighted recommendation criteria below</p>
          </div>
          <Badge tone={containsDemo ? "amber" : "emerald"}>{containsDemo ? "Demo Data" : "Live Data"}</Badge>
        </div>

        <div className="space-y-3">
          {displayList.length === 0 ? (
            <div className="rounded-xl border border-dashed border-borderline bg-canvas/50 p-10 text-center space-y-2">
              <div className="text-sm font-semibold text-ink">No live benchmark runs recorded yet</div>
              <p className="text-xs text-muted max-w-md mx-auto">
                Configure a free Gemini, Groq, or OpenRouter API key in Settings and execute an experiment to populate real leaderboard rankings, drift curves, and recommendations.
              </p>
              <a href="/settings" className="btn-primary text-xs mt-2 inline-flex">Configure API Keys</a>
            </div>
          ) : (
            displayList.map((m) => {
            const latPct = Math.round(((m.avg_latency_ms || 0) / maxLat) * 100);
            const costPct = Math.round(((m.avg_cost_usd || 0) / maxCost) * 100);
            const accVal = m.accuracy || 0;
            const faithVal = m.faithfulness || 0;
            return (
              <div
                key={m.model_db_id}
                className={`relative rounded-xl border p-4 transition ${
                  m.recommended
                    ? "bg-accent-blue/10 border-accent-blue/60"
                    : "bg-canvas border-borderline hover:border-muted/50"
                }`}
              >
                {m.recommended && (
                  <div className="absolute -top-2.5 right-4">
                    <Badge tone="blue" className="bg-accent-blue text-white border-accent-blue">
                      <Star className="h-3 w-3 fill-white" /> Recommended
                    </Badge>
                  </div>
                )}

                <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-center">
                  <div className="lg:col-span-3">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs text-muted">#{m.rank ?? "—"}</span>
                      <span className="font-semibold text-ink text-sm">{m.model_name}</span>
                      {m.drift_status === "degrading" && (
                        <Badge tone="rose" className="text-[9px]"><TrendingDown className="h-2.5 w-2.5" /> Drift</Badge>
                      )}
                      {m.drift_status === "improving" && (
                        <Badge tone="emerald" className="text-[9px]"><TrendingUp className="h-2.5 w-2.5" /> Up</Badge>
                      )}
                    </div>
                    <div className="text-[11px] text-muted mt-0.5">{m.provider_name} • v{m.version}</div>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 lg:contents">
                    <MetricBar icon={<Zap className="h-3 w-3 text-sky-400" />} label="Latency" value={`${m.avg_latency_ms?.toFixed(0) ?? 0}ms`} pct={latPct} color="bg-sky-500" />
                    <MetricBar icon={<DollarSign className="h-3 w-3 text-blue-400" />} label="Cost/run" value={formatUsd(m.avg_cost_usd, 5)} pct={costPct} color="bg-blue-500" />
                    <MetricBar icon={<Star className="h-3 w-3 text-amber-400" />} label="Accuracy" value={formatPct(accVal)} pct={accVal} color="bg-accent-violet" />
                    <MetricBar icon={<ShieldCheck className="h-3 w-3 text-emerald-400" />} label="Faithful." value={formatPct(faithVal)} pct={faithVal} color="bg-emerald-500" />
                  </div>

                  <div className="lg:col-span-1 text-right font-mono">
                    <div className="text-[10px] text-muted font-sans">Score</div>
                    <div className="text-sm font-semibold text-ink">{m.composite_score?.toFixed(1) ?? "—"}</div>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted mt-3 pt-2.5 border-t border-borderline/60">
                  <span>Best for: <span className="text-ink/90">{m.best_for}</span></span>
                  <span className="font-mono flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span>P/R/F1: {formatPct(m.precision, 0)}/{formatPct(m.recall, 0)}/{formatPct(m.f1_score, 0)}</span>
                    <span>Halluc: {formatPct(m.hallucination_rate)}</span>
                    <span><Clock className="h-3 w-3 inline" /> {m.throughput_rps?.toFixed(2) ?? 0} rps</span>
                  </span>
                </div>
              </div>
            );
          })
          )}
        </div>

        {insights.length > 0 && (
          <div className="rounded-xl border border-borderline bg-elevated/50 p-4 space-y-1.5">
            <div className="text-xs font-semibold text-ink flex items-center gap-1.5">
              <Zap className="h-3.5 w-3.5 text-accent-violet" /> Benchmark Insights
            </div>
            <ul className="text-xs text-muted space-y-1 list-disc list-inside">
              {insights.map((line, i) => (
                <li key={i}>{line}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Weighted Model Recommendation Sliders */}
      <div className="panel p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-ink">Configurable Model Recommendation Criteria</h2>
            <p className="text-xs text-muted">Tune priorities to dynamically re-rank the leaderboard above</p>
          </div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5 text-xs">
          <WeightSlider label="Accuracy" value={wAcc} onChange={setWAcc} />
          <WeightSlider label="Hallucination Safety" value={wHal} onChange={setWHal} />
          <WeightSlider label="Low Latency" value={wLat} onChange={setWLat} />
          <WeightSlider label="Cost Efficiency" value={wCost} onChange={setWCost} />
        </div>
      </div>

      {/* Interactive Recharts Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-ink mb-1">Model Drift Monitoring (Accuracy %)</h3>
          <p className="text-xs text-muted mb-4">Historical run progression across model versions</p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={driftChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(139,147,181,0.15)" />
                <XAxis dataKey="step" stroke="#8b93b5" fontSize={11} />
                <YAxis domain={[55, 100]} stroke="#8b93b5" fontSize={11} unit="%" />
                <Tooltip contentStyle={{ backgroundColor: "rgb(var(--bg-surface))", borderColor: "rgb(var(--border-subtle))", borderRadius: 12, fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {modelNames.map((n, idx) => (
                  <Line key={n} type="monotone" dataKey={n} stroke={SERIES_COLORS[idx % SERIES_COLORS.length]} strokeWidth={2} dot={{ r: 3 }} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-ink mb-1">Accuracy vs. Hallucination Rate (%)</h3>
          <p className="text-xs text-muted mb-4">Side-by-side quality and reliability distribution</p>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={models}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(139,147,181,0.15)" />
                <XAxis dataKey="model_name" stroke="#8b93b5" fontSize={10} interval={0} angle={-12} textAnchor="end" height={50} />
                <YAxis stroke="#8b93b5" fontSize={11} unit="%" />
                <Tooltip contentStyle={{ backgroundColor: "rgb(var(--bg-surface))", borderColor: "rgb(var(--border-subtle))", borderRadius: 12, fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="accuracy" name="Accuracy %" fill="#7c6af6" radius={[4, 4, 0, 0]} />
                <Bar dataKey="hallucination_rate" name="Hallucination %" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}

function MetricBar({
  icon,
  label,
  value,
  pct,
  color,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  pct: number;
  color: string;
}) {
  return (
    <div className="lg:col-span-2 space-y-1">
      <div className="flex items-center justify-between text-[11px]">
        <span className="flex items-center gap-1 text-muted">{icon}{label}</span>
        <span className="font-mono text-ink font-medium">{value}</span>
      </div>
      <div className="h-1.5 rounded-full bg-elevated overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.max(4, Math.min(100, pct))}%` }} />
      </div>
    </div>
  );
}

function WeightSlider({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <div>
      <div className="flex justify-between mb-1">
        <span className="text-muted font-medium">{label}</span>
        <span className="font-mono text-ink">{Math.round(value * 100)}%</span>
      </div>
      <input
        type="range"
        min={0}
        max={1}
        step={0.05}
        value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        className="w-full accent-accent-violet"
      />
    </div>
  );
}
