"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Clapperboard } from "lucide-react";
import { ApiError } from "@/features/shared/api";
import { useAuth } from "@/features/shared/auth-context";
import { BRAND_CONFIG } from "@/features/shared/brand";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to sign in");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="studio-grid-bg flex min-h-screen items-center justify-center bg-obsidian px-4 py-12">
      <div className="studio-panel w-full max-w-md rounded-2xl p-7">
        <Link href="/" className="focus-ring inline-flex items-center gap-2.5 rounded-lg">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-indigo-400/40 bg-indigo-600/20 text-indigo-300">
            <Clapperboard className="h-5 w-5" />
          </div>
          <span className="font-display text-base font-semibold text-white">{BRAND_CONFIG.name}</span>
        </Link>

        <h1 className="mt-6 font-display text-2xl font-semibold text-white">Sign in to Studio</h1>
        <p className="mt-1 text-sm text-slate-400">
          Access your video projects, AI studio pipeline, and connected social accounts.
        </p>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-rose-500/40 bg-rose-950/60 px-3.5 py-2.5 text-sm text-rose-200"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label htmlFor="login-email" className="block text-xs font-medium text-slate-300">
              Email address
            </label>
            <input
              id="login-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="creator@studio.com"
              className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm text-white placeholder-slate-500"
            />
          </div>

          <div>
            <div className="flex items-center justify-between">
              <label htmlFor="login-password" className="block text-xs font-medium text-slate-300">
                Password
              </label>
              <Link href="/reset-password" className="text-xs text-sky-400 hover:text-sky-300">
                Forgot password?
              </Link>
            </div>
            <input
              id="login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm text-white placeholder-slate-500"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="focus-ring inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-studio px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-deep disabled:opacity-60"
          >
            {submitting ? "Signing in..." : "Sign in"}
            <ArrowRight className="h-4 w-4" />
          </button>
        </form>

        <p className="mt-6 text-center text-xs text-slate-400">
          New to {BRAND_CONFIG.name}?{" "}
          <Link href="/register" className="font-medium text-sky-400 hover:text-sky-300">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}
