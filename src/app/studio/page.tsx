"use client";

import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  FileVideo,
  Link2,
  Loader2,
  Scissors,
  Sparkles,
  Trash2,
  Upload,
  XCircle,
} from "lucide-react";
import { AppShell } from "@/components/ui/AppShell";
import { RequireAuth } from "@/components/ui/RequireAuth";
import { StatusPill } from "@/components/ui/StatusPill";
import {
  API_BASE,
  ApiError,
  apiRequest,
  formatBytes,
  formatMsToTimecode,
  getStoredAccessToken,
  ProjectItem,
} from "@/features/shared/api";

interface MediaProbe {
  duration_ms: number;
  width: number;
  height: number;
  fps: floatNumber;
  video_codec: string | null;
  audio_codec: string | null;
  has_audio: boolean;
  rotation: number;
  bitrate: number;
}

type floatNumber = number;

interface MediaAsset {
  id: string;
  project_id: string;
  source_type: string;
  source_url: string | null;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  status: string;
  error_message: string | null;
  probe: MediaProbe | null;
  preview_url: string | null;
  thumbnail_url: string | null;
}

interface TranscriptSegment {
  id: string;
  idx: number;
  start_ms: number;
  end_ms: number;
  text: string;
  confidence: number;
}

interface TranscriptData {
  id: string;
  media_asset_id: string;
  provider: string;
  model_name: string;
  language: string;
  detected_language: string | null;
  confidence_avg: number;
  full_text: string;
  warnings: string[];
  segments: TranscriptSegment[];
}

interface ClipCandidate {
  id: string;
  project_id: string;
  media_asset_id: string;
  start_ms: number;
  end_ms: number;
  title: string;
  hook_text: string;
  transcript_excerpt: string;
  language: string;
  topic_tags: string[];
  reason: string;
  estimated_score: number;
  score_explanation: string;
  warnings: string[];
  status: string;
}

interface JobInfo {
  id: string;
  job_type: string;
  status: string;
  stage: string;
  progress: number;
  error_message: string | null;
}

function AIStudioInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialProjectId = searchParams.get("projectId") || "";

  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState(initialProjectId);
  const [mediaList, setMediaList] = useState<MediaAsset[]>([]);
  const [activeMediaId, setActiveMediaId] = useState<string | null>(null);
  const [transcript, setTranscript] = useState<TranscriptData | null>(null);
  const [editedSegments, setEditedSegments] = useState<Record<string, string>>({});
  const [candidates, setCandidates] = useState<ClipCandidate[]>([]);
  const [activeJob, setActiveJob] = useState<JobInfo | null>(null);

  // Upload & URL import state
  const [rightsConfirmed, setRightsConfirmed] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [importUrl, setImportUrl] = useState("");
  const [importingUrl, setImportingUrl] = useState(false);
  const uploadAbortRef = useRef<AbortController | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Analysis options
  const [language, setLanguage] = useState("auto");
  const [targetDur, setTargetDur] = useState(30);
  const [maxClips, setMaxClips] = useState(4);
  const [topicFocus, setTopicFocus] = useState("");
  const [tone, setTone] = useState("informative");

  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [savingTranscript, setSavingTranscript] = useState(false);

  const activeMedia = mediaList.find((m) => m.id === activeMediaId) || mediaList[0] || null;

  const refreshProjectData = useCallback(async (pid: string) => {
    if (!pid) return;
    try {
      const [assets, cands] = await Promise.all([
        apiRequest<MediaAsset[]>(`/media/projects/${pid}`),
        apiRequest<ClipCandidate[]>(`/studio/projects/${pid}/candidates`),
      ]);
      setMediaList(assets);
      setCandidates(cands);
      if (assets.length > 0) {
        const targetId = assets.find((a) => a.id === activeMediaId)?.id || assets[0].id;
        setActiveMediaId(targetId);
        try {
          const tr = await apiRequest<TranscriptData>(`/studio/media/${targetId}/transcript`);
          setTranscript(tr);
          const map: Record<string, string> = {};
          for (const seg of tr.segments) map[seg.id] = seg.text;
          setEditedSegments(map);
        } catch {
          setTranscript(null);
        }
      } else {
        setActiveMediaId(null);
        setTranscript(null);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load project studio data");
    }
  }, [activeMediaId]);

  useEffect(() => {
    void (async () => {
      try {
        const rows = await apiRequest<ProjectItem[]>("/projects?status=active");
        setProjects(rows);
        const chosen = initialProjectId || rows[0]?.id || "";
        if (chosen) {
          setSelectedProjectId(chosen);
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.detail : "Failed to load projects");
      }
    })();
  }, [initialProjectId]);

  useEffect(() => {
    if (selectedProjectId) {
      void refreshProjectData(selectedProjectId);
    }
  }, [selectedProjectId, refreshProjectData]);

  // Poll active background worker job until terminal state
  useEffect(() => {
    if (!activeJob || ["succeeded", "failed", "cancelled"].includes(activeJob.status)) {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const latest = await apiRequest<JobInfo>(`/jobs/${activeJob.id}`);
        setActiveJob(latest);
        if (["succeeded", "failed", "cancelled"].includes(latest.status)) {
          window.clearInterval(timer);
          if (selectedProjectId) {
            await refreshProjectData(selectedProjectId);
          }
          if (latest.status === "failed") {
            setError(latest.error_message || "Background job failed");
          } else if (latest.status === "succeeded") {
            setNotice(`Job completed (${latest.job_type}).`);
          }
        }
      } catch {
        window.clearInterval(timer);
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [activeJob, refreshProjectData, selectedProjectId]);

  const ensureProjectSelected = async (): Promise<string | null> => {
    if (selectedProjectId) return selectedProjectId;
    const created = await apiRequest<ProjectItem>("/projects", {
      method: "POST",
      body: JSON.stringify({ title: "New Studio Project", default_language: language }),
    });
    setProjects((prev) => [created, ...prev]);
    setSelectedProjectId(created.id);
    return created.id;
  };

  const handleFileUpload = async (file: File) => {
    setError(null);
    setNotice(null);
    if (!rightsConfirmed) {
      setError("Please confirm you own or have authorized rights to process this video.");
      return;
    }

    try {
      const pid = await ensureProjectSelected();
      if (!pid) return;
      const chunkSize = 2 * 1024 * 1024; // 2MB resumable chunks
      const ctrl = new AbortController();
      uploadAbortRef.current = ctrl;
      setUploadProgress(1);

      const session = await apiRequest<{ id: string }>(`/media/projects/${pid}/upload-sessions`, {
        method: "POST",
        body: JSON.stringify({
          filename: file.name,
          mime_type: file.type || "video/mp4",
          total_bytes: file.size,
          rights_confirmed: true,
        }),
      });

      const token = getStoredAccessToken();
      let offset = 0;
      while (offset < file.size) {
        const slice = file.slice(offset, Math.min(file.size, offset + chunkSize));
        const res = await fetch(`${API_BASE}/media/upload-sessions/${session.id}/chunk?offset=${offset}`, {
          method: "PUT",
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          body: slice,
          signal: ctrl.signal,
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({ detail: "Chunk upload failed" }));
          throw new Error(err.detail || "Chunk upload failed");
        }
        offset += slice.size;
        setUploadProgress(Math.round((offset / file.size) * 100));
      }

      const completed = await apiRequest<{ media: MediaAsset; job_id: string; job_status: string }>(
        `/media/upload-sessions/${session.id}/complete`,
        { method: "POST" }
      );
      setUploadProgress(null);
      setActiveMediaId(completed.media.id);
      setActiveJob({
        id: completed.job_id,
        job_type: "media_probe",
        status: completed.job_status,
        stage: "probing",
        progress: 10,
        error_message: null,
      });
      await refreshProjectData(pid);
    } catch (err) {
      setUploadProgress(null);
      if ((err as Error).name === "AbortError") {
        setNotice("Upload cancelled.");
      } else {
        setError(err instanceof ApiError ? err.detail : (err as Error).message || "Upload failed");
      }
    }
  };

  const handleUrlImport = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    if (!rightsConfirmed) {
      setError("Please confirm you own or have authorized rights to import this source.");
      return;
    }
    setImportingUrl(true);
    try {
      const pid = await ensureProjectSelected();
      if (!pid) return;
      const res = await apiRequest<{ media: MediaAsset; job_id: string; job_status: string }>(
        `/media/projects/${pid}/import-url`,
        {
          method: "POST",
          body: JSON.stringify({ url: importUrl.trim(), rights_confirmed: true }),
        }
      );
      setImportUrl("");
      setActiveMediaId(res.media.id);
      setActiveJob({
        id: res.job_id,
        job_type: "media_probe",
        status: res.job_status,
        stage: "downloading_permitted_source",
        progress: 5,
        error_message: null,
      });
      await refreshProjectData(pid);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "URL import failed");
    } finally {
      setImportingUrl(false);
    }
  };

  const handleAnalyze = async () => {
    if (!activeMedia) return;
    setError(null);
    setNotice(null);
    try {
      const job = await apiRequest<JobInfo>(`/studio/media/${activeMedia.id}/analyze`, {
        method: "POST",
        body: JSON.stringify({
          language,
          target_duration_sec: targetDur,
          max_clips: maxClips,
          topic_focus: topicFocus.trim() || null,
          tone,
        }),
      });
      setActiveJob(job);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to start AI analysis");
    }
  };

  const handleSaveTranscript = async () => {
    if (!transcript) return;
    setSavingTranscript(true);
    setError(null);
    try {
      const updates = transcript.segments.map((s) => ({
        id: s.id,
        text: editedSegments[s.id] ?? s.text,
      }));
      const updated = await apiRequest<TranscriptData>(`/studio/transcripts/${transcript.id}/segments`, {
        method: "PATCH",
        body: JSON.stringify({ segments: updates }),
      });
      setTranscript(updated);
      setNotice("Transcript corrections saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to save transcript edits");
    } finally {
      setSavingTranscript(false);
    }
  };

  const handleOpenCandidateInEditor = async (candidateId: string) => {
    try {
      const res = await apiRequest<{ clip_id: string }>(`/studio/candidates/${candidateId}/select`, {
        method: "POST",
      });
      router.push(`/editor?clipId=${res.clip_id}&projectId=${selectedProjectId}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to open clip in editor");
    }
  };

  const handleDeleteMedia = async (mediaId: string) => {
    try {
      await apiRequest(`/media/${mediaId}`, { method: "DELETE" });
      if (selectedProjectId) await refreshProjectData(selectedProjectId);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to delete media");
    }
  };

  return (
    <AppShell
      title="AI Studio"
      subtitle="Ingest source video, verify streams, transcribe EN/HI/Hinglish speech, and generate timestamped clip candidates"
      actions={
        <select
          aria-label="Active project"
          value={selectedProjectId}
          onChange={(e) => setSelectedProjectId(e.target.value)}
          className="focus-ring studio-inset rounded-lg px-3 py-2 text-xs font-medium text-white"
        >
          {projects.length === 0 ? (
            <option value="">Auto-create project on upload</option>
          ) : (
            projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))
          )}
        </select>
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

      {/* Active Background Job Bar */}
      {activeJob && (
        <div className="studio-panel mb-6 rounded-xl p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              {["succeeded", "failed", "cancelled"].includes(activeJob.status) ? (
                <CheckCircle2 className="h-4 w-4 text-sky-400" />
              ) : (
                <Loader2 className="h-4 w-4 animate-spin text-sky-400" />
              )}
              <div>
                <p className="text-sm font-medium text-white">
                  Worker Job: <span className="font-mono">{activeJob.job_type}</span> ({activeJob.stage})
                </p>
                <p className="text-xs text-slate-400">
                  Real worker state: {activeJob.status} • {activeJob.progress}%
                </p>
              </div>
            </div>
            {!["succeeded", "failed", "cancelled"].includes(activeJob.status) && (
              <button
                type="button"
                onClick={() => void apiRequest(`/jobs/${activeJob.id}/cancel`, { method: "POST" })}
                className="focus-ring inline-flex items-center gap-1 rounded-md border border-hairline px-3 py-1 text-xs text-slate-300 hover:text-white"
              >
                <XCircle className="h-3.5 w-3.5" />
                Cancel Job
              </button>
            )}
          </div>
          <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-obsidian">
            <div
              className="h-full bg-sky-400 transition-all duration-300"
              style={{ width: `${activeJob.progress}%` }}
            />
          </div>
        </div>
      )}

      {/* Ingestion Grid */}
      <div className="grid gap-6 lg:grid-cols-12">
        <section className="studio-panel rounded-xl p-5 lg:col-span-6">
          <h2 className="font-display text-base font-semibold text-white">1. Ingest Source Video</h2>
          <p className="mt-1 text-xs text-slate-400">
            Resumable private upload (MP4, MOV, WEBM, MKV) or supported YouTube / direct video URL.
          </p>

          <label className="mt-4 flex cursor-pointer items-start gap-2.5 rounded-lg border border-hairline bg-obsidian/70 p-3 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={rightsConfirmed}
              onChange={(e) => setRightsConfirmed(e.target.checked)}
              className="mt-0.5 rounded border-slate-600 bg-obsidian text-indigo-500"
            />
            <span>
              I confirm I own or hold explicit authorization to process, transcribe, and re-publish this source media.
            </span>
          </label>

          {/* Local Upload Dropzone */}
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const f = e.dataTransfer.files?.[0];
              if (f) void handleFileUpload(f);
            }}
            className="studio-inset mt-4 flex flex-col items-center justify-center rounded-xl border-dashed border-slate-700 px-4 py-7 text-center"
          >
            <Upload className="h-7 w-7 text-sky-400" />
            <p className="mt-2 text-sm font-medium text-white">Drop video file here</p>
            <p className="mt-1 text-xs text-slate-400">Validated server-side with FFprobe • Stored privately</p>
            <input
              ref={fileInputRef}
              type="file"
              accept=".mp4,.mov,.webm,.m4v,.mkv,video/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void handleFileUpload(f);
                e.currentTarget.value = "";
              }}
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="focus-ring mt-4 rounded-lg bg-indigo-studio px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-deep"
            >
              Choose Local Video
            </button>

            {uploadProgress !== null && (
              <div className="mt-4 w-full max-w-xs space-y-2">
                <div className="flex justify-between text-xs font-mono text-slate-300">
                  <span>Uploading chunks...</span>
                  <span>{uploadProgress}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-graphite">
                  <div className="h-full bg-indigo-studio" style={{ width: `${uploadProgress}%` }} />
                </div>
                <button
                  type="button"
                  onClick={() => uploadAbortRef.current?.abort()}
                  className="text-xs text-rose-300 hover:underline"
                >
                  Cancel upload
                </button>
              </div>
            )}
          </div>

          {/* Supported URL Adapter Form */}
          <form onSubmit={handleUrlImport} className="mt-4 flex gap-2">
            <div className="relative flex-1">
              <Link2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <input
                type="url"
                required
                value={importUrl}
                onChange={(e) => setImportUrl(e.target.value)}
                placeholder="https://youtube.com/watch?v=... or direct .mp4 URL"
                className="focus-ring studio-inset w-full rounded-lg py-2 pl-9 pr-3 text-xs text-white placeholder-slate-500"
              />
            </div>
            <button
              type="submit"
              disabled={importingUrl}
              className="focus-ring rounded-lg border border-hairline bg-anodized px-3.5 py-2 text-xs font-semibold text-white hover:border-slate-500 disabled:opacity-60"
            >
              {importingUrl ? "Importing..." : "Import URL"}
            </button>
          </form>
        </section>

        {/* Source Preview & AI Options */}
        <section className="studio-panel rounded-xl p-5 lg:col-span-6">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-base font-semibold text-white">2. Source Media & AI Options</h2>
            {activeMedia && <StatusPill label={activeMedia.status} tone={activeMedia.status === "ready" ? "success" : "warning"} />}
          </div>

          {mediaList.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {mediaList.map((m) => (
                <div
                  key={m.id}
                  className={`inline-flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs ${
                    activeMedia?.id === m.id
                      ? "border-indigo-400/60 bg-indigo-500/15 text-white"
                      : "border-hairline bg-obsidian text-slate-300"
                  }`}
                >
                  <button type="button" onClick={() => setActiveMediaId(m.id)} className="flex items-center gap-1.5">
                    <FileVideo className="h-3.5 w-3.5 text-sky-400" />
                    <span className="max-w-[140px] truncate">{m.original_filename}</span>
                  </button>
                  <button
                    type="button"
                    aria-label="Delete media"
                    onClick={() => void handleDeleteMedia(m.id)}
                    className="text-slate-500 hover:text-rose-400"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          )}

          {activeMedia ? (
            <div className="mt-4 space-y-4">
              {activeMedia.preview_url ? (
                <video
                  src={activeMedia.preview_url}
                  controls
                  preload="metadata"
                  className="aspect-video w-full rounded-lg border border-hairline bg-black"
                />
              ) : (
                <div className="studio-inset flex aspect-video items-center justify-center rounded-lg text-xs text-slate-400">
                  {activeMedia.error_message || "Media processing or awaiting probe..."}
                </div>
              )}

              {activeMedia.probe && (
                <div className="grid grid-cols-4 gap-2 rounded-lg border border-hairline bg-obsidian/70 p-2.5 text-center text-[11px]">
                  <div>
                    <p className="font-mono text-white">{formatMsToTimecode(activeMedia.probe.duration_ms)}</p>
                    <p className="text-slate-400">Duration</p>
                  </div>
                  <div>
                    <p className="font-mono text-white">
                      {activeMedia.probe.width}×{activeMedia.probe.height}
                    </p>
                    <p className="text-slate-400">Resolution</p>
                  </div>
                  <div>
                    <p className="font-mono text-white">{activeMedia.probe.fps} fps</p>
                    <p className="text-slate-400">{activeMedia.probe.video_codec || "video"}</p>
                  </div>
                  <div>
                    <p className="font-mono text-white">{formatBytes(activeMedia.size_bytes)}</p>
                    <p className="text-slate-400">{activeMedia.probe.has_audio ? "Audio OK" : "Silent"}</p>
                  </div>
                </div>
              )}

              <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                <div>
                  <label className="text-slate-400">Language</label>
                  <select
                    value={language}
                    onChange={(e) => setLanguage(e.target.value)}
                    className="focus-ring studio-inset mt-1 w-full rounded-md px-2 py-1.5 text-white"
                  >
                    <option value="auto">Auto</option>
                    <option value="en">English</option>
                    <option value="hi">Hindi</option>
                    <option value="hi-en">Hinglish</option>
                  </select>
                </div>
                <div>
                  <label className="text-slate-400">Clip Target (s)</label>
                  <input
                    type="number"
                    min={5}
                    max={180}
                    value={targetDur}
                    onChange={(e) => setTargetDur(Number(e.target.value))}
                    className="focus-ring studio-inset mt-1 w-full rounded-md px-2 py-1.5 font-mono text-white"
                  />
                </div>
                <div>
                  <label className="text-slate-400">Max Clips</label>
                  <input
                    type="number"
                    min={1}
                    max={12}
                    value={maxClips}
                    onChange={(e) => setMaxClips(Number(e.target.value))}
                    className="focus-ring studio-inset mt-1 w-full rounded-md px-2 py-1.5 font-mono text-white"
                  />
                </div>
                <div>
                  <label className="text-slate-400">Tone</label>
                  <select
                    value={tone}
                    onChange={(e) => setTone(e.target.value)}
                    className="focus-ring studio-inset mt-1 w-full rounded-md px-2 py-1.5 text-white"
                  >
                    <option value="informative">Informative</option>
                    <option value="storytelling">Storytelling</option>
                    <option value="punchy">Punchy Hook</option>
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                <input
                  type="text"
                  value={topicFocus}
                  onChange={(e) => setTopicFocus(e.target.value)}
                  placeholder="Optional topic filter (e.g., AI workflows, pricing mistakes)"
                  className="focus-ring studio-inset flex-1 rounded-lg px-3 py-2 text-xs text-white"
                />
                <button
                  type="button"
                  disabled={activeMedia.status !== "ready"}
                  onClick={() => void handleAnalyze()}
                  className="focus-ring inline-flex items-center gap-2 rounded-lg bg-indigo-studio px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-deep disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Analyze & Generate Clips
                </button>
              </div>
            </div>
          ) : (
            <div className="studio-inset mt-4 flex h-56 items-center justify-center rounded-xl text-xs text-slate-400">
              Upload or import a video on the left to inspect probed metadata and generate highlights.
            </div>
          )}
        </section>
      </div>

      {/* Transcript & Candidates Section */}
      <div className="mt-6 grid gap-6 lg:grid-cols-12">
        <section className="studio-panel rounded-xl p-5 lg:col-span-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-display text-base font-semibold text-white">3. Timestamped Transcript</h2>
              {transcript && (
                <p className="text-[11px] font-mono text-slate-400">
                  {transcript.provider} ({transcript.model_name}) • lang={transcript.language} • conf={transcript.confidence_avg}
                </p>
              )}
            </div>
            {transcript && transcript.segments.length > 0 && (
              <button
                type="button"
                disabled={savingTranscript}
                onClick={() => void handleSaveTranscript()}
                className="focus-ring rounded-md border border-hairline bg-anodized px-3 py-1.5 text-xs font-medium text-white hover:border-slate-500"
              >
                {savingTranscript ? "Saving..." : "Save Corrections"}
              </button>
            )}
          </div>

          {transcript?.warnings?.map((w, i) => (
            <div key={i} className="mt-3 rounded-lg border border-amber-500/35 bg-amber-950/40 p-2.5 text-xs text-amber-200">
              {w}
            </div>
          ))}

          {transcript && transcript.segments.length > 0 ? (
            <div className="mt-4 max-h-96 space-y-2.5 overflow-y-auto pr-1">
              {transcript.segments.map((seg) => (
                <div key={seg.id} className="studio-inset rounded-lg p-2.5">
                  <div className="mb-1 flex items-center justify-between font-mono text-[11px] text-sky-400">
                    <span>
                      {formatMsToTimecode(seg.start_ms)} → {formatMsToTimecode(seg.end_ms)}
                    </span>
                    <span className="text-slate-500">conf {seg.confidence}</span>
                  </div>
                  <textarea
                    rows={2}
                    value={editedSegments[seg.id] ?? seg.text}
                    onChange={(e) =>
                      setEditedSegments((prev) => ({ ...prev, [seg.id]: e.target.value }))
                    }
                    className="focus-ring w-full rounded bg-transparent text-xs text-slate-100 outline-none"
                  />
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-4 text-xs text-slate-400">
              Run AI Analysis above to generate timestamped speech segments.
            </p>
          )}
        </section>

        <section className="studio-panel rounded-xl p-5 lg:col-span-7">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-display text-base font-semibold text-white">4. AI Clip Candidates</h2>
              <p className="text-xs text-slate-400">
                Suitability scores are heuristic estimates traced to source timestamps, never guaranteed virality.
              </p>
            </div>
            <span className="font-mono text-xs text-sky-400">{candidates.length} candidate(s)</span>
          </div>

          {candidates.length === 0 ? (
            <div className="studio-inset mt-4 flex h-48 items-center justify-center rounded-xl text-xs text-slate-400">
              No highlight candidates yet. Analyze a ready source video to propose short clips.
            </div>
          ) : (
            <div className="mt-4 space-y-3">
              {candidates.map((c) => (
                <div key={c.id} className="studio-inset rounded-xl p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1 font-mono text-xs text-sky-400">
                          <Clock className="h-3.5 w-3.5" />
                          {formatMsToTimecode(c.start_ms)} – {formatMsToTimecode(c.end_ms)}
                        </span>
                        <StatusPill label={`Score ${c.estimated_score}/100`} tone="info" />
                        <StatusPill label={c.status} tone={c.status === "selected" ? "success" : "neutral"} />
                      </div>
                      <h3 className="mt-2 font-display text-sm font-semibold text-white">{c.title}</h3>
                    </div>

                    <button
                      type="button"
                      onClick={() => void handleOpenCandidateInEditor(c.id)}
                      className="focus-ring inline-flex items-center gap-1.5 rounded-lg bg-indigo-studio px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-deep"
                    >
                      <Scissors className="h-3.5 w-3.5" />
                      Open in Editor
                    </button>
                  </div>

                  <p className="mt-2 text-xs text-slate-300">{c.transcript_excerpt}</p>
                  <p className="mt-2 text-[11px] text-slate-400">{c.reason}</p>
                  <p className="mt-1 font-mono text-[11px] text-slate-500">{c.score_explanation}</p>

                  {c.topic_tags.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {c.topic_tags.map((t) => (
                        <span key={t} className="rounded bg-slate-900 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                          #{t}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}

export default function StudioPage() {
  return (
    <RequireAuth>
      <Suspense fallback={<div className="flex min-h-screen items-center justify-center bg-obsidian text-sm text-slate-400">Loading AI Studio...</div>}>
        <AIStudioInner />
      </Suspense>
    </RequireAuth>
  );
}
