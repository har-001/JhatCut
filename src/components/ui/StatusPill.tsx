"use client";

import React from "react";

const TONE_CLASSES: Record<string, string> = {
  neutral: "border-slate-700/80 bg-slate-900/90 text-slate-300",
  info: "border-sky-500/35 bg-sky-950/60 text-sky-300",
  success: "border-emerald-500/35 bg-emerald-950/60 text-emerald-300",
  warning: "border-amber-500/35 bg-amber-950/60 text-amber-300",
  danger: "border-rose-500/35 bg-rose-950/60 text-rose-300",
};

export function StatusPill({
  label,
  tone = "neutral",
}: {
  label: string;
  tone?: "neutral" | "info" | "success" | "warning" | "danger";
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-0.5 text-xs font-medium tracking-wide ${TONE_CLASSES[tone] || TONE_CLASSES.neutral}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {label}
    </span>
  );
}
