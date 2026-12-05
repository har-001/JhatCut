import Link from "next/link";
import {
  ArrowRight,
  Captions,
  CheckCircle2,
  Clapperboard,
  Cpu,
  Film,
  Lock,
  Scissors,
  Share2,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { StudioStageWrapper } from "@/components/three/StudioStageWrapper";
import { BRAND_CONFIG } from "@/features/shared/brand";

const PIPELINE_STEPS = [
  {
    step: "01",
    title: "Validated Media Ingest",
    detail:
      "Upload local MP4/MOV/WEBM files or import permitted source URLs. Every asset is verified via FFprobe and stored privately with signed access.",
    icon: Film,
  },
  {
    step: "02",
    title: "Speech, Scenes & Highlight AI",
    detail:
      "Extract timestamped English, Hindi, and Hinglish transcripts alongside OpenCV scene cuts and traceable highlight windows.",
    icon: Sparkles,
  },
  {
    step: "03",
    title: "Precision Trim, Reframe & Captions",
    detail:
      "Convert 16:9 to 9:16, 1:1, or 4:5 with subject framing, editable subtitles, brand watermarks, and natural-language editing commands.",
    icon: Scissors,
  },
  {
    step: "04",
    title: "FFmpeg Render & Authorized Publishing",
    detail:
      "Render verified MP4 exports in background workers, then download or publish through official encrypted OAuth platform adapters.",
    icon: Share2,
  },
];

const CAPABILITIES = [
  {
    title: "Real FFmpeg & OpenCV Engine",
    body: "Background job processing with ffprobe stream checks, subject-tracked framing, ASS subtitle burn-in, and post-render integrity validation.",
    icon: Cpu,
  },
  {
    title: "Hindi, English & Hinglish Captions",
    body: "Editable word/segment timing with safe-zone guides, custom typography, and Brand Kit presets persisted per clip version.",
    icon: Captions,
  },
  {
    title: "Private Vault & Signed Access",
    body: "Originals, proxies, and renders live behind workspace-scoped ownership checks and short-lived HMAC signed stream URLs.",
    icon: Lock,
  },
  {
    title: "Official Platform Adapters",
    body: "Encrypted OAuth tokens and explicit API scope visibility for YouTube, Instagram, Facebook, TikTok, LinkedIn, and X — never faked.",
    icon: ShieldCheck,
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-obsidian text-slate-100">
      {/* Top Studio Header */}
      <header className="sticky top-0 z-40 border-b border-hairline bg-obsidian/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6">
          <Link href="/" className="focus-ring flex items-center gap-2.5 rounded-lg">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-indigo-400/40 bg-indigo-600/20 text-indigo-300">
              <Clapperboard className="h-5 w-5" />
            </div>
            <span className="font-display text-base font-semibold tracking-tight text-white">
              {BRAND_CONFIG.name}
            </span>
          </Link>

          <nav className="hidden items-center gap-7 text-sm text-slate-300 md:flex" aria-label="Primary">
            <a href="#workflow" className="focus-ring rounded hover:text-white">
              Workflow
            </a>
            <a href="#capabilities" className="focus-ring rounded hover:text-white">
              Architecture
            </a>
            <a href="#plans" className="focus-ring rounded hover:text-white">
              Plans
            </a>
          </nav>

          <div className="flex items-center gap-3">
            <Link
              href="/login"
              className="focus-ring rounded-lg border border-hairline bg-graphite px-4 py-2 text-sm font-medium text-slate-200 transition hover:border-slate-500 hover:text-white"
            >
              Sign in
            </Link>
            <Link
              href="/register"
              className="focus-ring inline-flex items-center gap-1.5 rounded-lg bg-indigo-studio px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-deep"
            >
              Open Studio
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="studio-grid-bg border-b border-hairline">
        <div className="mx-auto grid max-w-7xl grid-cols-1 items-center gap-10 px-4 py-14 sm:px-6 lg:grid-cols-12 lg:py-20">
          <div className="space-y-6 lg:col-span-5">
            <div className="inline-flex items-center gap-2 rounded-md border border-hairline bg-graphite px-3 py-1 text-xs font-mono text-sky-400">
              <span>AI VIDEO STUDIO</span>
              <span className="text-slate-600">•</span>
              <span>REAL RENDER PIPELINE</span>
            </div>

            <h1 className="font-display text-4xl font-semibold leading-[1.08] tracking-tight text-white sm:text-5xl">
              Turn long-form recordings into framed short clips.
            </h1>

            <p className="max-w-xl text-base leading-relaxed text-slate-300">
              Upload podcasts, tutorials, or interviews. Discover timestamped highlights, reframe to 9:16, edit burned-in Hindi, English, or Hinglish captions, and export verified MP4s from one workspace.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                href="/register"
                className="focus-ring inline-flex items-center gap-2 rounded-lg bg-indigo-studio px-5 py-3 text-sm font-semibold text-white transition hover:bg-indigo-deep"
              >
                Create Workspace
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href="/dashboard"
                className="focus-ring inline-flex items-center gap-2 rounded-lg border border-hairline bg-graphite px-5 py-3 text-sm font-medium text-slate-200 transition hover:border-slate-500"
              >
                Go to Dashboard
              </Link>
            </div>

            <div className="grid grid-cols-3 gap-3 border-t border-hairline pt-5 text-xs">
              <div>
                <p className="font-mono text-sm font-semibold text-white">9:16 / 1:1 / 16:9</p>
                <p className="text-slate-400">Smart Crop & Reframe</p>
              </div>
              <div>
                <p className="font-mono text-sm font-semibold text-white">EN • HI • Hinglish</p>
                <p className="text-slate-400">Timestamped Captions</p>
              </div>
              <div>
                <p className="font-mono text-sm font-semibold text-white">FFmpeg Worker</p>
                <p className="text-slate-400">Verified MP4 Export</p>
              </div>
            </div>
          </div>

          <div className="lg:col-span-7">
            <StudioStageWrapper />
          </div>
        </div>
      </section>

      {/* Four-Stage Workflow */}
      <section id="workflow" className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
        <div className="mb-10 max-w-2xl">
          <p className="font-mono text-xs uppercase tracking-widest text-sky-400">Pipeline</p>
          <h2 className="mt-2 font-display text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Every stage runs against real media jobs
          </h2>
          <p className="mt-2 text-sm text-slate-400">
            No simulated progress bars or disconnected mockups. Background workers probe, transcribe, segment, and render actual MP4 outputs.
          </p>
        </div>

        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-4">
          {PIPELINE_STEPS.map((item) => {
            const Icon = item.icon;
            return (
              <div key={item.step} className="studio-panel flex flex-col justify-between rounded-xl p-5">
                <div>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs text-slate-400">STAGE {item.step}</span>
                    <div className="rounded-lg border border-hairline bg-obsidian p-2 text-sky-400">
                      <Icon className="h-4 w-4" />
                    </div>
                  </div>
                  <h3 className="mt-4 font-display text-base font-semibold text-white">
                    {item.title}
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-400">{item.detail}</p>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Architecture Capabilities */}
      <section id="capabilities" className="border-y border-hairline bg-graphite/50">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
          <div className="mb-10 max-w-2xl">
            <p className="font-mono text-xs uppercase tracking-widest text-indigo-400">
              Engineering Standard
            </p>
            <h2 className="mt-2 font-display text-2xl font-semibold tracking-tight text-white sm:text-3xl">
              Designed for accuracy, security, and creator control
            </h2>
          </div>

          <div className="grid gap-5 md:grid-cols-2">
            {CAPABILITIES.map((cap) => {
              const Icon = cap.icon;
              return (
                <div key={cap.title} className="studio-panel rounded-xl p-6">
                  <div className="flex items-start gap-4">
                    <div className="rounded-lg border border-hairline bg-obsidian p-2.5 text-indigo-400">
                      <Icon className="h-5 w-5" />
                    </div>
                    <div>
                      <h3 className="font-display text-base font-semibold text-white">{cap.title}</h3>
                      <p className="mt-1.5 text-sm leading-relaxed text-slate-400">{cap.body}</p>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Plans Foundation */}
      <section id="plans" className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
        <div className="mb-10 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="font-mono text-xs uppercase tracking-widest text-sky-400">
              Quota & Billing Foundation
            </p>
            <h2 className="mt-2 font-display text-2xl font-semibold tracking-tight text-white sm:text-3xl">
              Server-enforced workspace tiers
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              Final commercial pricing and payment gateway keys remain owner-configurable in production.
            </p>
          </div>
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          {[
            {
              tier: "Free Sandbox",
              quota: "30 mins / month",
              storage: "2 GB Private Vault",
              features: [
                "Local upload + FFprobe validation",
                "Timestamped transcription & candidates",
                "9:16 / 1:1 / 16:9 FFmpeg exports",
              ],
              featured: false,
            },
            {
              tier: "Creator",
              quota: "180 mins / month",
              storage: "25 GB Private Vault",
              features: [
                "Batch highlight candidate extraction",
                "Custom Brand Kits & logo watermarks",
                "Official OAuth social publishing queue",
              ],
              featured: true,
            },
            {
              tier: "Studio Team",
              quota: "600 mins / month",
              storage: "100 GB Private Vault",
              features: [
                "Priority background render workers",
                "Multi-platform campaign scheduling",
                "Usage telemetry & audit export",
              ],
              featured: false,
            },
          ].map((plan) => (
            <div
              key={plan.tier}
              className={`studio-panel flex flex-col justify-between rounded-xl p-6 ${
                plan.featured ? "border-indigo-400/50" : ""
              }`}
            >
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="font-display text-lg font-semibold text-white">{plan.tier}</h3>
                  {plan.featured && (
                    <span className="rounded bg-indigo-500/20 px-2.5 py-0.5 text-xs font-medium text-indigo-300">
                      Recommended
                    </span>
                  )}
                </div>
                <p className="mt-3 font-mono text-2xl font-semibold text-white">{plan.quota}</p>
                <p className="mt-1 text-xs text-slate-400">{plan.storage}</p>
                <ul className="mt-6 space-y-2.5 text-sm text-slate-300">
                  {plan.features.map((feat) => (
                    <li key={feat} className="flex items-center gap-2">
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-sky-400" />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <Link
                href="/register"
                className={`focus-ring mt-8 inline-flex items-center justify-center rounded-lg px-4 py-2.5 text-sm font-semibold transition ${
                  plan.featured
                    ? "bg-indigo-studio text-white hover:bg-indigo-deep"
                    : "border border-hairline bg-obsidian text-slate-200 hover:border-slate-500"
                }`}
              >
                Start with {plan.tier}
              </Link>
            </div>
          ))}
        </div>
      </section>

      <footer className="border-t border-hairline bg-graphite py-8 text-xs text-slate-400">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 sm:px-6">
          <p>
            {BRAND_CONFIG.name} ({BRAND_CONFIG.repositoryName}) • Private Media Processing & Authorized Publishing
          </p>
          <div className="flex items-center gap-5">
            <Link href="/login" className="hover:text-white">
              Sign In
            </Link>
            <Link href="/register" className="hover:text-white">
              Create Account
            </Link>
            <Link href="/dashboard" className="hover:text-white">
              Studio Dashboard
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
