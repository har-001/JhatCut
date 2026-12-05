"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  ExternalLink,
  Link2,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  Unplug,
} from "lucide-react";
import { AppShell } from "@/components/ui/AppShell";
import { RequireAuth } from "@/components/ui/RequireAuth";
import { StatusPill } from "@/components/ui/StatusPill";
import { ApiError, apiRequest } from "@/features/shared/api";

interface PlatformInfo {
  platform: string;
  display_name: string;
  configured: boolean;
  required_scopes: string[];
  supports_scheduling: boolean;
  supports_direct_publish: boolean;
  missing_env_keys: string[];
  documentation_notes: string;
}

interface SocialConnection {
  id: string;
  platform: string;
  account_id: string;
  account_handle: string;
  account_name: string;
  scopes: string[];
  status: string;
  created_at: string;
}

interface PublishJob {
  id: string;
  platform: string;
  title: string;
  caption: string;
  visibility: string;
  scheduled_for: string | null;
  status: string;
  attempt_count: number;
  last_error: string | null;
  created_at: string;
}

interface PublishedPost {
  id: string;
  publish_job_id: string;
  platform: string;
  platform_post_id: string;
  canonical_url: string | null;
  published_at: string;
}

interface ClipSummary {
  id: string;
  title: string;
  renders: Array<{
    id: string;
    status: string;
    resolution: string;
    output_asset: { id: string; width: number; height: number } | null;
  }>;
}

function SocialHubInner() {
  const searchParams = useSearchParams();
  const initialRenderAssetId = searchParams.get("renderAssetId") || "";

  const [platforms, setPlatforms] = useState<PlatformInfo[]>([]);
  const [connections, setConnections] = useState<SocialConnection[]>([]);
  const [jobs, setJobs] = useState<PublishJob[]>([]);
  const [posts, setPosts] = useState<PublishedPost[]>([]);
  const [availableRenders, setAvailableRenders] = useState<
    Array<{ renderAssetId: string; clipId: string; label: string }>
  >([]);

  const [selectedRenderId, setSelectedRenderId] = useState(initialRenderAssetId);
  const [selectedConnId, setSelectedConnId] = useState("");
  const [title, setTitle] = useState("");
  const [caption, setCaption] = useState("");
  const [hashtagsText, setHashtagsText] = useState("#shorts #clipforge");
  const [visibility, setVisibility] = useState<"public" | "unlisted" | "private">("public");
  const [scheduledFor, setScheduledFor] = useState("");
  const [confirmReady, setConfirmReady] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [platRows, connRows, jobRows, postRows, projects] = await Promise.all([
        apiRequest<PlatformInfo[]>("/social/platforms"),
        apiRequest<SocialConnection[]>("/social/connections"),
        apiRequest<PublishJob[]>("/publishing/jobs"),
        apiRequest<PublishedPost[]>("/publishing/posts"),
        apiRequest<Array<{ id: string; title: string }>>("/projects?status=active"),
      ]);
      setPlatforms(platRows);
      setConnections(connRows);
      setJobs(jobRows);
      setPosts(postRows);
      if (connRows[0] && !selectedConnId) {
        setSelectedConnId(connRows[0].id);
      }

      const renders: Array<{ renderAssetId: string; clipId: string; label: string }> = [];
      for (const p of projects.slice(0, 6)) {
        const clips = await apiRequest<ClipSummary[]>(`/editor/projects/${p.id}/clips`).catch(() => []);
        for (const c of clips) {
          for (const r of c.renders || []) {
            if (r.status === "succeeded" && r.output_asset) {
              renders.push({
                renderAssetId: r.output_asset.id,
                clipId: c.id,
                label: `${p.title} / ${c.title} (${r.resolution})`,
              });
            }
          }
        }
      }
      setAvailableRenders(renders);
      if (!selectedRenderId && renders[0]) {
        setSelectedRenderId(renders[0].renderAssetId);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to load Social Hub");
    }
  }, [selectedConnId, selectedRenderId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleConnect = async (platform: string) => {
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<{ authorization_url: string }>(
        `/social/oauth/${platform}/authorize`,
        {
          method: "POST",
          body: JSON.stringify({}),
        }
      );
      window.location.href = res.authorization_url;
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to initiate OAuth flow");
    }
  };

  const handleDisconnect = async (connId: string) => {
    setError(null);
    try {
      await apiRequest(`/social/connections/${connId}`, { method: "DELETE" });
      await loadData();
      setNotice("Social account disconnected and encrypted tokens purged.");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to disconnect account");
    }
  };

  const handleSuggestMetadata = async () => {
    const match = availableRenders.find((r) => r.renderAssetId === selectedRenderId);
    const conn = connections.find((c) => c.id === selectedConnId);
    if (!match) return;
    try {
      const res = await apiRequest<{ title: string; caption: string; hashtags: string[] }>(
        "/publishing/suggest-metadata",
        {
          method: "POST",
          body: JSON.stringify({
            clip_id: match.clipId,
            platform: conn?.platform || "youtube",
          }),
        }
      );
      setTitle(res.title);
      setCaption(res.caption);
      setHashtagsText(res.hashtags.join(" "));
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to generate metadata suggestion");
    }
  };

  const handlePublish = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    if (!confirmReady) {
      setError("Please verify target account and confirm publish before sending.");
      return;
    }
    setSubmitting(true);
    try {
      const hashtags = hashtagsText
        .split(/\s+/)
        .map((t) => t.trim())
        .filter(Boolean);
      await apiRequest("/publishing/jobs", {
        method: "POST",
        body: JSON.stringify({
          render_asset_id: selectedRenderId,
          social_connection_id: selectedConnId,
          title,
          caption,
          hashtags,
          visibility,
          scheduled_for: scheduledFor ? new Date(scheduledFor).toISOString() : null,
        }),
      });
      setConfirmReady(false);
      setNotice("Publish job queued cleanly.");
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to queue publish job");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell
      title="Social Hub & Publishing Queue"
      subtitle="Official OAuth connections with Fernet-encrypted token storage, scoped permissions, and idempotent publishing"
    >
      {error && (
        <div role="alert" className="mb-4 flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-950/60 px-4 py-3 text-sm text-rose-200">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div className="mb-4 flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-950/50 px-4 py-3 text-sm text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {/* Platform Adapters Grid */}
      <section className="mb-6">
        <h2 className="mb-3 font-display text-base font-semibold text-white">
          Official Platform Integrations
        </h2>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {platforms.map((plat) => {
            const conn = connections.find((c) => c.platform === plat.platform);
            return (
              <div key={plat.platform} className="studio-panel flex flex-col justify-between rounded-xl p-4">
                <div>
                  <div className="flex items-center justify-between">
                    <h3 className="font-display text-sm font-semibold text-white">{plat.display_name}</h3>
                    {conn ? (
                      <StatusPill label="Connected" tone="success" />
                    ) : plat.configured ? (
                      <StatusPill label="OAuth Ready" tone="info" />
                    ) : (
                      <StatusPill label="Config Required" tone="warning" />
                    )}
                  </div>
                  <p className="mt-2 text-xs text-slate-400">{plat.documentation_notes}</p>
                  <p className="mt-2 font-mono text-[11px] text-slate-500">
                    Scopes: {plat.required_scopes.join(", ")}
                  </p>
                  {!plat.configured && (
                    <div className="mt-2 flex items-start gap-1.5 rounded-md border border-amber-500/30 bg-amber-950/30 p-2 text-[11px] text-amber-200">
                      <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      <span>Set {plat.missing_env_keys.join(" & ")} in .env to enable OAuth.</span>
                    </div>
                  )}
                  {conn && (
                    <div className="studio-inset mt-3 rounded-lg p-2.5 text-xs">
                      <p className="font-medium text-white">{conn.account_name}</p>
                      <p className="font-mono text-[11px] text-sky-400">{conn.account_handle}</p>
                    </div>
                  )}
                </div>

                <div className="mt-4 flex justify-end gap-2 border-t border-hairline pt-3">
                  {conn ? (
                    <>
                      <button
                        type="button"
                        onClick={() => void apiRequest(`/social/connections/${conn.id}/refresh`, { method: "POST" }).then(loadData).catch((e) => setError(e.detail))}
                        className="focus-ring inline-flex items-center gap-1 rounded-md border border-hairline px-2.5 py-1 text-xs text-slate-300 hover:text-white"
                      >
                        <RefreshCw className="h-3 w-3" />
                        Refresh
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDisconnect(conn.id)}
                        className="focus-ring inline-flex items-center gap-1 rounded-md border border-rose-500/40 px-2.5 py-1 text-xs text-rose-300 hover:bg-rose-950/50"
                      >
                        <Unplug className="h-3 w-3" />
                        Disconnect
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      disabled={!plat.configured}
                      onClick={() => void handleConnect(plat.platform)}
                      className="focus-ring inline-flex items-center gap-1.5 rounded-lg bg-indigo-studio px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-deep disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <Link2 className="h-3.5 w-3.5" />
                      {plat.configured ? "Connect OAuth" : "Credentials Needed"}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Publishing Composer + Queue */}
      <div className="grid gap-6 lg:grid-cols-12">
        <form onSubmit={handlePublish} className="studio-panel space-y-4 rounded-xl p-5 lg:col-span-6">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-base font-semibold text-white">
              Publish / Schedule Rendered Export
            </h2>
            <button
              type="button"
              disabled={!selectedRenderId}
              onClick={() => void handleSuggestMetadata()}
              className="focus-ring inline-flex items-center gap-1 rounded-md border border-hairline bg-anodized px-2.5 py-1 text-xs text-sky-300 hover:border-slate-500 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Suggest Title & Tags
            </button>
          </div>

          <div>
            <label className="text-xs text-slate-300">Verified Rendered Export (MP4)</label>
            <select
              required
              value={selectedRenderId}
              onChange={(e) => setSelectedRenderId(e.target.value)}
              className="focus-ring studio-inset mt-1 w-full rounded-lg px-3 py-2 text-xs text-white"
            >
              {availableRenders.length === 0 ? (
                <option value="">Render a clip in Video Editor first</option>
              ) : (
                availableRenders.map((r) => (
                  <option key={r.renderAssetId} value={r.renderAssetId}>
                    {r.label}
                  </option>
                ))
              )}
            </select>
          </div>

          <div>
            <label className="text-xs text-slate-300">Target Connected Account</label>
            <select
              required
              value={selectedConnId}
              onChange={(e) => setSelectedConnId(e.target.value)}
              className="focus-ring studio-inset mt-1 w-full rounded-lg px-3 py-2 text-xs text-white"
            >
              {connections.length === 0 ? (
                <option value="">No active OAuth connection (download MP4 from Editor instead)</option>
              ) : (
                connections.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.platform.toUpperCase()} — {c.account_name} ({c.account_handle})
                  </option>
                ))
              )}
            </select>
          </div>

          <div>
            <label className="text-xs text-slate-300">Post Title</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="3 lessons from building real AI pipelines"
              className="focus-ring studio-inset mt-1 w-full rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>

          <div>
            <label className="text-xs text-slate-300">Caption / Description</label>
            <textarea
              rows={3}
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
              className="focus-ring studio-inset mt-1 w-full rounded-lg px-3 py-2 text-xs text-white"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-slate-300">Hashtags</label>
              <input
                type="text"
                value={hashtagsText}
                onChange={(e) => setHashtagsText(e.target.value)}
                className="focus-ring studio-inset mt-1 w-full rounded-lg px-3 py-2 font-mono text-xs text-white"
              />
            </div>
            <div>
              <label className="text-xs text-slate-300">Visibility</label>
              <select
                value={visibility}
                onChange={(e) => setVisibility(e.target.value as "public" | "unlisted" | "private")}
                className="focus-ring studio-inset mt-1 w-full rounded-lg px-3 py-2 text-xs text-white"
              >
                <option value="public">Public</option>
                <option value="unlisted">Unlisted</option>
                <option value="private">Private / Draft</option>
              </select>
            </div>
          </div>

          <div>
            <label className="flex items-center gap-1.5 text-xs text-slate-300">
              <Calendar className="h-3.5 w-3.5 text-sky-400" />
              Schedule UTC (leave empty to publish immediately)
            </label>
            <input
              type="datetime-local"
              value={scheduledFor}
              onChange={(e) => setScheduledFor(e.target.value)}
              className="focus-ring studio-inset mt-1 w-full rounded-lg px-3 py-2 text-xs text-white"
            />
          </div>

          <label className="flex items-start gap-2 rounded-lg border border-hairline bg-obsidian/70 p-3 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={confirmReady}
              onChange={(e) => setConfirmReady(e.target.checked)}
              className="mt-0.5"
            />
            <span>
              I confirm this post metadata, visibility, and target account are accurate for official API publishing.
            </span>
          </label>

          <button
            type="submit"
            disabled={submitting || connections.length === 0 || !selectedRenderId}
            className="focus-ring inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-studio px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-deep disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            {submitting ? "Queuing..." : scheduledFor ? "Schedule Post" : "Publish Now"}
          </button>
        </form>

        {/* Queue & History */}
        <section className="studio-panel rounded-xl p-5 lg:col-span-6">
          <h2 className="font-display text-base font-semibold text-white">
            Publishing Queue & History
          </h2>
          {jobs.length === 0 ? (
            <p className="mt-4 text-xs text-slate-400">
              No publishing jobs queued yet. Connect an authorized account or export MP4s directly from the Video Editor.
            </p>
          ) : (
            <div className="mt-4 space-y-3">
              {jobs.map((j) => {
                const post = posts.find((p) => p.publish_job_id === j.id);
                return (
                  <div key={j.id} className="studio-inset rounded-xl p-3.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-white">{j.title}</span>
                      <StatusPill
                        label={j.status}
                        tone={
                          j.status === "published"
                            ? "success"
                            : j.status === "failed"
                              ? "danger"
                              : "info"
                        }
                      />
                    </div>
                    <p className="mt-1 font-mono text-[11px] text-slate-400">
                      {j.platform.toUpperCase()} • visibility={j.visibility} • attempts={j.attempt_count}
                    </p>
                    {j.last_error && <p className="mt-1.5 text-rose-300">{j.last_error}</p>}
                    <div className="mt-2 flex items-center justify-between">
                      {post?.canonical_url ? (
                        <a
                          href={post.canonical_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                        >
                          View live post
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      ) : (
                        <span />
                      )}
                      {j.status === "failed" && (
                        <button
                          type="button"
                          onClick={() => void apiRequest(`/publishing/jobs/${j.id}/retry`, { method: "POST" }).then(loadData)}
                          className="rounded border border-hairline px-2 py-1 text-slate-200 hover:border-slate-500"
                        >
                          Retry safely
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}

export default function SocialPage() {
  return (
    <RequireAuth>
      <Suspense fallback={<div className="flex min-h-screen items-center justify-center bg-obsidian text-sm text-slate-400">Loading Social Hub...</div>}>
        <SocialHubInner />
      </Suspense>
    </RequireAuth>
  );
}
