"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BarChart3, Download, RefreshCw } from "lucide-react";
import { AppShell } from "@/components/ui/AppShell";
import { RequireAuth } from "@/components/ui/RequireAuth";
import { API_BASE, ApiError, apiRequest, getStoredAccessToken } from "@/features/shared/api";

interface OverviewResponse {
  workspace: { id: string; name: string; plan_tier: string };
  usage: {
    storage_used_mb: number;
    storage_limit_mb: number;
    minutes_used: number;
    monthly_minutes_limit: number;
    renders_this_month: number;
  };
  totals: {
    projects: number;
    media_assets: number;
    clips: number;
    renders: number;
    published_posts: number;
  };
  published_posts: Array<{
    id: string;
    platform: string;
    platform_post_id: string;
    canonical_url: string | null;
    metrics_json: Record<string, number>;
    metrics_updated_at: string | null;
    published_at: string;
  }>;
}

interface LedgerRow {
  id: string;
  event_type: string;
  quantity: number;
  unit: string;
  estimated_cost_usd: number;
  created_at: string;
}

function AnalyticsContent() {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [ledger, setLedger] = useState<LedgerRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [ov, lg] = await Promise.all([
        apiRequest<OverviewResponse>("/analytics/overview"),
        apiRequest<LedgerRow[]>("/analytics/usage-ledger"),
      ]);
      setData(ov);
      setLedger(lg);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load analytics");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSync = async (postId: string) => {
    setError(null);
    try {
      await apiRequest(`/analytics/posts/${postId}/sync`, { method: "POST" });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Metrics sync failed");
    }
  };

  const handleExportCsv = async () => {
    setError(null);
    try {
      const token = getStoredAccessToken();
      const res = await fetch(`${API_BASE}/analytics/usage-ledger/export`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        throw new Error("CSV export failed");
      }
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "clipforge-usage-ledger.csv";
      a.click();
      window.URL.revokeObjectURL(url);
    } catch {
      setError("Unable to export usage ledger CSV");
    }
  };

  return (
    <AppShell
      title="Analytics & Usage Ledger"
      subtitle="Only verified workspace telemetry and live platform-returned post metrics (zero fabricated stats)"
      actions={
        <button
          type="button"
          onClick={() => void handleExportCsv()}
          className="focus-ring inline-flex items-center gap-1.5 rounded-lg border border-hairline bg-graphite px-3 py-2 text-xs font-medium text-slate-200 hover:border-slate-500"
        >
          <Download className="h-3.5 w-3.5" />
          Export Ledger CSV
        </button>
      }
    >
      {error && (
        <div className="mb-4 rounded-lg border border-rose-500/40 bg-rose-950/60 p-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {data && (
        <>
          <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="studio-panel rounded-xl p-4">
              <p className="text-xs text-slate-400">Processed AI Minutes (Month)</p>
              <p className="mt-2 font-mono text-2xl font-semibold text-white">
                {data.usage.minutes_used} / {data.usage.monthly_minutes_limit}m
              </p>
            </div>
            <div className="studio-panel rounded-xl p-4">
              <p className="text-xs text-slate-400">Private Vault Storage</p>
              <p className="mt-2 font-mono text-2xl font-semibold text-white">
                {data.usage.storage_used_mb} / {data.usage.storage_limit_mb} MB
              </p>
            </div>
            <div className="studio-panel rounded-xl p-4">
              <p className="text-xs text-slate-400">Verified MP4 Renders</p>
              <p className="mt-2 font-mono text-2xl font-semibold text-white">{data.totals.renders}</p>
            </div>
            <div className="studio-panel rounded-xl p-4">
              <p className="text-xs text-slate-400">Published Posts</p>
              <p className="mt-2 font-mono text-2xl font-semibold text-white">
                {data.totals.published_posts}
              </p>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-12">
            <section className="studio-panel rounded-xl p-5 lg:col-span-6">
              <h2 className="flex items-center gap-2 font-display text-base font-semibold text-white">
                <BarChart3 className="h-4 w-4 text-sky-400" />
                Platform Post Metrics
              </h2>
              {data.published_posts.length === 0 ? (
                <p className="mt-4 text-xs text-slate-400">
                  No published social posts yet. When you publish through an official connected account, verified metrics appear here with sync timestamps.
                </p>
              ) : (
                <div className="mt-4 space-y-3">
                  {data.published_posts.map((post) => (
                    <div key={post.id} className="studio-inset rounded-xl p-3.5 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-semibold uppercase text-sky-400">
                          {post.platform} • {post.platform_post_id}
                        </span>
                        <button
                          type="button"
                          onClick={() => void handleSync(post.id)}
                          className="inline-flex items-center gap-1 rounded border border-hairline px-2 py-1 text-slate-300 hover:text-white"
                        >
                          <RefreshCw className="h-3 w-3" />
                          Sync
                        </button>
                      </div>
                      <pre className="mt-2 font-mono text-[11px] text-slate-300">
                        {Object.keys(post.metrics_json).length > 0
                          ? JSON.stringify(post.metrics_json)
                          : "Awaiting first platform API sync"}
                      </pre>
                      {post.metrics_updated_at && (
                        <p className="mt-1 text-[11px] text-slate-500">
                          Last updated: {new Date(post.metrics_updated_at).toLocaleString()}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="studio-panel rounded-xl p-5 lg:col-span-6">
              <h2 className="font-display text-base font-semibold text-white">Usage Ledger</h2>
              {ledger.length === 0 ? (
                <p className="mt-4 text-xs text-slate-400">
                  No metered events recorded yet. Upload media, run AI analysis, or render clips to see transparent ledger entries.
                </p>
              ) : (
                <div className="mt-4 max-h-96 overflow-y-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-hairline text-slate-400">
                      <tr>
                        <th className="pb-2">Event</th>
                        <th className="pb-2">Quantity</th>
                        <th className="pb-2">Est. Cost</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-hairline">
                      {ledger.map((row) => (
                        <tr key={row.id}>
                          <td className="py-2 font-mono text-slate-200">{row.event_type}</td>
                          <td className="py-2 font-mono text-sky-400">
                            {row.quantity} {row.unit}
                          </td>
                          <td className="py-2 font-mono text-slate-400">
                            ${row.estimated_cost_usd.toFixed(4)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </AppShell>
  );
}

export default function AnalyticsPage() {
  return (
    <RequireAuth>
      <AnalyticsContent />
    </RequireAuth>
  );
}
