"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Archive,
  Film,
  FolderPlus,
  Search,
  Scissors,
  Sparkles,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/ui/AppShell";
import { RequireAuth } from "@/components/ui/RequireAuth";
import { StatusPill } from "@/components/ui/StatusPill";
import { ApiError, apiRequest, ProjectItem } from "@/features/shared/api";
import { useAuth } from "@/features/shared/auth-context";

function DashboardContent() {
  const router = useRouter();
  const { workspace } = useAuth();
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"active" | "archived" | "all">("active");
  const [showCreate, setShowCreate] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newLang, setNewLang] = useState("auto");
  const [newDesc, setNewDesc] = useState("");
  const [creating, setCreating] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const loadProjects = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ status: statusFilter });
      if (search.trim()) params.set("q", search.trim());
      const rows = await apiRequest<ProjectItem[]>(`/projects?${params.toString()}`);
      setProjects(rows);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load projects");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter]);

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setCreating(true);
    try {
      const created = await apiRequest<ProjectItem>("/projects", {
        method: "POST",
        body: JSON.stringify({
          title: newTitle.trim(),
          description: newDesc.trim() || null,
          default_language: newLang,
        }),
      });
      setShowCreate(false);
      setNewTitle("");
      setNewDesc("");
      router.push(`/studio?projectId=${created.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to create project");
    } finally {
      setCreating(false);
    }
  };

  const handleArchiveToggle = async (p: ProjectItem) => {
    const nextStatus = p.status === "active" ? "archived" : "active";
    try {
      await apiRequest(`/projects/${p.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      await loadProjects();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to update project");
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await apiRequest(`/projects/${id}`, { method: "DELETE" });
      setConfirmDeleteId(null);
      await loadProjects();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to delete project");
    }
  };

  return (
    <AppShell
      title="Studio Dashboard"
      subtitle={`Workspace: ${workspace?.name || "Personal"} • All projects isolated to your tenant`}
      actions={
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="focus-ring inline-flex items-center gap-2 rounded-lg bg-indigo-studio px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-deep"
        >
          <FolderPlus className="h-4 w-4" />
          New Project
        </button>
      }
    >
      {/* Quick Launch Studio Banner */}
      <div className="studio-panel mb-6 flex flex-col justify-between gap-4 rounded-xl p-5 sm:flex-row sm:items-center">
        <div>
          <p className="font-mono text-xs uppercase tracking-wider text-sky-400">
            AI Video Pipeline
          </p>
          <h2 className="mt-1 font-display text-lg font-semibold text-white">
            Start from a long-form video or supported URL
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Ingest media, generate timestamped English/Hindi/Hinglish transcripts, and export framed vertical clips.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2.5">
          <Link
            href="/studio"
            className="focus-ring inline-flex items-center gap-2 rounded-lg border border-indigo-400/40 bg-indigo-500/15 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500/25"
          >
            <Sparkles className="h-4 w-4 text-sky-400" />
            Open AI Studio
          </Link>
        </div>
      </div>

      {/* Filters */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-full max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search projects..."
            aria-label="Search projects"
            className="focus-ring studio-inset w-full rounded-lg py-2 pl-9 pr-3 text-sm text-white placeholder-slate-500"
          />
        </div>

        <div className="flex items-center gap-1 rounded-lg border border-hairline bg-graphite p-1 text-xs">
          {(["active", "archived", "all"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setStatusFilter(tab)}
              className={`focus-ring rounded-md px-3 py-1.5 font-medium capitalize transition ${
                statusFilter === tab
                  ? "bg-anodized text-white"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-5 rounded-lg border border-rose-500/40 bg-rose-950/60 px-4 py-3 text-sm text-rose-200"
        >
          {error}
        </div>
      )}

      {/* Projects Grid */}
      {loading ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((idx) => (
            <div
              key={idx}
              className="studio-panel h-48 animate-pulse rounded-xl p-5"
              aria-label="Loading project"
            />
          ))}
        </div>
      ) : projects.length === 0 ? (
        <div className="studio-panel rounded-xl p-10 text-center">
          <Film className="mx-auto h-8 w-8 text-slate-500" />
          <h3 className="mt-3 font-display text-base font-semibold text-white">
            No {statusFilter === "all" ? "" : statusFilter} projects yet
          </h3>
          <p className="mx-auto mt-1 max-w-md text-sm text-slate-400">
            Create your first project to upload a video, run real transcription and highlight discovery, and export vertical clips.
          </p>
          <button
            type="button"
            onClick={() => setShowCreate(true)}
            className="focus-ring mt-5 inline-flex items-center gap-2 rounded-lg bg-indigo-studio px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-deep"
          >
            <FolderPlus className="h-4 w-4" />
            Create First Project
          </button>
        </div>
      ) : (
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {projects.map((p) => (
            <article key={p.id} className="studio-panel flex flex-col justify-between rounded-xl overflow-hidden">
              <div>
                <div className="relative h-36 bg-obsidian">
                  {p.thumbnail_url ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={p.thumbnail_url}
                      alt={`${p.title} video thumbnail`}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="flex h-full w-full items-center justify-center border-b border-hairline text-xs font-mono text-slate-500">
                      NO MEDIA INGESTED
                    </div>
                  )}
                  <div className="absolute right-3 top-3">
                    <StatusPill
                      label={p.status}
                      tone={p.status === "active" ? "info" : "neutral"}
                    />
                  </div>
                </div>

                <div className="p-4">
                  <h3 className="font-display text-base font-semibold text-white line-clamp-1">
                    {p.title}
                  </h3>
                  {p.description && (
                    <p className="mt-1 text-xs text-slate-400 line-clamp-2">{p.description}</p>
                  )}
                  <div className="mt-3 grid grid-cols-3 gap-2 rounded-lg border border-hairline bg-obsidian/70 p-2 text-center text-[11px]">
                    <div>
                      <p className="font-mono font-semibold text-white">{p.media_count}</p>
                      <p className="text-slate-400">Sources</p>
                    </div>
                    <div>
                      <p className="font-mono font-semibold text-white">{p.candidate_count}</p>
                      <p className="text-slate-400">Highlights</p>
                    </div>
                    <div>
                      <p className="font-mono font-semibold text-white">{p.render_count}</p>
                      <p className="text-slate-400">Exports</p>
                    </div>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between border-t border-hairline bg-graphite/60 px-4 py-3">
                <div className="flex items-center gap-2">
                  <Link
                    href={`/studio?projectId=${p.id}`}
                    className="focus-ring inline-flex items-center gap-1 rounded-md bg-indigo-studio/90 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-studio"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Studio
                  </Link>
                  <Link
                    href={`/editor?projectId=${p.id}`}
                    className="focus-ring inline-flex items-center gap-1 rounded-md border border-hairline bg-obsidian px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-500"
                  >
                    <Scissors className="h-3.5 w-3.5" />
                    Editor
                  </Link>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => void handleArchiveToggle(p)}
                    title={p.status === "active" ? "Archive project" : "Restore project"}
                    aria-label={p.status === "active" ? "Archive project" : "Restore project"}
                    className="focus-ring rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                  >
                    <Archive className="h-4 w-4" />
                  </button>
                  {confirmDeleteId === p.id ? (
                    <button
                      type="button"
                      onClick={() => void handleDelete(p.id)}
                      className="focus-ring rounded-md bg-rose-600 px-2 py-1 text-xs font-semibold text-white hover:bg-rose-500"
                    >
                      Confirm
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(p.id)}
                      title="Delete project"
                      aria-label="Delete project"
                      className="focus-ring rounded-md p-1.5 text-slate-400 hover:bg-rose-950/70 hover:text-rose-300"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Create Project Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="studio-panel w-full max-w-md rounded-2xl p-6" role="dialog" aria-modal="true" aria-labelledby="create-project-title">
            <h2 id="create-project-title" className="font-display text-lg font-semibold text-white">
              Create New Project
            </h2>
            <form onSubmit={handleCreate} className="mt-4 space-y-4">
              <div>
                <label htmlFor="proj-title" className="block text-xs font-medium text-slate-300">
                  Project title
                </label>
                <input
                  id="proj-title"
                  type="text"
                  required
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="Founder Podcast Ep 42"
                  className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm text-white"
                />
              </div>
              <div>
                <label htmlFor="proj-lang" className="block text-xs font-medium text-slate-300">
                  Primary speech language
                </label>
                <select
                  id="proj-lang"
                  value={newLang}
                  onChange={(e) => setNewLang(e.target.value)}
                  className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm text-white"
                >
                  <option value="auto">Auto-detect (English / Hindi / Hinglish)</option>
                  <option value="en">English</option>
                  <option value="hi">Hindi (हिन्दी)</option>
                  <option value="hi-en">Hinglish (Code-mixed)</option>
                </select>
              </div>
              <div>
                <label htmlFor="proj-desc" className="block text-xs font-medium text-slate-300">
                  Notes / target context (optional)
                </label>
                <textarea
                  id="proj-desc"
                  rows={3}
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  placeholder="Extract 30-45s clips for YouTube Shorts & Instagram Reels"
                  className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2 text-sm text-white"
                />
              </div>
              <div className="flex justify-end gap-2.5 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreate(false)}
                  className="focus-ring rounded-lg border border-hairline px-4 py-2 text-sm text-slate-300 hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="focus-ring rounded-lg bg-indigo-studio px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-deep disabled:opacity-60"
                >
                  {creating ? "Creating..." : "Create & Open Studio"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AppShell>
  );
}

export default function DashboardPage() {
  return (
    <RequireAuth>
      <DashboardContent />
    </RequireAuth>
  );
}
