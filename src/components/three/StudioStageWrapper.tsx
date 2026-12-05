"use client";

import React, { Component, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { Film, Pause, Play, SlidersHorizontal } from "lucide-react";

const LazyStudioCinemaStage = dynamic(() => import("./StudioCinemaStage"), {
  ssr: false,
  loading: () => <StudioStagePoster label="Initializing 3D Studio Rig..." />,
});

class WebGLErrorBoundary extends Component<
  { fallback: React.ReactNode; children: React.ReactNode },
  { hasError: boolean }
> {
  constructor(props: { fallback: React.ReactNode; children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(): { hasError: boolean } {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

export function StudioStagePoster({ label }: { label?: string }) {
  return (
    <div className="relative flex h-full w-full flex-col justify-between rounded-2xl border border-hairline bg-graphite p-5 shadow-hardware">
      <div className="flex items-center justify-between text-xs font-mono text-slate-400">
        <span className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-sky-400" />
          STUDIO STAGE • 2D SAFE MODE
        </span>
        <span>16:9 → 9:16 • 1080×1920</span>
      </div>
      <div className="my-auto grid grid-cols-12 items-center gap-4 py-4">
        <div className="col-span-8 rounded-xl border border-hairline bg-obsidian p-4">
          <div className="mb-3 flex items-center justify-between text-[11px] font-mono text-slate-400">
            <span>SOURCE TIMELINE</span>
            <span>00:14:22</span>
          </div>
          <div className="relative flex h-28 items-center justify-center rounded-lg border border-sky-400/30 bg-slate-950">
            <div className="h-24 w-16 rounded border-2 border-sky-400/80 bg-indigo-950/30" />
            <Film className="absolute h-6 w-6 text-slate-300" />
          </div>
          <div className="mt-3 flex gap-1">
            {Array.from({ length: 24 }).map((_, i) => (
              <div
                key={i}
                className={`h-3 flex-1 rounded-sm ${i >= 8 && i <= 14 ? "bg-sky-400/80" : "bg-slate-800"}`}
              />
            ))}
          </div>
        </div>
        <div className="col-span-4 rounded-xl border border-indigo-400/30 bg-obsidian p-3">
          <div className="mx-auto flex aspect-[9/16] max-h-40 flex-col justify-between rounded-lg border border-hairline bg-slate-950 p-2">
            <span className="text-[10px] font-mono text-sky-400">9:16 OUTPUT</span>
            <div className="rounded bg-slate-900 px-2 py-1 text-center text-[10px] font-semibold text-white">
              CAPTION LOCK
            </div>
          </div>
        </div>
      </div>
      <div className="flex items-center justify-between text-xs text-slate-400">
        <span>{label || "Interactive hardware preview (2D fallback active)"}</span>
        <SlidersHorizontal className="h-4 w-4 text-slate-500" />
      </div>
    </div>
  );
}

export function StudioStageWrapper() {
  const [webglSupported, setWebglSupported] = useState<boolean | null>(null);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const handler = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener("change", handler);

    try {
      const canvas = document.createElement("canvas");
      const gl = canvas.getContext("webgl2") || canvas.getContext("webgl");
      setWebglSupported(Boolean(gl));
    } catch {
      setWebglSupported(false);
    }

    return () => mq.removeEventListener("change", handler);
  }, []);

  return (
    <div className="relative h-[360px] w-full overflow-hidden rounded-2xl border border-hairline bg-graphite/70 shadow-hardware sm:h-[430px]">
      {webglSupported === false ? (
        <StudioStagePoster />
      ) : (
        <WebGLErrorBoundary fallback={<StudioStagePoster label="WebGL fallback active" />}>
          <LazyStudioCinemaStage reducedMotion={reducedMotion} />
        </WebGLErrorBoundary>
      )}
      <div className="pointer-events-auto absolute bottom-3 right-3 z-10 flex items-center gap-2">
        <button
          type="button"
          onClick={() => setReducedMotion((prev) => !prev)}
          aria-pressed={reducedMotion}
          className="focus-ring inline-flex items-center gap-1.5 rounded-lg border border-hairline bg-obsidian/85 px-3 py-1.5 text-xs font-medium text-slate-200 backdrop-blur-md transition hover:border-slate-500"
        >
          {reducedMotion ? <Play className="h-3.5 w-3.5 text-sky-400" /> : <Pause className="h-3.5 w-3.5 text-indigo-400" />}
          {reducedMotion ? "Resume 3D Motion" : "Reduce 3D Motion"}
        </button>
      </div>
    </div>
  );
}
