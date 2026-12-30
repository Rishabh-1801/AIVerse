"use client";

import React from "react";
import type { SeriesHistoryPoint } from "@/lib/types";

function barColor(value: number, isPerf: boolean): string {
  if (isPerf) return "#38bdf8";
  if (value >= 85) return "#22c55e";
  if (value >= 75) return "#84cc16";
  if (value >= 60) return "#ca8a04";
  return "#ef4444";
}

export function SparkBars({
  history,
  isPerf = false,
}: {
  history: SeriesHistoryPoint[];
  isPerf?: boolean;
}) {
  const slice = history.slice(-14);
  const maxVal = Math.max(...slice.map((h) => h.value), isPerf ? 1 : 100);
  return (
    <div className="flex items-end gap-[2.5px] h-6">
      {slice.map((h) => {
        const pct = Math.max(18, Math.round((h.value / maxVal) * 100));
        return (
          <div
            key={h.run_id}
            title={`${h.version_tag}: ${h.value}${isPerf ? " rps" : "%"}`}
            className="w-[4.5px] rounded-[1.5px] transition-all"
            style={{
              height: `${pct}%`,
              backgroundColor: barColor(h.value, isPerf),
            }}
          />
        );
      })}
    </div>
  );
}

export function ExpandedTrendPanel({
  history,
  isPerf,
  unit,
  latestValue,
  meanValue,
  minValue,
  maxValue,
  spread,
  stdDev,
  runsCount,
  onOpenLatest,
}: {
  history: SeriesHistoryPoint[];
  isPerf: boolean;
  unit: string;
  latestValue: number;
  meanValue: number;
  minValue: number;
  maxValue: number;
  spread: number;
  stdDev: number;
  runsCount: number;
  onOpenLatest: () => void;
}) {
  const maxVal = Math.max(...history.map((h) => h.value), isPerf ? 1 : 100);
  const firstDate = history[0]?.created_at
    ? new Date(history[0].created_at).toLocaleDateString("en-US", { month: "2-digit", day: "2-digit" })
    : "";
  const lastDate = history[history.length - 1]?.created_at
    ? new Date(history[history.length - 1].created_at).toLocaleDateString("en-US", { month: "2-digit", day: "2-digit" })
    : "";

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 px-5 py-4 bg-canvas/70 border-t border-borderline">
      <div className="lg:col-span-7 flex flex-col justify-between">
        <div className="flex items-center justify-between text-xs font-mono text-muted mb-2">
          <span>
            <span className="text-ink font-semibold">
              {latestValue}
              {unit === "%" ? "%" : ` ${unit}`}
            </span>{" "}
            latest run
          </span>
          <span>{history.length} historical points</span>
        </div>
        <div className="flex items-end gap-1.5 h-28 pt-2">
          {history.map((h, i) => {
            const heightPct = Math.max(12, Math.round((h.value / maxVal) * 100));
            const isLast = i === history.length - 1;
            return (
              <div
                key={h.run_id}
                title={`Run #${h.run_number} (${h.version_tag}) • ${h.value}${unit} • Halluc: ${h.hallucination_rate}% • ${h.latency_ms ?? 0}ms`}
                className={`flex-1 min-w-[6px] max-w-[20px] rounded-t-[3px] transition-all hover:opacity-100 ${
                  isLast ? "ring-1 ring-white/40 opacity-100" : "opacity-85"
                }`}
                style={{
                  height: `${heightPct}%`,
                  backgroundColor: barColor(h.value, isPerf),
                }}
              />
            );
          })}
        </div>
        <div className="flex items-center justify-between text-[11px] font-mono text-muted mt-2">
          <span>{firstDate}</span>
          <span>{lastDate}</span>
        </div>
      </div>

      <div className="lg:col-span-5 flex flex-col justify-between gap-4 border-t lg:border-t-0 lg:border-l border-borderline pt-4 lg:pt-0 lg:pl-6">
        <div className="grid grid-cols-3 gap-4 font-mono">
          <div>
            <div className="text-[11px] text-muted font-sans">Latest</div>
            <div className="text-sm font-semibold text-ink mt-0.5">
              {latestValue}
              {unit}
            </div>
          </div>
          <div>
            <div className="text-[11px] text-muted font-sans">Mean</div>
            <div className="text-sm font-semibold text-ink mt-0.5">
              {meanValue}
              {unit}
            </div>
          </div>
          <div>
            <div className="text-[11px] text-muted font-sans">Range</div>
            <div className="text-sm font-semibold text-ink mt-0.5">
              {minValue}–{maxValue}
              {unit === "%" ? "%" : ""}
            </div>
          </div>
          <div>
            <div className="text-[11px] text-muted font-sans">Spread</div>
            <div className="text-sm font-semibold text-ink mt-0.5">
              {spread}
              {unit === "%" ? " pp" : ` ${unit}`}
            </div>
          </div>
          <div>
            <div className="text-[11px] text-muted font-sans">Std. dev.</div>
            <div className="text-sm font-semibold text-ink mt-0.5">
              {stdDev}
              {unit === "%" ? " pp" : ` ${unit}`}
            </div>
          </div>
          <div>
            <div className="text-[11px] text-muted font-sans">Runs</div>
            <div className="text-sm font-semibold text-ink mt-0.5">{runsCount}</div>
          </div>
        </div>
        <div>
          <button onClick={onOpenLatest} className="btn-ghost text-xs">
            Inspect latest run details →
          </button>
        </div>
      </div>
    </div>
  );
}
