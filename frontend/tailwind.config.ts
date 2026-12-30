import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      colors: {
        canvas: "rgb(var(--bg-canvas) / <alpha-value>)",
        sidebar: "rgb(var(--bg-sidebar) / <alpha-value>)",
        surface: "rgb(var(--bg-surface) / <alpha-value>)",
        elevated: "rgb(var(--bg-elevated) / <alpha-value>)",
        borderline: "rgb(var(--border-subtle) / <alpha-value>)",
        ink: "rgb(var(--text-primary) / <alpha-value>)",
        muted: "rgb(var(--text-muted) / <alpha-value>)",
        accent: {
          cyan: "#22d3ee",
          mint: "#34d399",
          blue: "#60a5fa",
          violet: "#8b5cf6",
          indigo: "#6366f1",
          fuchsia: "#d946ef",
          pink: "#ec4899",
          emerald: "#10b981",
          amber: "#f59e0b",
          rose: "#fb7185",
        },
      },
      boxShadow: {
        card: "var(--shadow-card)",
        glowCyan: "0 0 28px rgba(34, 211, 238, 0.24)",
        glowViolet: "0 0 30px rgba(139, 92, 246, 0.30)",
        glowFuchsia: "0 0 28px rgba(217, 70, 239, 0.26)",
      },
    },
  },
  plugins: [],
};

export default config;
