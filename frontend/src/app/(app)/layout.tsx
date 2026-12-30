"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { Sidebar } from "@/components/Sidebar";
import { TopBar } from "@/components/TopBar";
import { BrandLogo } from "@/components/BrandLogo";
import { useAuth } from "@/lib/auth";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { user, loading } = useAuth();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  if (loading || !user) {
    return (
      <div className="min-h-screen aiverse-bg flex flex-col items-center justify-center gap-4">
        <BrandLogo />
        <div className="flex items-center gap-2 text-xs text-muted">
          <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
          <span>{loading ? "Verifying session..." : "Redirecting to sign in..."}</span>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex aiverse-bg text-ink overflow-x-clip">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="flex-1 flex flex-col min-w-0 w-full">
        <TopBar onMenuClick={() => setSidebarOpen(true)} />
        <main className="flex-1 px-3 py-4 sm:p-6 lg:p-7 max-w-[1440px] w-full mx-auto min-w-0">{children}</main>
      </div>
    </div>
  );
}
