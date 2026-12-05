"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Palette, Plus, Star, Trash2 } from "lucide-react";
import { AppShell } from "@/components/ui/AppShell";
import { RequireAuth } from "@/components/ui/RequireAuth";
import { ApiError, apiRequest } from "@/features/shared/api";

interface BrandKit {
  id: string;
  name: string;
  primary_color: string;
  accent_color: string;
  font_family: string;
  watermark_text: string | null;
  watermark_position: string;
  watermark_opacity: number;
  is_default: boolean;
}

function BrandKitContent() {
  const [kits, setKits] = useState<BrandKit[]>([]);
  const [name, setName] = useState("");
  const [primary, setPrimary] = useState("#6366F1");
  const [accent, setAccent] = useState("#38BDF8");
  const [watermark, setWatermark] = useState("");
  const [position, setPosition] = useState("top_right");
  const [error, setError] = useState<string | null>(null);

  const loadKits = useCallback(async () => {
    try {
      const rows = await apiRequest<BrandKit[]>("/brand-kits");
      setKits(rows);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to load Brand Kits");
    }
  }, []);

  useEffect(() => {
    void loadKits();
  }, [loadKits]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/brand-kits", {
        method: "POST",
        body: JSON.stringify({
          name,
          primary_color: primary,
          accent_color: accent,
          watermark_text: watermark || null,
          watermark_position: position,
        }),
      });
      setName("");
      setWatermark("");
      await loadKits();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to create Brand Kit");
    }
  };

  return (
    <AppShell title="Brand Kits & Templates" subtitle="Reusable watermark overlays, caption colors, and studio defaults">
      {error && (
        <div className="mb-4 rounded-lg border border-rose-500/40 bg-rose-950/60 p-3 text-sm text-rose-200">
          {error}
        </div>
      )}
      <div className="grid gap-6 lg:grid-cols-12">
        <form onSubmit={handleCreate} className="studio-panel space-y-4 rounded-xl p-5 lg:col-span-4">
          <h2 className="flex items-center gap-2 font-display text-base font-semibold text-white">
            <Plus className="h-4 w-4 text-sky-400" />
            Create Brand Kit
          </h2>
          <div>
            <label className="text-xs text-slate-300">Kit name</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Podcast Master Preset"
              className="focus-ring studio-inset mt-1 w-full rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="text-xs text-slate-300">Watermark handle / label</label>
            <input
              type="text"
              value={watermark}
              onChange={(e) => setWatermark(e.target.value)}
              placeholder="@YourChannel"
              className="focus-ring studio-inset mt-1 w-full rounded-lg px-3 py-2 text-sm text-white"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-slate-300">Primary color</label>
              <input
                type="color"
                value={primary}
                onChange={(e) => setPrimary(e.target.value)}
                className="mt-1 h-9 w-full rounded bg-obsidian"
              />
            </div>
            <div>
              <label className="text-xs text-slate-300">Accent color</label>
              <input
                type="color"
                value={accent}
                onChange={(e) => setAccent(e.target.value)}
                className="mt-1 h-9 w-full rounded bg-obsidian"
              />
            </div>
          </div>
          <div>
            <label className="text-xs text-slate-300">Watermark position</label>
            <select
              value={position}
              onChange={(e) => setPosition(e.target.value)}
              className="focus-ring studio-inset mt-1 w-full rounded-lg px-3 py-2 text-xs text-white"
            >
              <option value="top_right">Top Right</option>
              <option value="top_left">Top Left</option>
              <option value="bottom_right">Bottom Right</option>
              <option value="bottom_left">Bottom Left</option>
            </select>
          </div>
          <button
            type="submit"
            className="focus-ring w-full rounded-lg bg-indigo-studio px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-deep"
          >
            Save Brand Kit
          </button>
        </form>

        <div className="grid gap-4 sm:grid-cols-2 lg:col-span-8">
          {kits.map((kit) => (
            <div key={kit.id} className="studio-panel flex flex-col justify-between rounded-xl p-5">
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="flex items-center gap-2 font-display text-base font-semibold text-white">
                    <Palette className="h-4 w-4 text-sky-400" />
                    {kit.name}
                  </h3>
                  {kit.is_default && (
                    <span className="rounded bg-indigo-500/20 px-2 py-0.5 text-[11px] font-medium text-indigo-300">
                      Default
                    </span>
                  )}
                </div>
                <p className="mt-2 font-mono text-xs text-slate-400">
                  Watermark: {kit.watermark_text || "None"} ({kit.watermark_position})
                </p>
                <div className="mt-3 flex items-center gap-2">
                  <span className="h-5 w-5 rounded border border-white/20" style={{ backgroundColor: kit.primary_color }} />
                  <span className="h-5 w-5 rounded border border-white/20" style={{ backgroundColor: kit.accent_color }} />
                  <span className="font-mono text-xs text-slate-400">{kit.font_family}</span>
                </div>
              </div>
              <div className="mt-4 flex justify-end gap-2 border-t border-hairline pt-3">
                {!kit.is_default && (
                  <button
                    type="button"
                    onClick={() =>
                      void apiRequest(`/brand-kits/${kit.id}`, {
                        method: "PATCH",
                        body: JSON.stringify({ is_default: true }),
                      }).then(loadKits)
                    }
                    className="focus-ring inline-flex items-center gap-1 rounded-md border border-hairline px-2.5 py-1 text-xs text-slate-300 hover:text-white"
                  >
                    <Star className="h-3.5 w-3.5" />
                    Set Default
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => void apiRequest(`/brand-kits/${kit.id}`, { method: "DELETE" }).then(loadKits)}
                  className="focus-ring rounded-md p-1.5 text-slate-400 hover:text-rose-400"
                  aria-label="Delete brand kit"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}

export default function BrandKitPage() {
  return (
    <RequireAuth>
      <BrandKitContent />
    </RequireAuth>
  );
}
