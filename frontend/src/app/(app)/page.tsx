"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import {
  Activity,
  BarChart3,
  Box,
  ChevronDown,
  ChevronRight,
  Coins,
  Database,
  FileText,
  FlaskConical,
  GitCompare,
  KeyRound,
  PieChart as PieChartIcon,
  Plus,
  RefreshCw,
  Sparkles,
  Target,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, formatPct, formatRelativeTime, formatUsd } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AIModel, BenchmarkModel, DashboardOverview, DashboardSeriesRow } from "@/lib/types";
import { Badge, DemoBanner, ErrorState } from "@/components/ui";
import { RadialGauge } from "@/components/RadialGauge";
import { ExpandedTrendPanel, SparkBars } from "@/components/RunTrendChart";

// Palette matched closely to the reference 2027 frosted glass dashboard
const CHART_COLORS = ["#60a5fa", "#a855f7", "#ec4899", "#22d3ee", "#34d399", "#f59e0b"];

interface UsageResponse {
  summary_by_provider: Array<{
    provider: string;
    calls: number;
    input_tokens: number;
    output_tokens: number;
    cost_usd: number;
  }>;
  entries: Array<{
    id: string;
    provider_name: string;
    model_id: string;
    endpoint: string;
    input_tokens: number;
    output_tokens: number;
    latency_ms: number;
    estimated_cost_usd: number;
    status: string;
    created_at: string;
  }>;
}

const TOOLTIP_STYLE = {
  backgroundColor: "rgb(var(--bg-surface))",
  border: "1px solid var(--glass-border)",
  borderRadius: 12,
  fontSize: 12,
  color: "rgb(var(--text-primary))",
  boxShadow: "0 12px 32px rgba(0, 0, 0, 0.35)",
};

function MiniSparkline({ data, color }: { data: number[]; color: string }) {
  if (!data || data.length < 2) {
    return <div className="h-9 w-full mt-2 border-b border-dashed border-current/15 opacity-40" />;
  }
  const min = Math.min(...data);
  const max = Math.max(...data);
  const span = max - min || 1;
  const pts = data.map((v, i) => {
    const x = (i / (data.length - 1)) * 100;
    const y = 30 - ((v - min) / span) * 24;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const areaPath = `M0,34 L${pts.join(" L")} L100,34 Z`;
  const linePath = `M${pts.join(" L")}`;
  const gradId = `sp-${color.replace("#", "")}`;
  return (
    <svg viewBox="0 0 100 34" preserveAspectRatio="none" className="h-9 w-full mt-2 overflow-visible">
      <defs>
        <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity={0.38} />
          <stop offset="100%" stopColor={color} stopOpacity={0} />
        </linearGradient>
      </defs>
      <path d={areaPath} fill={`url(#${gradId})`} />
      <path d={linePath} fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function BentoSkeleton() {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3.5 sm:gap-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="bento-skeleton h-[132px] rounded-[18px]" />
        ))}
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
        <div className="lg:col-span-8 bento-skeleton h-[320px] rounded-[18px]" />
        <div className="lg:col-span-4 bento-skeleton h-[320px] rounded-[18px]" />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
        <div className="lg:col-span-5 bento-skeleton h-[260px] rounded-[18px]" />
        <div className="lg:col-span-4 bento-skeleton h-[260px] rounded-[18px]" />
        <div className="lg:col-span-3 bento-skeleton h-[260px] rounded-[18px]" />
      </div>
    </div>
  );
}

export default function DashboardPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [range, setRange] = useState<"7D" | "30D" | "90D" | "1Y">("30D");
  const [chartTab, setChartTab] = useState<"primary" | "tokens" | "latency">("primary");
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [models, setModels] = useState<AIModel[]>([]);
  const [lbModels, setLbModels] = useState<BenchmarkModel[]>([]);
  const [usage, setUsage] = useState<UsageResponse>({ summary_by_provider: [], entries: [] });
  const [driftSeries, setDriftSeries] = useState<
    Record<string, Array<{ date: string; accuracy: number; hallucination_rate: number; latency_ms?: number | null; cost_usd?: number }>>
  >({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [greetingInfo, setGreetingInfo] = useState({ greet: "Welcome back", dateStr: "" });

  useEffect(() => {
    const now = new Date();
    const hr = now.getHours();
    const greet = hr < 12 ? "Good morning" : hr < 17 ? "Good afternoon" : "Good evening";
    const dateStr = now.toLocaleDateString("en-US", { weekday: "long", day: "numeric", month: "long" });
    setGreetingInfo({ greet, dateStr });
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, mList, lb, usg] = await Promise.all([
        apiFetch<DashboardOverview>("/dashboard/overview"),
        apiFetch<AIModel[]>("/models"),
        apiFetch<{ models: BenchmarkModel[]; drift_series: typeof driftSeries }>("/benchmarks/leaderboard"),
        apiFetch<UsageResponse>("/admin/usage?limit=200"),
      ]);
      setData(ov);
      setModels(mList);
      setLbModels(lb.models);
      setDriftSeries(lb.drift_series || {});
      setUsage(usg || { summary_by_provider: [], entries: [] });
      if (ov.series.length > 0 && !expandedId) setExpandedId(ov.series[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const kpis = data?.kpis;
  const firstName = user?.full_name ? user.full_name.split(" ")[0] : "Researcher";

  // 1. Live time-series points from real experiment drift or API calls
  const filteredUsage = useMemo(() => {
    const daysMap = { "7D": 7, "30D": 30, "90D": 90, "1Y": 365 };
    const cutoff = Date.now() - daysMap[range] * 86_400_000;
    const within = usage.entries.filter((u) => {
      const t = Date.parse(u.created_at);
      return Number.isNaN(t) ? true : t >= cutoff;
    });
    return within.length > 0 ? within : usage.entries;
  }, [usage.entries, range]);

  const allExpPts = useMemo(() => {
    const out: Array<{ date: string; accuracy: number; hallucination_rate: number; latency_ms?: number | null }> = [];
    Object.values(driftSeries).forEach((pts) => pts.forEach((p) => out.push(p)));
    return out;
  }, [driftSeries]);

  const maxExpLat = Math.max(...allExpPts.map((p) => p.latency_ms || 0), 1);

  const expLineData = allExpPts.slice(-14).map((pt, i) => ({
    label: pt.date || `R${i + 1}`,
    Accuracy: pt.accuracy,
    Reliability: Math.max(0, Math.round(100 - (pt.hallucination_rate || 0))),
    SpeedScore: pt.latency_ms ? Math.max(5, Math.round(100 - (pt.latency_ms / maxExpLat) * 65)) : null,
  }));

  const usageLineData = [...filteredUsage]
    .reverse()
    .slice(-18)
    .map((u, i) => ({
      label: `#${i + 1}`,
      model: u.model_id.split("/").pop() || u.model_id,
      LatencyMs: Math.round(u.latency_ms || 0),
      Tokens: (u.input_tokens || 0) + (u.output_tokens || 0),
      Cost: Number((u.estimated_cost_usd || 0).toFixed(5)),
    }));

  // Sparklines for the 4 top KPI cards (100% real sequences)
  const runSpark = allExpPts.slice(-10).map((p) => p.accuracy);
  const latencySpark = usageLineData.slice(-10).map((p) => p.LatencyMs);
  const tokenSpark = usageLineData.slice(-10).map((p) => p.Tokens);
  const costSpark = usageLineData.slice(-10).map((p) => p.Cost * 10000);

  // 2. Provider share breakdown (real /admin/usage)
  const providerRows = usage.summary_by_provider
    .map((p) => ({
      name: p.provider,
      calls: p.calls,
      tokens: (p.input_tokens || 0) + (p.output_tokens || 0),
      cost: p.cost_usd || 0,
      value: (p.input_tokens || 0) + (p.output_tokens || 0) > 0 ? (p.input_tokens || 0) + (p.output_tokens || 0) : p.calls,
    }))
    .filter((x) => x.value > 0)
    .sort((a, b) => b.value - a.value);

  const totalProviderValue = providerRows.reduce((s, r) => s + r.value, 0) || 1;
  const totalProviderTokens = providerRows.reduce((s, r) => s + r.tokens, 0);

  // 3. Real API Success Rate for the glowing radial ring card ("Today / Live Telemetry")
  const totalCalls = usage.entries.length;
  const okCount = usage.entries.filter((u) => u.status === "success").length;
  const errCount = totalCalls - okCount;
  const successRate = totalCalls > 0 ? Math.round((okCount / totalCalls) * 100) : null;
  const ringValue =
    kpis?.avg_accuracy !== null && kpis?.avg_accuracy !== undefined
      ? Math.round(kpis.avg_accuracy)
      : successRate;
  const ringLabel =
    kpis?.avg_accuracy !== null && kpis?.avg_accuracy !== undefined
      ? "avg accuracy"
      : "success rate";

  // 4. Bar Chart: Per-Model Latency & Tokens
  const byModelMap: Record<string, { name: string; latSum: number; latN: number; tokens: number; calls: number }> = {};
  for (const u of usage.entries) {
    const short = u.model_id.split("/").pop()?.slice(0, 16) || u.model_id;
    const entry = (byModelMap[short] ||= { name: short, latSum: 0, latN: 0, tokens: 0, calls: 0 });
    entry.calls += 1;
    entry.tokens += (u.input_tokens || 0) + (u.output_tokens || 0);
    if (u.latency_ms && u.latency_ms > 0) {
      entry.latSum += u.latency_ms;
      entry.latN += 1;
    }
  }
  const barChartData =
    lbModels.length > 0
      ? lbModels.map((m) => ({
          name: m.model_name.slice(0, 14),
          LatencyMs: Math.round(m.avg_latency_ms || 0),
          Tokens: m.total_tokens || 0,
        }))
      : Object.values(byModelMap).map((m) => ({
          name: m.name,
          LatencyMs: m.latN ? Math.round(m.latSum / m.latN) : 0,
          Tokens: m.tokens,
        }));

  // Mini bars for the "Today / Live Telemetry" card bottom sparkline
  const miniBarValues = usageLineData.slice(-16).map((d) => d.LatencyMs);
  const miniBarMax = Math.max(...miniBarValues, 1);

  const activityMeta = (action: string) => {
    if (action.includes("comparison")) return { icon: GitCompare, bg: "bg-indigo-500/20 text-indigo-500 dark:text-indigo-300", label: "Model Comparison", tone: "violet" as const };
    if (action.includes("experiment")) return { icon: FlaskConical, bg: "bg-cyan-500/20 text-cyan-600 dark:text-cyan-300", label: "Experiment Event", tone: "blue" as const };
    if (action.includes("report")) return { icon: FileText, bg: "bg-amber-500/20 text-amber-600 dark:text-amber-300", label: "Report Generated", tone: "amber" as const };
    if (action.includes("dataset") || action.includes("rag")) return { icon: Database, bg: "bg-fuchsia-500/20 text-fuchsia-600 dark:text-fuchsia-300", label: "Knowledge Updated", tone: "violet" as const };
    return { icon: Sparkles, bg: "bg-emerald-500/20 text-emerald-600 dark:text-emerald-300", label: action, tone: "emerald" as const };
  };

  const popularModelCards = models.slice(0, 4).map((m) => ({
    model: m,
    stat: lbModels.find((x) => x.model_db_id === m.id),
  }));

  const rangeLabel: Record<typeof range, string> = {
    "7D": "7 days",
    "30D": "30 days",
    "90D": "90 days",
    "1Y": "1 year",
  };

  return (
    <div className="space-y-5 sm:space-y-6">
      {/* Greeting Header Row — mirrors Starloom top header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 sm:gap-4">
        <div className="min-w-0">
          <h1 className="text-xl sm:text-[28px] font-bold tracking-tight text-ink flex items-center gap-2 truncate">
            <Sparkles className="h-5 w-5 sm:h-6 sm:w-6 text-indigo-400 shrink-0" />
            <span className="truncate">
              {greetingInfo.greet}, {firstName}
            </span>
          </h1>
          <p className="text-xs sm:text-[13px] text-muted mt-1">
            {greetingInfo.dateStr ? `${greetingInfo.dateStr} · ` : ""}
            {data
              ? `${data.live_providers_configured} live provider${data.live_providers_configured === 1 ? "" : "s"} active · ${totalCalls} tracked API call${totalCalls === 1 ? "" : "s"}`
              : "Loading live research telemetry..."}
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <div className="panel inline-flex items-center rounded-xl p-1 gap-0.5">
            {(["7D", "30D", "90D", "1Y"] as const).map((r) => (
              <button
                key={r}
                onClick={() => setRange(r)}
                className={`px-2.5 sm:px-3 py-1 rounded-lg text-xs font-semibold transition ${
                  range === r
                    ? "bg-gradient-to-r from-indigo-500/80 to-violet-500/80 text-white shadow-sm"
                    : "text-muted hover:text-ink"
                }`}
              >
                {r}
              </button>
            ))}
          </div>
          <button onClick={load} className="btn-ghost p-2 rounded-xl" title="Refresh live data">
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin text-indigo-400" : ""}`} />
          </button>
          <Link href="/experiments" className="btn-primary py-2 px-3.5 text-xs rounded-xl">
            <Plus className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">New Experiment</span>
            <span className="sm:hidden">New</span>
          </Link>
        </div>
      </div>

      {data?.contains_demo_data && <DemoBanner />}

      {data && data.live_providers_configured === 0 && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-2xl border border-indigo-400/35 bg-indigo-500/12 px-4 py-3 text-xs text-ink backdrop-blur-xl">
          <div className="flex items-center gap-2.5">
            <KeyRound className="h-4 w-4 text-indigo-400 shrink-0" />
            <span>
              <strong>Live Data Mode:</strong> All metrics &amp; charts come directly from your database. Add a{" "}
              <span className="font-mono font-semibold">GEMINI_API_KEY</span>,{" "}
              <span className="font-mono font-semibold">GROQ_API_KEY</span>, or{" "}
              <span className="font-mono font-semibold">OPENROUTER_API_KEY</span> in Settings.
            </span>
          </div>
          <Link href="/settings" className="btn-primary py-1.5 px-3.5 text-xs shrink-0">
            Configure API Keys
          </Link>
        </div>
      )}

      {error && <ErrorState message={error} onRetry={load} />}
      {loading && !data && <BentoSkeleton />}

      {data && kpis && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28 }}
          className="space-y-5"
        >
          {/* ROW 1: 4 Signature Tinted Glass KPI Cards with Bottom Mini-Sparklines */}
          <div className="grid grid-cols-2 xl:grid-cols-4 gap-3.5 sm:gap-4">
            <TintedKpi
              variant="kpi-blue"
              icon={<FlaskConical className="h-4 w-4 text-indigo-500 dark:text-indigo-300" />}
              label="Total Experiments"
              badge={`${kpis.total_runs} runs`}
              badgeTone="bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 border-indigo-400/30"
              value={String(kpis.total_experiments)}
              sub={`${models.length} models in catalog`}
              spark={runSpark.length >= 2 ? runSpark : tokenSpark}
              sparkColor="#818cf8"
            />
            <TintedKpi
              variant="kpi-violet"
              icon={<Box className="h-4 w-4 text-cyan-600 dark:text-cyan-300" />}
              label="Models Evaluated"
              badge={`${data.live_providers_configured} live`}
              badgeTone="bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-400/30"
              value={String(kpis.models_evaluated)}
              sub={`${kpis.total_tokens.toLocaleString()} tokens used`}
              spark={tokenSpark}
              sparkColor="#22d3ee"
            />
            <TintedKpi
              variant="kpi-emerald"
              icon={<Target className="h-4 w-4 text-emerald-600 dark:text-emerald-300" />}
              label="Avg Accuracy"
              badge={kpis.avg_accuracy !== null ? "verified" : "pending"}
              badgeTone="bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-400/30"
              value={formatPct(kpis.avg_accuracy)}
              sub={`Hallucination: ${formatPct(kpis.hallucination_rate)}`}
              spark={runSpark}
              sparkColor="#34d399"
            />
            <TintedKpi
              variant="kpi-fuchsia"
              icon={<Coins className="h-4 w-4 text-fuchsia-600 dark:text-fuchsia-300" />}
              label="API Expenditure"
              badge={kpis.avg_latency_ms ? `${kpis.avg_latency_ms.toFixed(0)}ms` : "—"}
              badgeTone="bg-fuchsia-500/15 text-fuchsia-700 dark:text-fuchsia-300 border-fuchsia-400/30"
              value={formatUsd(kpis.estimated_cost_usd, 4)}
              sub={`${kpis.reports_count} PDF reports`}
              spark={costSpark.length >= 2 ? costSpark : latencySpark}
              sparkColor="#e879f9"
            />
          </div>

          {/* ROW 2: 8-col Main Glowing Area/Line Chart + 4-col "Live Telemetry / Today" Radial Card */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
            <div className="lg:col-span-8 panel p-4 sm:p-5 flex flex-col">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 mb-4">
                <div>
                  <h2 className="text-[15px] font-semibold text-ink flex items-center gap-2">
                    <span>
                      {expLineData.length > 0 && chartTab === "primary"
                        ? "Performance Overview"
                        : chartTab === "tokens"
                        ? "Token Consumption Trend"
                        : "Live API Telemetry"}
                    </span>
                    <Badge tone="blue">
                      <TrendingUp className="h-3 w-3" /> Live DB
                    </Badge>
                  </h2>
                  <p className="text-xs text-muted mt-0.5">
                    Last {rangeLabel[range]} · Real PostgreSQL metrics
                  </p>
                </div>

                <div className="inline-flex items-center rounded-xl bg-elevated/70 border border-borderline/60 p-0.5 self-start sm:self-auto">
                  {(
                    [
                      { id: "primary", label: expLineData.length > 0 ? "Accuracy" : "Latency" },
                      { id: "tokens", label: "Tokens" },
                      { id: "latency", label: "Combined" },
                    ] as const
                  ).map((t) => (
                    <button
                      key={t.id}
                      onClick={() => setChartTab(t.id)}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition ${
                        chartTab === t.id
                          ? "bg-surface text-ink shadow-sm border border-borderline/60"
                          : "text-muted hover:text-ink"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>
              </div>

              {expLineData.length > 0 && chartTab === "primary" ? (
                <div className="h-[230px] sm:h-[270px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={expLineData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" vertical={false} />
                      <XAxis dataKey="label" stroke="#929abc" fontSize={11} axisLine={false} tickLine={false} />
                      <YAxis domain={[0, 100]} stroke="#929abc" fontSize={11} unit="%" axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={TOOLTIP_STYLE} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Line type="monotone" dataKey="Accuracy" stroke="#60a5fa" strokeWidth={2.6} dot={{ r: 3.5, fill: "#60a5fa" }} />
                      <Line type="monotone" dataKey="Reliability" stroke="#c084fc" strokeWidth={2.4} dot={{ r: 3, fill: "#c084fc" }} />
                      <Line type="monotone" dataKey="SpeedScore" name="Speed Score" stroke="#34d399" strokeWidth={2.2} dot={{ r: 2.5, fill: "#34d399" }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : usageLineData.length > 0 ? (
                <div className="h-[230px] sm:h-[270px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={usageLineData}>
                      <defs>
                        <linearGradient id="latGlow" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#60a5fa" stopOpacity={0.48} />
                          <stop offset="65%" stopColor="#6366f1" stopOpacity={0.14} />
                          <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
                        </linearGradient>
                        <linearGradient id="tokGlow" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#c084fc" stopOpacity={0.44} />
                          <stop offset="65%" stopColor="#d946ef" stopOpacity={0.12} />
                          <stop offset="95%" stopColor="#d946ef" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" vertical={false} />
                      <XAxis dataKey="label" stroke="#929abc" fontSize={11} axisLine={false} tickLine={false} />
                      <YAxis stroke="#929abc" fontSize={11} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={TOOLTIP_STYLE} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      {(chartTab === "primary" || chartTab === "latency") && (
                        <Area
                          type="monotone"
                          dataKey="LatencyMs"
                          name="Latency (ms)"
                          stroke="#60a5fa"
                          fill="url(#latGlow)"
                          strokeWidth={2.5}
                          activeDot={{ r: 5, fill: "#60a5fa", stroke: "#fff", strokeWidth: 1.5 }}
                        />
                      )}
                      {(chartTab === "tokens" || chartTab === "latency") && (
                        <Area
                          type="monotone"
                          dataKey="Tokens"
                          name="Tokens Used"
                          stroke="#c084fc"
                          fill="url(#tokGlow)"
                          strokeWidth={2.5}
                          activeDot={{ r: 5, fill: "#c084fc", stroke: "#fff", strokeWidth: 1.5 }}
                        />
                      )}
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyChart
                  prompt="Run a live Model Comparison or Experiment to plot real glowing trend curves."
                  href="/compare"
                  cta="Run First Comparison →"
                />
              )}
            </div>

            {/* Right 4-col "Today / Live Telemetry" Card — mirrors Starloom ring card */}
            <div className="lg:col-span-4 panel p-4 sm:p-5 flex flex-col justify-between gap-4">
              <div className="flex items-start justify-between">
                <div>
                  <h2 className="text-[15px] font-semibold text-ink">Live Telemetry</h2>
                  <p className="text-xs text-muted mt-0.5">{greetingInfo.dateStr || "Real-time snapshot"}</p>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/35 bg-emerald-500/12 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-600 dark:text-emerald-300">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  Live
                </span>
              </div>

              <div className="flex items-center justify-between gap-4 my-1">
                <RadialGauge
                  value={ringValue}
                  size={124}
                  strokeWidth={11}
                  label={ringLabel}
                  colorFrom="#60a5fa"
                  colorTo="#34d399"
                />

                <div className="flex-1 min-w-0 space-y-2.5 text-xs">
                  <StatDotRow color="bg-sky-400" label="Avg Latency" value={kpis.avg_latency_ms ? `${kpis.avg_latency_ms.toFixed(0)}ms` : "—"} />
                  <StatDotRow color="bg-emerald-400" label="Hallucination" value={formatPct(kpis.hallucination_rate)} />
                  <StatDotRow color="bg-violet-400" label="Total Tokens" value={kpis.total_tokens.toLocaleString()} />
                  <StatDotRow color="bg-fuchsia-400" label="PDF Reports" value={String(kpis.reports_count)} />
                </div>
              </div>

              {/* Bottom Mini Bar Activity Sparkline */}
              <div>
                <div className="flex items-center justify-between text-[11px] text-muted mb-2">
                  <span>Latency per call</span>
                  <span className="font-mono">{miniBarValues.length > 0 ? `${miniBarValues.length} recent` : "no calls yet"}</span>
                </div>
                <div className="h-9 flex items-end gap-1">
                  {miniBarValues.length > 0
                    ? miniBarValues.map((v, i) => {
                        const pct = Math.max(14, Math.round((v / miniBarMax) * 100));
                        return (
                          <div
                            key={i}
                            className="flex-1 rounded-t-sm bg-gradient-to-t from-indigo-500/80 via-violet-400/90 to-fuchsia-400"
                            style={{ height: `${pct}%`, opacity: 0.45 + (i / miniBarValues.length) * 0.55 }}
                            title={`${v}ms`}
                          />
                        );
                      })
                    : Array.from({ length: 14 }).map((_, i) => (
                        <div key={i} className="flex-1 rounded-t-sm bg-borderline/40" style={{ height: "20%" }} />
                      ))}
                </div>
              </div>
            </div>
          </div>

          {/* ROW 3: 3-Column Bento Row (Recent Activity + Usage by Provider Bars + AI Call Summary) */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
            {/* Recent Activity (mirrors Recent orders) */}
            <div className="lg:col-span-5 panel p-4 sm:p-5 flex flex-col">
              <div className="flex items-center justify-between mb-3.5">
                <div>
                  <h2 className="text-[15px] font-semibold text-ink">Recent Activity</h2>
                  <p className="text-[11px] text-muted">{data.activities.length} logged workspace events</p>
                </div>
                <Link href="/settings" className="text-xs font-medium text-indigo-500 dark:text-indigo-300 hover:underline">
                  View all →
                </Link>
              </div>
              {data.activities.length === 0 ? (
                <div className="flex-1 flex items-center justify-center text-xs text-muted text-center py-8">
                  Audit events appear here automatically as you compare models, upload PDFs, or run experiments.
                </div>
              ) : (
                <div className="space-y-2 overflow-y-auto max-h-[250px] pr-1">
                  {data.activities.slice(0, 6).map((a) => {
                    const meta = activityMeta(a.action);
                    const Icon = meta.icon;
                    return (
                      <div
                        key={a.id}
                        className="flex items-center gap-3 p-2.5 rounded-xl bg-white/[0.03] hover:bg-elevated/60 border border-borderline/40 transition"
                      >
                        <div className={`h-8 w-8 rounded-lg flex items-center justify-center shrink-0 ${meta.bg}`}>
                          <Icon className="h-4 w-4" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="text-xs font-semibold text-ink truncate">{meta.label}</div>
                          <div className="text-[11px] text-muted font-mono truncate">{a.action}</div>
                        </div>
                        <Badge tone={meta.tone} className="hidden sm:inline-flex">
                          {a.resource_type}
                        </Badge>
                        <span className="text-[10px] text-muted font-mono shrink-0">
                          {formatRelativeTime(a.created_at)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Usage by Provider (mirrors Revenue by region gradient bars) */}
            <div className="lg:col-span-4 panel p-4 sm:p-5 flex flex-col">
              <div className="mb-3.5">
                <h2 className="text-[15px] font-semibold text-ink">Usage by Provider</h2>
                <p className="text-[11px] text-muted">Share across live connected LLMs</p>
              </div>
              {providerRows.length === 0 ? (
                <div className="flex-1 flex items-center justify-center text-xs text-muted text-center py-8">
                  Run a comparison or evaluation to see live provider distribution.
                </div>
              ) : (
                <div className="space-y-3.5 flex-1 flex flex-col justify-center">
                  {providerRows.slice(0, 5).map((row, idx) => {
                    const pct = Math.round((row.value / totalProviderValue) * 100);
                    const gradList = [
                      "from-indigo-500 via-violet-500 to-fuchsia-500",
                      "from-sky-400 via-indigo-500 to-violet-500",
                      "from-fuchsia-500 via-pink-500 to-rose-400",
                      "from-cyan-400 via-teal-400 to-emerald-400",
                      "from-amber-400 via-orange-400 to-pink-500",
                    ];
                    return (
                      <div key={row.name} className="space-y-1.5">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-medium text-ink capitalize truncate">{row.name}</span>
                          <span className="font-mono font-semibold text-ink">
                            {pct}% <span className="text-[10px] text-muted font-normal">({row.calls} calls)</span>
                          </span>
                        </div>
                        <div className="h-2 w-full rounded-full bg-elevated/80 overflow-hidden">
                          <div
                            className={`h-full rounded-full bg-gradient-to-r ${gradList[idx % gradList.length]} transition-all duration-700`}
                            style={{ width: `${Math.max(4, pct)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* AI Calls Summary (mirrors AI assistant dark glass card) */}
            <div className="lg:col-span-3 panel p-4 sm:p-5 flex flex-col justify-between gap-4">
              <div className="flex items-center justify-between">
                <h2 className="text-[15px] font-semibold text-ink flex items-center gap-1.5">
                  <Activity className="h-4 w-4 text-fuchsia-400" />
                  AI Summary
                </h2>
                <Link href="/compare" className="text-muted hover:text-ink text-xs" title="Open Comparison Lab">
                  ↗
                </Link>
              </div>

              <div>
                <div className="text-[28px] font-bold font-mono text-ink leading-none tracking-tight">
                  {totalCalls.toLocaleString()}
                </div>
                <div className="text-[11px] text-muted mt-1">tracked live API requests</div>
              </div>

              <div className="grid grid-cols-3 gap-2 pt-3 border-t border-borderline/50">
                <div className="min-w-0">
                  <div className="text-[10px] text-muted truncate">Avg lat</div>
                  <div className="text-xs font-bold font-mono text-ink mt-0.5 truncate">
                    {kpis.avg_latency_ms ? `${kpis.avg_latency_ms.toFixed(0)}ms` : "—"}
                  </div>
                </div>
                <div className="min-w-0">
                  <div className="text-[10px] text-muted truncate">Cost</div>
                  <div className="text-xs font-bold font-mono text-ink mt-0.5 truncate">
                    {formatUsd(kpis.estimated_cost_usd, 3)}
                  </div>
                </div>
                <div className="min-w-0">
                  <div className="text-[10px] text-muted truncate">Success</div>
                  <div className="text-xs font-bold font-mono text-emerald-500 dark:text-emerald-400 mt-0.5 truncate">
                    {successRate !== null ? `${successRate}%` : "—"}
                  </div>
                </div>
              </div>

              <div className="space-y-1.5 pt-2 border-t border-borderline/40 text-[11px]">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-muted">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                    Success calls
                  </span>
                  <span className="font-mono font-semibold text-ink">{okCount}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-muted">
                    <span className="h-1.5 w-1.5 rounded-full bg-rose-400" />
                    Error calls
                  </span>
                  <span className="font-mono font-semibold text-ink">{errCount}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-muted">
                    <span className="h-1.5 w-1.5 rounded-full bg-cyan-400" />
                    Checks run
                  </span>
                  <span className="font-mono font-semibold text-ink">{kpis.hallucination_checks_count}</span>
                </div>
              </div>
            </div>
          </div>

          {/* ROW 4: Full Charts Suite — Donut ("Where Tokens Go") + Vibrant Bar Chart ("Model Latency & Tokens") */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
            {/* Donut Chart — mirrors Finance "Where the money goes" */}
            <div className="lg:col-span-5 panel p-4 sm:p-5 flex flex-col">
              <div className="mb-4">
                <h2 className="text-[15px] font-semibold text-ink flex items-center gap-2">
                  <PieChartIcon className="h-4 w-4 text-violet-400" />
                  Where Tokens Go
                </h2>
                <p className="text-[11px] text-muted">Token &amp; call breakdown by provider (Donut)</p>
              </div>
              {providerRows.length > 0 ? (
                <div className="flex flex-col sm:flex-row items-center gap-4 flex-1">
                  <div className="relative h-[190px] w-[190px] shrink-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={providerRows}
                          dataKey="value"
                          nameKey="name"
                          cx="50%"
                          cy="50%"
                          innerRadius={56}
                          outerRadius={82}
                          paddingAngle={3}
                          stroke="none"
                        >
                          {providerRows.map((_, i) => (
                            <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                          ))}
                        </Pie>
                        <Tooltip contentStyle={TOOLTIP_STYLE} />
                      </PieChart>
                    </ResponsiveContainer>
                    <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                      <span className="text-[10px] text-muted uppercase tracking-wider">Total</span>
                      <span className="text-base font-bold font-mono text-ink">
                        {totalProviderTokens > 0 ? totalProviderTokens.toLocaleString() : totalCalls}
                      </span>
                    </div>
                  </div>
                  <div className="flex-1 w-full space-y-2 text-xs">
                    {providerRows.slice(0, 5).map((r, i) => {
                      const pct = Math.round((r.value / totalProviderValue) * 100);
                      return (
                        <div key={r.name} className="flex items-center justify-between gap-2">
                          <span className="flex items-center gap-2 min-w-0">
                            <span
                              className="h-2.5 w-2.5 rounded-full shrink-0"
                              style={{ backgroundColor: CHART_COLORS[i % CHART_COLORS.length] }}
                            />
                            <span className="text-ink font-medium capitalize truncate">{r.name}</span>
                          </span>
                          <span className="font-mono text-ink shrink-0">
                            {r.tokens > 0 ? r.tokens.toLocaleString() : `${r.calls}x`}
                            <span className="text-muted ml-2 text-[11px]">{pct}%</span>
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : (
                <EmptyChart prompt="No provider usage recorded yet." href="/compare" cta="Compare Models →" />
              )}
            </div>

            {/* Bar Chart — mirrors Finance "AI cost by model" vibrant multi-color bars */}
            <div className="lg:col-span-7 panel p-4 sm:p-5 flex flex-col">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="text-[15px] font-semibold text-ink flex items-center gap-2">
                    <BarChart3 className="h-4 w-4 text-sky-400" />
                    Model Latency &amp; Tokens
                  </h2>
                  <p className="text-[11px] text-muted">Aggregated directly from live API calls (Bar Chart)</p>
                </div>
                <Link href="/benchmarks" className="text-xs font-medium text-indigo-500 dark:text-indigo-300 hover:underline">
                  Leaderboard →
                </Link>
              </div>
              {barChartData.length > 0 ? (
                <div className="h-[220px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={barChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" vertical={false} />
                      <XAxis dataKey="name" stroke="#929abc" fontSize={10.5} axisLine={false} tickLine={false} interval={0} angle={-10} textAnchor="end" height={42} />
                      <YAxis stroke="#929abc" fontSize={11} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={TOOLTIP_STYLE} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="LatencyMs" name="Avg Latency (ms)" fill="#60a5fa" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="Tokens" name="Total Tokens" fill="#c084fc" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyChart prompt="No model latency data yet." href="/compare" cta="Compare Models →" />
              )}
            </div>
          </div>

          {/* ROW 5: Popular Models Showcase (inspired by Products bento row) + Expandable Experiment Trends */}
          <div className="panel p-4 sm:p-5">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-[15px] font-semibold text-ink">Active Model Catalog</h2>
                <p className="text-[11px] text-muted">Real provider status &amp; latest benchmark scores</p>
              </div>
              <Link href="/compare" className="text-xs font-medium text-indigo-500 dark:text-indigo-300 hover:underline">
                Compare Side by Side →
              </Link>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
              {popularModelCards.map(({ model, stat }, idx) => {
                const wash = [
                  "from-indigo-500/18 to-blue-500/5 border-indigo-400/25",
                  "from-violet-500/18 to-fuchsia-500/5 border-violet-400/25",
                  "from-emerald-500/18 to-teal-500/5 border-emerald-400/25",
                  "from-cyan-500/18 to-sky-500/5 border-cyan-400/25",
                ][idx % 4];
                return (
                  <Link
                    key={model.id}
                    href="/compare"
                    className={`rounded-2xl border bg-gradient-to-br p-4 transition hover:-translate-y-0.5 hover:border-indigo-400/50 group ${wash}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="h-9 w-9 rounded-xl bg-surface/80 border border-borderline/60 flex items-center justify-center text-xs font-bold text-indigo-500 dark:text-indigo-300">
                        {model.family.slice(0, 2).toUpperCase()}
                      </div>
                      <Badge tone={model.availability === "live" ? "emerald" : "slate"}>
                        {model.availability === "live" ? "LIVE" : "KEY NEEDED"}
                      </Badge>
                    </div>
                    <div className="font-semibold text-sm text-ink mt-3 truncate group-hover:text-indigo-500 dark:group-hover:text-indigo-300">
                      {model.display_name}
                    </div>
                    <div className="flex items-center justify-between text-xs mt-1.5 font-mono">
                      <span className="text-muted font-sans text-[11px] truncate">{model.provider_name}</span>
                      <span className="text-emerald-600 dark:text-emerald-400 font-semibold">
                        {stat?.accuracy !== null && stat?.accuracy !== undefined ? `${stat.accuracy}%` : "—"}
                      </span>
                    </div>
                  </Link>
                );
              })}
            </div>
          </div>

          {data.series.length > 0 && (
            <div className="panel overflow-hidden">
              <div className="px-5 py-4 border-b border-borderline/60 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink">Experiment Run Trends</h2>
                <span className="text-xs font-mono text-muted">{data.series.length} tracked series</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs min-w-[540px]">
                  <thead>
                    <tr className="border-b border-borderline/60 text-[11px] text-muted bg-elevated/30">
                      <th className="py-3 pl-4 w-8"></th>
                      <th className="py-3 px-3">Model</th>
                      <th className="py-3 px-3">Benchmark</th>
                      <th className="py-3 px-3 text-right">Latest</th>
                      <th className="py-3 px-3">Trend</th>
                      <th className="py-3 pr-4 text-right">Runs</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-borderline/50">
                    {data.series.map((row: DashboardSeriesRow) => {
                      const isExpanded = expandedId === row.id;
                      const isPerf = row.experiment_type === "perf";
                      return (
                        <React.Fragment key={row.id}>
                          <tr onClick={() => setExpandedId(isExpanded ? null : row.id)} className="cursor-pointer hover:bg-elevated/35">
                            <td className="py-3 pl-4 text-muted">
                              {isExpanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                            </td>
                            <td className="py-3 px-3 font-medium text-ink">{row.model_name}</td>
                            <td className="py-3 px-3 text-muted">{row.benchmark}</td>
                            <td className="py-3 px-3 text-right font-mono font-semibold text-indigo-500 dark:text-indigo-300">
                              {row.latest_value}
                              {row.metric_unit}
                            </td>
                            <td className="py-3 px-3">
                              <SparkBars history={row.history} isPerf={isPerf} />
                            </td>
                            <td className="py-3 pr-4 text-right font-mono text-muted">{row.runs_count}</td>
                          </tr>
                          {isExpanded && (
                            <tr>
                              <td colSpan={6} className="p-0">
                                <ExpandedTrendPanel
                                  history={row.history}
                                  isPerf={isPerf}
                                  unit={row.metric_unit}
                                  latestValue={row.latest_value}
                                  meanValue={row.mean_value}
                                  minValue={row.min_value}
                                  maxValue={row.max_value}
                                  spread={row.spread}
                                  stdDev={row.std_dev}
                                  runsCount={row.runs_count}
                                  onOpenLatest={() => router.push(`/experiments?run=${row.latest_run_id}`)}
                                />
                              </td>
                            </tr>
                          )}
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </motion.div>
      )}
    </div>
  );
}

function TintedKpi({
  variant,
  icon,
  label,
  badge,
  badgeTone,
  value,
  sub,
  spark,
  sparkColor,
}: {
  variant: "kpi-blue" | "kpi-violet" | "kpi-emerald" | "kpi-fuchsia";
  icon: React.ReactNode;
  label: string;
  badge: string;
  badgeTone: string;
  value: string;
  sub: string;
  spark: number[];
  sparkColor: string;
}) {
  return (
    <div className={`${variant} rounded-[18px] p-3.5 sm:p-4 flex flex-col justify-between min-w-0 transition hover:-translate-y-0.5`}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="h-7 w-7 rounded-lg bg-surface/65 border border-white/15 flex items-center justify-center shrink-0">
            {icon}
          </span>
          <span className="text-[11px] sm:text-xs font-medium text-muted truncate">{label}</span>
        </div>
        <span className={`hidden sm:inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold font-mono shrink-0 ${badgeTone}`}>
          {badge}
        </span>
      </div>
      <div className="mt-2.5">
        <div className="text-xl sm:text-[26px] font-bold font-mono text-ink tracking-tight leading-none truncate">
          {value}
        </div>
        <div className="text-[10.5px] sm:text-[11px] text-muted mt-1 truncate">{sub}</div>
      </div>
      <MiniSparkline data={spark} color={sparkColor} />
    </div>
  );
}

function StatDotRow({ color, label, value }: { color: string; label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="flex items-center gap-2 text-muted truncate">
        <span className={`h-2 w-2 rounded-full shrink-0 ${color}`} />
        <span className="truncate">{label}</span>
      </span>
      <span className="font-mono font-semibold text-ink shrink-0">{value}</span>
    </div>
  );
}

function EmptyChart({ prompt, href, cta }: { prompt: string; href: string; cta: string }) {
  return (
    <div className="flex-1 min-h-[220px] rounded-2xl border border-dashed border-borderline/70 bg-canvas/40 flex flex-col items-center justify-center text-center p-5 gap-2">
      <p className="text-xs text-muted max-w-[260px]">{prompt}</p>
      <Link href={href} className="btn-primary text-xs py-1.5 px-3.5 mt-1">
        {cta}
      </Link>
    </div>
  );
}
