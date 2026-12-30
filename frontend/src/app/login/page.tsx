"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Loader2, Lock, Moon, Sun } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useTheme } from "@/lib/theme";
import { BrandLogo } from "@/components/BrandLogo";

export default function LoginPage() {
  const router = useRouter();
  const { user, loading, login, register } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // If user is already authenticated, NEVER show Sign In / Register again
  useEffect(() => {
    if (!loading && user) {
      router.replace("/");
    }
  }, [loading, user, router]);

  // First-time visitors see Create Account; returning users on this browser default to Sign In
  useEffect(() => {
    if (typeof window !== "undefined") {
      const hasAccount = localStorage.getItem("aiverse_has_account") === "1";
      setMode(hasAccount ? "login" : "register");
    }
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "login") await login(email, password);
      else await register(email, fullName, password, orgName || undefined);
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  };

  if (loading || user) {
    return (
      <div className="min-h-screen aiverse-bg flex flex-col items-center justify-center gap-4">
        <BrandLogo />
        <div className="flex items-center gap-2 text-xs text-muted">
          <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
          <span>{user ? "Opening your dashboard..." : "Checking session..."}</span>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen aiverse-bg flex flex-col">
      <div className="h-[72px] px-6 flex items-center justify-between max-w-6xl w-full mx-auto">
        <BrandLogo />
        <button onClick={toggleTheme} className="btn-ghost py-1.5 px-3 rounded-full text-xs">
          {theme === "dark" ? <><Sun className="h-3.5 w-3.5 text-amber-400" /> Light</> : <><Moon className="h-3.5 w-3.5 text-indigo-500" /> Dark</>}
        </button>
      </div>

      <div className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-4 sm:py-8 grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-10 items-center">
        {/* Hero Left Column */}
        <div className="lg:col-span-7 space-y-3 sm:space-y-5">
          <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight leading-[1.12] text-ink">
            AIVerse{" "}
            <span className="bg-gradient-to-r from-cyan-400 via-blue-400 to-indigo-400 bg-clip-text text-transparent">
              AI Model Research &amp; Evaluation Platform
            </span>
          </h1>
          <p className="text-lg font-medium text-muted">Compare. Evaluate. Innovate.</p>
          <p className="text-sm text-muted max-w-xl leading-relaxed">
            Benchmark real LLM providers side by side, detect hallucinations with source evidence, evaluate RAG pipelines, and generate reproducible PDF research reports.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 sm:gap-3 max-w-md pt-1 sm:pt-2 text-xs text-muted">
            {["Real Dynamic API Data", "Dark & White Themes", "RAG & Citation Lab", "SHA-256 Reproducibility"].map((feat) => (
              <div key={feat} className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0" />
                <span>{feat}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Auth Card (No bypass back to Dashboard!) */}
        <div className="lg:col-span-5 panel p-5 sm:p-7 shadow-2xl space-y-5">
          <div className="flex rounded-xl bg-canvas p-1 border border-borderline">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError("");
              }}
              className={`flex-1 py-2 text-xs font-semibold rounded-lg transition ${mode === "login" ? "bg-gradient-to-r from-indigo-500 to-violet-500 text-white" : "text-muted hover:text-ink"}`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError("");
              }}
              className={`flex-1 py-2 text-xs font-semibold rounded-lg transition ${mode === "register" ? "bg-gradient-to-r from-indigo-500 to-violet-500 text-white" : "text-muted hover:text-ink"}`}
            >
              Create Account
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <>
                <div><label className="block text-xs font-medium text-muted mb-1">Full Name</label><input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="input-field" placeholder="Your full name" autoComplete="name" /></div>
                <div><label className="block text-xs font-medium text-muted mb-1">Organization (optional)</label><input value={orgName} onChange={(e) => setOrgName(e.target.value)} className="input-field" placeholder="Your organization" autoComplete="organization" /></div>
              </>
            )}
            <div><label className="block text-xs font-medium text-muted mb-1">Email</label><input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="input-field" placeholder="you@example.com" autoComplete="email" /></div>
            <div><label className="block text-xs font-medium text-muted mb-1">Password</label><input type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} className="input-field" placeholder="Enter your password" autoComplete={mode === "login" ? "current-password" : "new-password"} /></div>

            {error && <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-500 dark:text-rose-300">{error}</div>}

            <button type="submit" disabled={busy} className="btn-mint w-full py-2.5">
              <Lock className="h-3.5 w-3.5" />
              {busy ? "Authenticating..." : mode === "login" ? "Sign In →" : "Create Account & Start →"}
            </button>
          </form>

          <p className="text-[11px] text-center text-muted">
            {mode === "login" ? (
              <>
                Don&apos;t have an account?{" "}
                <button type="button" onClick={() => setMode("register")} className="text-cyan-500 dark:text-cyan-300 font-medium hover:underline">
                  Create one
                </button>
              </>
            ) : (
              <>
                Already have an account?{" "}
                <button type="button" onClick={() => setMode("login")} className="text-cyan-500 dark:text-cyan-300 font-medium hover:underline">
                  Sign in
                </button>
              </>
            )}
          </p>
        </div>
      </div>
    </div>
  );
}
