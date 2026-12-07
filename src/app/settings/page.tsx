"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, CheckCircle2, Shield } from "lucide-react";
import { AppShell } from "@/components/ui/AppShell";
import { RequireAuth } from "@/components/ui/RequireAuth";
import { ApiError, apiRequest } from "@/features/shared/api";
import { useAuth } from "@/features/shared/auth-context";

interface HealthDiagnostics {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  database: string;
  database_backend?: string;
  capabilities: {
    ffmpeg: boolean;
    ffprobe: boolean;
    yt_dlp: boolean;
    storage_backend: string;
    s3_configured?: boolean;
    worker_inline_fallback?: boolean;
    gemini_configured: boolean;
    openai_configured: boolean;
    redis_configured: boolean;
    redis_connected?: boolean;
  };
}

function SettingsContent() {
  const router = useRouter();
  const { user, workspace, logout } = useAuth();
  const [diag, setDiag] = useState<HealthDiagnostics | null>(null);
  const [password, setPassword] = useState("");
  const [confirmWord, setConfirmWord] = useState("");
  const [delError, setDelError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    void apiRequest<HealthDiagnostics>("/health").then(setDiag).catch(() => null);
  }, []);

  const handleDeleteAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setDelError(null);
    setDeleting(true);
    try {
      await apiRequest("/auth/me", {
        method: "DELETE",
        body: JSON.stringify({ password, confirmation: confirmWord }),
      });
      await logout();
      router.push("/");
    } catch (err) {
      setDelError(err instanceof ApiError ? err.detail : "Account deletion failed");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <AppShell title="Settings & Diagnostics" subtitle="Account security, runtime status, and data retention controls">
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="studio-panel rounded-xl p-6">
          <h2 className="font-display text-base font-semibold text-white">Account & Workspace</h2>
          <dl className="mt-4 space-y-3 text-sm">
            <div className="flex justify-between border-b border-hairline pb-2">
              <dt className="text-slate-400">Name</dt>
              <dd className="font-medium text-white">{user?.full_name}</dd>
            </div>
            <div className="flex justify-between border-b border-hairline pb-2">
              <dt className="text-slate-400">Email</dt>
              <dd className="font-mono text-xs text-slate-200">{user?.email}</dd>
            </div>
            <div className="flex justify-between border-b border-hairline pb-2">
              <dt className="text-slate-400">Workspace</dt>
              <dd className="font-medium text-white">{workspace?.name}</dd>
            </div>
            <div className="flex justify-between border-b border-hairline pb-2">
              <dt className="text-slate-400">Plan Tier</dt>
              <dd className="uppercase font-mono text-xs text-sky-400">{workspace?.plan_tier}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Monthly Quota</dt>
              <dd className="font-mono text-xs text-slate-200">
                {workspace?.monthly_minutes_limit} mins • {workspace?.storage_limit_mb} MB
              </dd>
            </div>
          </dl>
        </section>

        <section className="studio-panel rounded-xl p-6">
          <h2 className="flex items-center gap-2 font-display text-base font-semibold text-white">
            <Shield className="h-4 w-4 text-sky-400" />
            Server Engine Capabilities
          </h2>
          {diag ? (
            <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
              {[
                { label: "Database", ok: diag.database === "connected", val: `${diag.database} (${diag.database_backend || "sql"})` },
                { label: "FFmpeg Renderer", ok: diag.capabilities.ffmpeg, val: diag.capabilities.ffmpeg ? "Available" : "Missing" },
                { label: "FFprobe Validator", ok: diag.capabilities.ffprobe, val: diag.capabilities.ffprobe ? "Available" : "Missing" },
                { label: "yt-dlp Adapter", ok: diag.capabilities.yt_dlp, val: diag.capabilities.yt_dlp ? "Available" : "Missing" },
                {
                  label: "Object Storage",
                  ok: diag.capabilities.storage_backend === "local" || Boolean(diag.capabilities.s3_configured),
                  val: diag.capabilities.storage_backend === "s3" ? (diag.capabilities.s3_configured ? "S3/R2 Ready" : "S3 Misconfigured") : "local vault",
                },
                {
                  label: "Queue / Worker",
                  ok: diag.capabilities.redis_connected || Boolean(diag.capabilities.worker_inline_fallback),
                  val: diag.capabilities.redis_connected ? "Redis Connected" : (diag.capabilities.worker_inline_fallback ? "Inline Async" : "DB Polling"),
                },
              ].map((item) => (
                <div key={item.label} className="studio-inset rounded-lg p-3">
                  <p className="text-slate-400">{item.label}</p>
                  <p className="mt-1 flex items-center gap-1.5 font-mono font-medium text-white">
                    <CheckCircle2 className={`h-3.5 w-3.5 ${item.ok ? "text-emerald-400" : "text-amber-400"}`} />
                    {item.val}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-4 text-sm text-slate-400">Loading backend diagnostics...</p>
          )}
        </section>

        <section className="studio-panel rounded-xl border-rose-500/30 p-6 lg:col-span-2">
          <h2 className="flex items-center gap-2 font-display text-base font-semibold text-rose-300">
            <AlertTriangle className="h-4 w-4" />
            Delete Account & Purge Private Vault
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Permanently revokes sessions, marks your account deleted, and purges your workspace&apos;s private uploads and renders.
          </p>

          {delError && (
            <div className="mt-3 rounded-lg border border-rose-500/40 bg-rose-950/60 p-3 text-sm text-rose-200">
              {delError}
            </div>
          )}

          <form onSubmit={handleDeleteAccount} className="mt-4 grid gap-3 sm:grid-cols-3">
            <input
              type="password"
              required
              placeholder="Current password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="focus-ring studio-inset rounded-lg px-3 py-2 text-sm text-white"
            />
            <input
              type="text"
              required
              placeholder='Type "DELETE" to confirm'
              value={confirmWord}
              onChange={(e) => setConfirmWord(e.target.value)}
              className="focus-ring studio-inset rounded-lg px-3 py-2 font-mono text-sm text-white"
            />
            <button
              type="submit"
              disabled={deleting}
              className="focus-ring rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-500 disabled:opacity-60"
            >
              {deleting ? "Purging..." : "Delete Account"}
            </button>
          </form>
        </section>
      </div>
    </AppShell>
  );
}

export default function SettingsPage() {
  return (
    <RequireAuth>
      <SettingsContent />
    </RequireAuth>
  );
}
