"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Clapperboard } from "lucide-react";
import { ApiError } from "@/features/shared/api";
import { useAuth } from "@/features/shared/auth-context";
import { BRAND_CONFIG } from "@/features/shared/brand";

export default function RegisterPage() {
  const router = useRouter();
  const { register } = useAuth();
  const [fullName, setFullName] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }
    setSubmitting(true);
    try {
      await register({
        full_name: fullName,
        workspace_name: workspaceName || undefined,
        email,
        password,
      });
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Registration failed");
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

        <h1 className="mt-6 font-display text-2xl font-semibold text-white">Create your workspace</h1>
        <p className="mt-1 text-sm text-slate-400">
          Set up your private creator studio with isolated media storage and Brand Kit defaults.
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
            <label htmlFor="reg-name" className="block text-xs font-medium text-slate-300">
              Full name
            </label>
            <input
              id="reg-name"
              type="text"
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Aarav Sharma"
              className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm text-white placeholder-slate-500"
            />
          </div>

          <div>
            <label htmlFor="reg-workspace" className="block text-xs font-medium text-slate-300">
              Workspace / Channel name (optional)
            </label>
            <input
              id="reg-workspace"
              type="text"
              value={workspaceName}
              onChange={(e) => setWorkspaceName(e.target.value)}
              placeholder="Aarav Media Lab"
              className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm text-white placeholder-slate-500"
            />
          </div>

          <div>
            <label htmlFor="reg-email" className="block text-xs font-medium text-slate-300">
              Email address
            </label>
            <input
              id="reg-email"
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
            <label htmlFor="reg-password" className="block text-xs font-medium text-slate-300">
              Password (minimum 8 characters)
            </label>
            <input
              id="reg-password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Create a strong password"
              className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm text-white placeholder-slate-500"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="focus-ring inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-studio px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-deep disabled:opacity-60"
          >
            {submitting ? "Provisioning workspace..." : "Create Studio Account"}
            <ArrowRight className="h-4 w-4" />
          </button>
        </form>

        <p className="mt-6 text-center text-xs text-slate-400">
          Already have an account?{" "}
          <Link href="/login" className="font-medium text-sky-400 hover:text-sky-300">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
