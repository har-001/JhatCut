"use client";

import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  Loader2,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Save,
  Send,
  Share2,
  Sliders,
  Sparkles,
  Trash2,
  Video,
} from "lucide-react";
import { AppShell } from "@/components/ui/AppShell";
import { RequireAuth } from "@/components/ui/RequireAuth";
import { StatusPill } from "@/components/ui/StatusPill";
import {
  ApiError,
  apiRequest,
  formatBytes,
  formatMsToTimecode,
  ProjectItem,
} from "@/features/shared/api";

interface CaptionItem {
  id: string;
  start_ms: number;
  end_ms: number;
  text: string;
}

interface RenderAsset {
  id: string;
  width: intNum;
  height: intNum;
  duration_ms: intNum;
  size_bytes: intNum;
  checksum_sha256: string;
  probe_verified: boolean;
  stream_url: string;
  download_url: string;
}

type intNum = number;

interface RenderJob {
  id: string;
  preset_name: string;
  resolution: string;
  status: string;
  progress: number;
  stage_message: string;
  error_message: string | null;
  output_asset: RenderAsset | null;
  created_at: string;
}

interface ClipDetail {
  id: string;
  project_id: string;
  media_asset_id: string;
  title: string;
  start_ms: number;
  end_ms: number;
  aspect_ratio: "9:16" | "1:1" | "16:9" | "4:5";
  crop_config: { mode?: string; center_x?: number; center_y?: number; method?: string };
  captions_json: CaptionItem[];
  caption_style_json: {
    enabled?: boolean;
    font_family?: string;
    font_size?: number;
    primary_color?: string;
    position?: "top" | "middle" | "bottom";
    uppercase?: boolean;
  };
  overlays_json: Array<{ type: string; text?: string; position?: string; opacity?: number }>;
  audio_config_json: { volume?: number; normalize?: boolean };
  brand_kit_id: string | null;
  status: string;
  source_preview_url: string | null;
  source_duration_ms: number;
  version_count: number;
  renders: RenderJob[];
}

interface BrandKit {
  id: string;
  name: string;
  watermark_text: string | null;
}

interface MediaMinimal {
  id: string;
  original_filename: string;
  status: string;
  probe: { duration_ms: number } | null;
}

const ASPECT_BOX_CLASS: Record<string, string> = {
  "9:16": "aspect-[9/16] max-h-[420px]",
  "1:1": "aspect-square max-h-[380px]",
  "16:9": "aspect-video max-h-[360px] w-full",
  "4:5": "aspect-[4/5] max-h-[400px]",
};

function VideoEditorInner() {
  const searchParams = useSearchParams();
  const initialProjectId = searchParams.get("projectId") || "";
  const initialClipId = searchParams.get("clipId") || "";

  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState(initialProjectId);
  const [clips, setClips] = useState<ClipDetail[]>([]);
  const [clip, setClip] = useState<ClipDetail | null>(null);
  const [brandKits, setBrandKits] = useState<BrandKit[]>([]);
  const [mediaAssets, setMediaAssets] = useState<MediaMinimal[]>([]);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playheadMs, setPlayheadMs] = useState(0);
  const [showSafeZone, setShowSafeZone] = useState(true);

  // NL Editing Assistant
  const [nlInput, setNlInput] = useState("");
  const [nlHistory, setNlHistory] = useState<Array<{ cmd: string; result: string; applied: boolean }>>([]);
  const [nlBusy, setNlBusy] = useState(false);

  // Render controls
  const [preset, setPreset] = useState<"fast" | "standard">("standard");
  const [activeRender, setActiveRender] = useState<RenderJob | null>(null);

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadClipById = useCallback(async (cid: string) => {
    try {
      const detail = await apiRequest<ClipDetail>(`/editor/clips/${cid}`);
      setClip(detail);
      setPlayheadMs(0);
      if (detail.renders?.[0] && !["succeeded", "failed", "cancelled"].includes(detail.renders[0].status)) {
        setActiveRender(detail.renders[0]);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load clip");
    }
  }, []);

  const loadProjectClips = useCallback(
    async (pid: string, preferClipId?: string) => {
      if (!pid) return;
      try {
        const [clipRows, mediaRows] = await Promise.all([
          apiRequest<ClipDetail[]>(`/editor/projects/${pid}/clips`),
          apiRequest<MediaMinimal[]>(`/media/projects/${pid}`),
        ]);
        setClips(clipRows);
        setMediaAssets(mediaRows.filter((m) => m.status === "ready"));
        const target =
          clipRows.find((c) => c.id === (preferClipId || initialClipId)) || clipRows[0] || null;
        if (target) {
          setClip(target);
        } else {
          setClip(null);
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.detail : "Failed to load project clips");
      }
    },
    [initialClipId]
  );

  useEffect(() => {
    void (async () => {
      try {
        const [projRows, kits] = await Promise.all([
          apiRequest<ProjectItem[]>("/projects?status=active"),
          apiRequest<BrandKit[]>("/brand-kits"),
        ]);
        setProjects(projRows);
        setBrandKits(kits);
        const chosen = initialProjectId || projRows[0]?.id || "";
        if (chosen) {
          setSelectedProjectId(chosen);
          await loadProjectClips(chosen, initialClipId);
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.detail : "Failed to initialize editor");
      }
    })();
  }, [initialClipId, initialProjectId, loadProjectClips]);

  // Poll running render job
  useEffect(() => {
    if (!activeRender || ["succeeded", "failed", "cancelled"].includes(activeRender.status)) {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const latest = await apiRequest<RenderJob>(`/editor/renders/${activeRender.id}`);
        setActiveRender(latest);
        if (["succeeded", "failed", "cancelled"].includes(latest.status)) {
          window.clearInterval(timer);
          if (clip) await loadClipById(clip.id);
          if (latest.status === "failed") {
            setError(latest.error_message || "Render failed");
          } else if (latest.status === "succeeded") {
            setNotice("MP4 export rendered and validated via FFprobe.");
          }
        }
      } catch {
        window.clearInterval(timer);
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [activeRender, clip, loadClipById]);

  // Sync HTML5 video bounds to clip trim window
  const clipId = clip?.id;
  const clipStartMs = clip?.start_ms;
  const clipVolume = clip?.audio_config_json?.volume;
  useEffect(() => {
    const el = videoRef.current;
    if (!el || clipId === undefined || clipStartMs === undefined) return;
    el.currentTime = clipStartMs / 1000;
    el.volume = Math.min(1, Math.max(0, clipVolume ?? 1));
  }, [clipId, clipStartMs, clipVolume]);

  const handleTimeUpdate = () => {
    const el = videoRef.current;
    if (!el || !clip) return;
    const ms = el.currentTime * 1000;
    if (ms >= clip.end_ms) {
      el.pause();
      el.currentTime = clip.start_ms / 1000;
      setIsPlaying(false);
      setPlayheadMs(0);
    } else {
      setPlayheadMs(Math.max(0, ms - clip.start_ms));
    }
  };

  const togglePlay = () => {
    const el = videoRef.current;
    if (!el || !clip) return;
    if (el.paused) {
      if (el.currentTime * 1000 < clip.start_ms || el.currentTime * 1000 >= clip.end_ms) {
        el.currentTime = clip.start_ms / 1000;
      }
      void el.play();
      setIsPlaying(true);
    } else {
      el.pause();
      setIsPlaying(false);
    }
  };

  const handleCreateManualClip = async (mediaId: string) => {
    const targetMedia = mediaAssets.find((m) => m.id === mediaId);
    if (!targetMedia || !selectedProjectId) return;
    const endMs = Math.min(30000, targetMedia.probe?.duration_ms || 10000);
    try {
      const created = await apiRequest<ClipDetail>(`/editor/projects/${selectedProjectId}/clips`, {
        method: "POST",
        body: JSON.stringify({
          media_asset_id: mediaId,
          title: `Clip from ${targetMedia.original_filename}`,
          start_ms: 0,
          end_ms: endMs,
          aspect_ratio: "9:16",
        }),
      });
      await loadProjectClips(selectedProjectId, created.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to create manual clip");
    }
  };

  const handleSaveEdits = async () => {
    if (!clip) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await apiRequest<ClipDetail>(`/editor/clips/${clip.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          title: clip.title,
          start_ms: clip.start_ms,
          end_ms: clip.end_ms,
          aspect_ratio: clip.aspect_ratio,
          crop_config: clip.crop_config,
          captions_json: clip.captions_json,
          caption_style_json: clip.caption_style_json,
          overlays_json: clip.overlays_json,
          audio_config_json: clip.audio_config_json,
          brand_kit_id: clip.brand_kit_id,
          summary: "Manual editor save",
        }),
      });
      setClip(updated);
      setNotice(`Saved edit version v${updated.version_count}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to save edits");
    } finally {
      setSaving(false);
    }
  };

  const handleUndo = async () => {
    if (!clip) return;
    setError(null);
    try {
      const reverted = await apiRequest<ClipDetail>(`/editor/clips/${clip.id}/undo`, { method: "POST" });
      setClip(reverted);
      setNotice(`Reverted to version v${reverted.version_count}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Nothing to undo");
    }
  };

  const handleNlSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!clip || !nlInput.trim()) return;
    const cmd = nlInput.trim();
    setNlBusy(true);
    setError(null);
    try {
      const res = await apiRequest<{
        applied: boolean;
        message: string;
        operations: string[];
        clip: ClipDetail;
      }>(`/editor/clips/${clip.id}/nl-edit`, {
        method: "POST",
        body: JSON.stringify({ command: cmd }),
      });
      setClip(res.clip);
      setNlHistory((prev) => [{ cmd, result: res.message, applied: res.applied }, ...prev]);
      if (res.applied) {
        setNlInput("");
        setNotice(res.message);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "NL assistant failed");
    } finally {
      setNlBusy(false);
    }
  };

  const handleStartRender = async () => {
    if (!clip) return;
    setError(null);
    setNotice(null);
    await handleSaveEdits();
    try {
      const rjob = await apiRequest<RenderJob>(`/editor/clips/${clip.id}/render`, {
        method: "POST",
        body: JSON.stringify({ preset_name: preset, format: "mp4" }),
      });
      setActiveRender(rjob);
      await loadClipById(clip.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to start FFmpeg render");
    }
  };

  const activeCaption = clip?.captions_json.find(
    (c) => playheadMs >= c.start_ms && playheadMs <= c.end_ms
  );
  const watermarkText = clip?.overlays_json.find((o) => o.type === "watermark")?.text;
  const centerX = clip?.crop_config?.center_x ?? 0.5;

  return (
    <AppShell
      title="Video Editor & Render Studio"
      subtitle="Frame-accurate trimming, smart 9:16 crop, captions, natural-language EDL commands, and verified FFmpeg export"
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select project"
            value={selectedProjectId}
            onChange={(e) => {
              setSelectedProjectId(e.target.value);
              void loadProjectClips(e.target.value);
            }}
            className="focus-ring studio-inset rounded-lg px-3 py-2 text-xs text-white"
          >
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </select>
          {clips.length > 0 && (
            <select
              aria-label="Select clip"
              value={clip?.id || ""}
              onChange={(e) => void loadClipById(e.target.value)}
              className="focus-ring studio-inset rounded-lg px-3 py-2 text-xs text-white"
            >
              {clips.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
          )}
        </div>
      }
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

      {!clip ? (
        <div className="studio-panel rounded-xl p-8 text-center">
          <Video className="mx-auto h-8 w-8 text-slate-500" />
          <h2 className="mt-3 font-display text-lg font-semibold text-white">No clips in this project yet</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-slate-400">
            Select a candidate highlight from AI Studio or create a manual clip directly from a ready video.
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-3">
            <Link
              href={`/studio?projectId=${selectedProjectId}`}
              className="focus-ring inline-flex items-center gap-2 rounded-lg bg-indigo-studio px-4 py-2 text-sm font-semibold text-white"
            >
              <Sparkles className="h-4 w-4" />
              Open AI Studio
            </Link>
            {mediaAssets.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => void handleCreateManualClip(m.id)}
                className="focus-ring inline-flex items-center gap-2 rounded-lg border border-hairline bg-anodized px-4 py-2 text-sm text-white"
              >
                <Plus className="h-4 w-4 text-sky-400" />
                Manual Clip: {m.original_filename}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div className="grid gap-6 xl:grid-cols-12">
          {/* Left: Preview Stage & Timeline */}
          <div className="space-y-5 xl:col-span-7">
            <section className="studio-panel rounded-xl p-5">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <input
                  type="text"
                  value={clip.title}
                  onChange={(e) => setClip({ ...clip, title: e.target.value })}
                  aria-label="Clip title"
                  className="focus-ring studio-inset max-w-xs flex-1 rounded-lg px-3 py-1.5 font-display text-sm font-semibold text-white"
                />
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs text-slate-400">v{clip.version_count}</span>
                  <button
                    type="button"
                    onClick={() => void handleUndo()}
                    className="focus-ring inline-flex items-center gap-1 rounded-lg border border-hairline bg-obsidian px-2.5 py-1.5 text-xs text-slate-300 hover:text-white"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Undo
                  </button>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => void handleSaveEdits()}
                    className="focus-ring inline-flex items-center gap-1 rounded-lg bg-indigo-studio px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-deep"
                  >
                    <Save className="h-3.5 w-3.5" />
                    {saving ? "Saving..." : "Save"}
                  </button>
                </div>
              </div>

              {/* Aspect-Ratio Preview Viewport */}
              <div className="studio-inset flex flex-col items-center justify-center rounded-xl p-4">
                <div
                  className={`relative overflow-hidden rounded-xl border border-slate-700 bg-black shadow-hardware ${
                    ASPECT_BOX_CLASS[clip.aspect_ratio] || ASPECT_BOX_CLASS["9:16"]
                  }`}
                >
                  {clip.source_preview_url ? (
                    <video
                      ref={videoRef}
                      src={clip.source_preview_url}
                      onTimeUpdate={handleTimeUpdate}
                      onEnded={() => setIsPlaying(false)}
                      playsInline
                      className="h-full w-full object-cover"
                      style={{ objectPosition: `${Math.round(centerX * 100)}% 50%` }}
                    />
                  ) : (
                    <div className="flex h-full items-center justify-center text-xs text-slate-500">
                      Preview unavailable
                    </div>
                  )}

                  {showSafeZone && (
                    <div className="pointer-events-none absolute inset-4 rounded border border-dashed border-sky-400/35" />
                  )}

                  {watermarkText && (
                    <div className="pointer-events-none absolute right-3 top-3 rounded bg-black/60 px-2 py-0.5 font-mono text-[11px] text-white">
                      {watermarkText}
                    </div>
                  )}

                  {clip.caption_style_json?.enabled !== false && activeCaption && (
                    <div
                      className={`pointer-events-none absolute inset-x-4 text-center ${
                        clip.caption_style_json?.position === "top"
                          ? "top-8"
                          : clip.caption_style_json?.position === "middle"
                            ? "top-1/2 -translate-y-1/2"
                            : "bottom-8"
                      }`}
                    >
                      <span
                        className="inline-block rounded bg-black/75 px-2.5 py-1 font-semibold shadow"
                        style={{
                          color: clip.caption_style_json?.primary_color || "#FFFFFF",
                          fontSize: `${Math.max(13, Math.round((clip.caption_style_json?.font_size || 46) * 0.36))}px`,
                          textTransform: clip.caption_style_json?.uppercase ? "uppercase" : "none",
                        }}
                      >
                        {activeCaption.text}
                      </span>
                    </div>
                  )}
                </div>

                {/* Transport & Aspect Switcher */}
                <div className="mt-4 flex w-full flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={togglePlay}
                      className="focus-ring inline-flex items-center gap-1.5 rounded-lg bg-anodized px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                    >
                      {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                      {isPlaying ? "Pause" : "Play Clip"}
                    </button>
                    <span className="font-mono text-xs text-slate-400">
                      {formatMsToTimecode(playheadMs)} / {formatMsToTimecode(clip.end_ms - clip.start_ms)}
                    </span>
                  </div>

                  <div className="flex items-center gap-1 rounded-lg border border-hairline bg-obsidian p-1 text-xs">
                    {(["9:16", "1:1", "4:5", "16:9"] as const).map((ar) => (
                      <button
                        key={ar}
                        type="button"
                        onClick={() => setClip({ ...clip, aspect_ratio: ar })}
                        className={`focus-ring rounded px-2.5 py-1 font-mono ${
                          clip.aspect_ratio === ar ? "bg-indigo-studio text-white" : "text-slate-400 hover:text-white"
                        }`}
                      >
                        {ar}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Trim & Reframe Controls */}
              <div className="mt-4 grid gap-4 sm:grid-cols-3">
                <div>
                  <label className="block text-[11px] font-mono text-slate-400">
                    START ({formatMsToTimecode(clip.start_ms)})
                  </label>
                  <input
                    type="range"
                    min={0}
                    max={Math.max(0, clip.end_ms - 1000)}
                    step={250}
                    value={clip.start_ms}
                    onChange={(e) => setClip({ ...clip, start_ms: Number(e.target.value) })}
                    className="mt-1 w-full accent-indigo-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-mono text-slate-400">
                    END ({formatMsToTimecode(clip.end_ms)})
                  </label>
                  <input
                    type="range"
                    min={clip.start_ms + 1000}
                    max={clip.source_duration_ms || clip.end_ms}
                    step={250}
                    value={clip.end_ms}
                    onChange={(e) => setClip({ ...clip, end_ms: Number(e.target.value) })}
                    className="mt-1 w-full accent-indigo-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-mono text-slate-400">
                    SUBJECT PAN X ({Math.round(centerX * 100)}%)
                  </label>
                  <input
                    type="range"
                    min={0.15}
                    max={0.85}
                    step={0.05}
                    value={centerX}
                    onChange={(e) =>
                      setClip({
                        ...clip,
                        crop_config: { ...clip.crop_config, mode: "manual", center_x: Number(e.target.value) },
                      })
                    }
                    className="mt-1 w-full accent-sky-400"
                  />
                </div>
              </div>
            </section>

            {/* Caption Editor */}
            <section className="studio-panel rounded-xl p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-display text-base font-semibold text-white">Captions & Brand Styling</h2>
                <div className="flex items-center gap-2 text-xs">
                  <label className="flex items-center gap-1.5 text-slate-300">
                    <input
                      type="checkbox"
                      checked={showSafeZone}
                      onChange={(e) => setShowSafeZone(e.target.checked)}
                    />
                    Safe zone
                  </label>
                  <button
                    type="button"
                    onClick={() =>
                      setClip({
                        ...clip,
                        captions_json: [
                          ...clip.captions_json,
                          {
                            id: `cap-${Date.now()}`,
                            start_ms: 0,
                            end_ms: Math.min(2500, clip.end_ms - clip.start_ms),
                            text: "New caption line",
                          },
                        ],
                      })
                    }
                    className="focus-ring inline-flex items-center gap-1 rounded-md border border-hairline bg-anodized px-2.5 py-1 text-white"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Add Line
                  </button>
                </div>
              </div>

              <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                <div>
                  <label className="text-slate-400">Position</label>
                  <select
                    value={clip.caption_style_json?.position || "bottom"}
                    onChange={(e) =>
                      setClip({
                        ...clip,
                        caption_style_json: {
                          ...clip.caption_style_json,
                          position: e.target.value as "top" | "middle" | "bottom",
                        },
                      })
                    }
                    className="focus-ring studio-inset mt-1 w-full rounded-md px-2 py-1.5 text-white"
                  >
                    <option value="bottom">Bottom</option>
                    <option value="middle">Middle</option>
                    <option value="top">Top</option>
                  </select>
                </div>
                <div>
                  <label className="text-slate-400">Font Size</label>
                  <input
                    type="number"
                    min={24}
                    max={76}
                    value={clip.caption_style_json?.font_size || 46}
                    onChange={(e) =>
                      setClip({
                        ...clip,
                        caption_style_json: { ...clip.caption_style_json, font_size: Number(e.target.value) },
                      })
                    }
                    className="focus-ring studio-inset mt-1 w-full rounded-md px-2 py-1.5 font-mono text-white"
                  />
                </div>
                <div>
                  <label className="text-slate-400">Brand Kit</label>
                  <select
                    value={clip.brand_kit_id || ""}
                    onChange={(e) => setClip({ ...clip, brand_kit_id: e.target.value || null })}
                    className="focus-ring studio-inset mt-1 w-full rounded-md px-2 py-1.5 text-white"
                  >
                    <option value="">None</option>
                    {brandKits.map((k) => (
                      <option key={k.id} value={k.id}>
                        {k.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="text-slate-400">Audio Gain ({clip.audio_config_json?.volume ?? 1}x)</label>
                  <input
                    type="range"
                    min={0}
                    max={2}
                    step={0.1}
                    value={clip.audio_config_json?.volume ?? 1}
                    onChange={(e) =>
                      setClip({
                        ...clip,
                        audio_config_json: { ...clip.audio_config_json, volume: Number(e.target.value) },
                      })
                    }
                    className="mt-2.5 w-full accent-indigo-500"
                  />
                </div>
              </div>

              <div className="mt-4 max-h-64 space-y-2 overflow-y-auto pr-1">
                {clip.captions_json.map((cap, idx) => (
                  <div key={cap.id || idx} className="studio-inset flex items-center gap-2 rounded-lg p-2">
                    <input
                      type="number"
                      min={0}
                      value={cap.start_ms}
                      onChange={(e) => {
                        const next = [...clip.captions_json];
                        next[idx] = { ...cap, start_ms: Number(e.target.value) };
                        setClip({ ...clip, captions_json: next });
                      }}
                      className="w-16 rounded bg-graphite px-1.5 py-1 font-mono text-[11px] text-sky-400"
                      aria-label="Caption start ms"
                    />
                    <input
                      type="number"
                      min={100}
                      value={cap.end_ms}
                      onChange={(e) => {
                        const next = [...clip.captions_json];
                        next[idx] = { ...cap, end_ms: Number(e.target.value) };
                        setClip({ ...clip, captions_json: next });
                      }}
                      className="w-16 rounded bg-graphite px-1.5 py-1 font-mono text-[11px] text-sky-400"
                      aria-label="Caption end ms"
                    />
                    <input
                      type="text"
                      value={cap.text}
                      onChange={(e) => {
                        const next = [...clip.captions_json];
                        next[idx] = { ...cap, text: e.target.value };
                        setClip({ ...clip, captions_json: next });
                      }}
                      className="flex-1 bg-transparent text-xs text-white outline-none"
                      aria-label="Caption text"
                    />
                    <button
                      type="button"
                      onClick={() =>
                        setClip({
                          ...clip,
                          captions_json: clip.captions_json.filter((_, i) => i !== idx),
                        })
                      }
                      className="p-1 text-slate-500 hover:text-rose-400"
                      aria-label="Remove caption"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </section>
          </div>

          {/* Right: Natural-Language AI Assistant & Export Render Queue */}
          <div className="space-y-5 xl:col-span-5">
            <section className="studio-panel rounded-xl p-5">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-sky-400" />
                <h2 className="font-display text-base font-semibold text-white">
                  Natural-Language Editing Assistant
                </h2>
              </div>
              <p className="mt-1 text-xs text-slate-400">
                Issues real structured EDL patches directly to the clip timeline and version history.
              </p>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {[
                  "change aspect ratio to 9:16",
                  "move captions to top",
                  "trim start by 1 seconds",
                  "set caption color to yellow",
                  "add watermark @Studio",
                ].map((ex) => (
                  <button
                    key={ex}
                    type="button"
                    onClick={() => setNlInput(ex)}
                    className="rounded-md border border-hairline bg-obsidian px-2 py-1 font-mono text-[11px] text-slate-300 hover:border-slate-500"
                  >
                    {ex}
                  </button>
                ))}
              </div>

              <form onSubmit={handleNlSubmit} className="mt-3 flex gap-2">
                <input
                  type="text"
                  value={nlInput}
                  onChange={(e) => setNlInput(e.target.value)}
                  placeholder="e.g. trim end by 2s and set captions uppercase"
                  className="focus-ring studio-inset flex-1 rounded-lg px-3 py-2 text-xs text-white"
                />
                <button
                  type="submit"
                  disabled={nlBusy}
                  className="focus-ring inline-flex items-center gap-1.5 rounded-lg bg-indigo-studio px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-deep disabled:opacity-60"
                >
                  <Send className="h-3.5 w-3.5" />
                  Apply
                </button>
              </form>

              {nlHistory.length > 0 && (
                <div className="mt-4 max-h-44 space-y-2 overflow-y-auto">
                  {nlHistory.map((item, idx) => (
                    <div key={idx} className="studio-inset rounded-lg p-2.5 text-xs">
                      <p className="font-mono text-[11px] text-slate-400">&gt; {item.cmd}</p>
                      <p className={`mt-1 ${item.applied ? "text-emerald-300" : "text-amber-300"}`}>
                        {item.result}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Background Render & Exports */}
            <section className="studio-panel rounded-xl p-5">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 font-display text-base font-semibold text-white">
                  <Sliders className="h-4 w-4 text-indigo-400" />
                  Render & Export MP4
                </h2>
                <StatusPill label={clip.aspect_ratio} tone="info" />
              </div>

              <div className="mt-4 flex items-center gap-3">
                <select
                  value={preset}
                  onChange={(e) => setPreset(e.target.value as "fast" | "standard")}
                  aria-label="Export quality preset"
                  className="focus-ring studio-inset flex-1 rounded-lg px-3 py-2 text-xs text-white"
                >
                  <option value="standard">Master Export (1080p • H.264 + AAC)</option>
                  <option value="fast">Fast Draft (720p • H.264 + AAC)</option>
                </select>
                <button
                  type="button"
                  onClick={() => void handleStartRender()}
                  className="focus-ring inline-flex items-center gap-1.5 rounded-lg bg-indigo-studio px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-deep"
                >
                  Render Clip
                </button>
              </div>

              {activeRender && !["succeeded", "failed", "cancelled"].includes(activeRender.status) && (
                <div className="studio-inset mt-4 rounded-lg p-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="flex items-center gap-1.5 text-sky-300">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      {activeRender.stage_message}
                    </span>
                    <span className="font-mono text-white">{activeRender.progress}%</span>
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-graphite">
                    <div className="h-full bg-sky-400 transition-all" style={{ width: `${activeRender.progress}%` }} />
                  </div>
                </div>
              )}

              <div className="mt-4 space-y-3">
                {clip.renders.length === 0 ? (
                  <p className="text-xs text-slate-400">
                    No exports yet. Click Render Clip to assemble an MP4 with your edits and captions.
                  </p>
                ) : (
                  clip.renders.map((rj) => (
                    <div key={rj.id} className="studio-inset rounded-xl p-3">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-mono text-white">{rj.resolution} • {rj.preset_name}</span>
                        <StatusPill
                          label={rj.status}
                          tone={rj.status === "succeeded" ? "success" : rj.status === "failed" ? "danger" : "info"}
                        />
                      </div>
                      {rj.error_message && (
                        <p className="mt-1 text-xs text-rose-300">{rj.error_message}</p>
                      )}
                      {rj.output_asset && (
                        <div className="mt-3 space-y-2.5">
                          <video
                            src={rj.output_asset.stream_url}
                            controls
                            preload="metadata"
                            className="max-h-60 w-full rounded-lg border border-hairline bg-black"
                          />
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                            <span className="font-mono">
                              {formatBytes(rj.output_asset.size_bytes)} • verified={String(rj.output_asset.probe_verified)}
                            </span>
                            <div className="flex items-center gap-2">
                              <a
                                href={rj.output_asset.download_url}
                                download
                                className="focus-ring inline-flex items-center gap-1 rounded-md border border-hairline bg-anodized px-2.5 py-1 font-medium text-white hover:border-slate-500"
                              >
                                <Download className="h-3.5 w-3.5" />
                                Download MP4
                              </a>
                              <Link
                                href={`/social?renderAssetId=${rj.output_asset.id}`}
                                className="focus-ring inline-flex items-center gap-1 rounded-md bg-indigo-studio px-2.5 py-1 font-medium text-white hover:bg-indigo-deep"
                              >
                                <Share2 className="h-3.5 w-3.5" />
                                Publish
                              </Link>
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            </section>
          </div>
        </div>
      )}
    </AppShell>
  );
}

export default function EditorPage() {
  return (
    <RequireAuth>
      <Suspense fallback={<div className="flex min-h-screen items-center justify-center bg-obsidian text-sm text-slate-400">Loading Editor...</div>}>
        <VideoEditorInner />
      </Suspense>
    </RequireAuth>
  );
}
