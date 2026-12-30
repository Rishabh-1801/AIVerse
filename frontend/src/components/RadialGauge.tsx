"use client";

import React from "react";

export function RadialGauge({
  value,
  size = 112,
  strokeWidth = 9,
  label,
  sublabel,
  colorFrom = "#22d3ee",
  colorTo = "#34d399",
}: {
  value: number | null | undefined;
  size?: number;
  strokeWidth?: number;
  label?: string;
  sublabel?: string;
  colorFrom?: string;
  colorTo?: string;
}) {
  const safeVal = value === null || value === undefined || Number.isNaN(value) ? 0 : Math.max(0, Math.min(100, value));
  const r = (size - strokeWidth) / 2;
  const circ = 2 * Math.PI * r;
  const offset = circ - (safeVal / 100) * circ;
  const gradId = `rg-${size}-${colorFrom.replace("#", "")}-${colorTo.replace("#", "")}`;

  return (
    <div className="relative inline-flex items-center justify-center shrink-0" style={{ width: size, height: size }}>
      <svg
        width={size}
        height={size}
        className="-rotate-90"
        style={{ filter: `drop-shadow(0 0 10px ${colorFrom}45)` }}
      >
        <defs>
          <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor={colorFrom} />
            <stop offset="100%" stopColor={colorTo} />
          </linearGradient>
        </defs>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="currentColor"
          strokeWidth={strokeWidth}
          className="text-borderline/60"
        />
        {value !== null && value !== undefined && (
          <circle
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            stroke={`url(#${gradId})`}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={circ}
            strokeDashoffset={offset}
            className="transition-all duration-700 ease-out"
          />
        )}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center leading-tight px-2">
        <span className={`font-bold font-mono text-ink ${size >= 110 ? "text-2xl" : size >= 70 ? "text-base" : "text-xs"}`}>
          {value === null || value === undefined ? "—" : `${Math.round(safeVal)}%`}
        </span>
        {label && <span className="text-[10px] font-medium text-muted mt-0.5">{label}</span>}
        {sublabel && <span className="text-[10px] font-semibold text-emerald-500 dark:text-emerald-400">{sublabel}</span>}
      </div>
    </div>
  );
}
