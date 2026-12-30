"use client";

import React from "react";

export function BrandLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-cyan-400/20 via-blue-500/20 to-violet-500/20 border border-cyan-400/30 flex items-center justify-center shadow-glowCyan">
        <svg viewBox="0 0 36 36" className="h-6 w-6" fill="none" aria-hidden="true">
          <defs>
            <linearGradient id="aiverse-g" x1="4" y1="32" x2="32" y2="4" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stopColor="#2dd4bf" />
              <stop offset="50%" stopColor="#38bdf8" />
              <stop offset="100%" stopColor="#818cf8" />
            </linearGradient>
          </defs>
          <path
            d="M18 5L6 30h5.6l2.4-5.4h8L24.4 30H30L18 5zm-1.8 14.8L18 14.4l1.8 5.4h-3.6z"
            fill="url(#aiverse-g)"
          />
          <circle cx="29" cy="9" r="2.2" fill="#34d399" />
        </svg>
      </div>
      {!compact && (
        <div className="leading-none">
          <span className="font-bold text-[19px] tracking-tight text-ink">
            AI<span className="bg-gradient-to-r from-cyan-400 to-indigo-400 bg-clip-text text-transparent">Verse</span>
          </span>
          <div className="text-[10px] font-medium text-muted mt-0.5 tracking-wide">AI Research Lab</div>
        </div>
      )}
    </div>
  );
}
