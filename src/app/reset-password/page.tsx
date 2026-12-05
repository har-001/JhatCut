"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Clapperboard, KeyRound } from "lucide-react";
import { ApiError, apiRequest } from "@/features/shared/api";
import { BRAND_CONFIG } from "@/features/shared/brand";

export default function ResetPasswordPage() {
  const [step, setStep] = useState<"request" | "confirm" | "done">("request");
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [devToken, setDevToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<{ message: string; dev_reset_token?: string }>(
        "/auth/password-reset/request",
        {
          method: "POST",
          body: JSON.stringify({ email }),
        }
      );
      setMessage(res.message);
      if (res.dev_reset_token) {
        setDevToken(res.dev_reset_token);
        setToken(res.dev_reset_token);
      }
      setStep("confirm");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to request reset");
    } finally {
      setLoading(false);
    }
  };

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await apiRequest("/auth/password-reset/confirm", {
        method: "POST",
        body: JSON.stringify({ token, new_password: newPassword }),
      });
      setStep("done");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to reset password");
    } finally {
      setLoading(false);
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

        <h1 className="mt-6 flex items-center gap-2 font-display text-xl font-semibold text-white">
          <KeyRound className="h-5 w-5 text-sky-400" />
          Reset password
        </h1>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-rose-500/40 bg-rose-950/60 px-3.5 py-2.5 text-sm text-rose-200"
          >
            {error}
          </div>
        )}

        {step === "request" && (
          <form onSubmit={handleRequest} className="mt-5 space-y-4">
            <p className="text-sm text-slate-400">
              Enter your account email to generate a time-limited password reset token.
            </p>
            <div>
              <label htmlFor="reset-email" className="block text-xs font-medium text-slate-300">
                Email address
              </label>
              <input
                id="reset-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm text-white"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="focus-ring w-full rounded-lg bg-indigo-studio px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-deep disabled:opacity-60"
            >
              {loading ? "Requesting..." : "Send reset instructions"}
            </button>
          </form>
        )}

        {step === "confirm" && (
          <form onSubmit={handleConfirm} className="mt-5 space-y-4">
            {message && (
              <p className="rounded-lg border border-sky-500/30 bg-sky-950/40 p-3 text-xs text-sky-200">
                {message}
              </p>
            )}
            {devToken && (
              <p className="rounded-lg border border-amber-500/30 bg-amber-950/40 p-3 font-mono text-xs text-amber-200">
                Local Dev Reset Token pre-filled: {devToken}
              </p>
            )}
            <div>
              <label htmlFor="reset-token" className="block text-xs font-medium text-slate-300">
                Reset token
              </label>
              <input
                id="reset-token"
                type="text"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 font-mono text-xs text-white"
              />
            </div>
            <div>
              <label htmlFor="reset-new-pw" className="block text-xs font-medium text-slate-300">
                New password
              </label>
              <input
                id="reset-new-pw"
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm text-white"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="focus-ring w-full rounded-lg bg-indigo-studio px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-deep disabled:opacity-60"
            >
              {loading ? "Updating..." : "Update password"}
            </button>
          </form>
        )}

        {step === "done" && (
          <div className="mt-5 space-y-4">
            <p className="rounded-lg border border-emerald-500/40 bg-emerald-950/50 p-3 text-sm text-emerald-200">
              Password updated. All previous refresh sessions have been revoked.
            </p>
            <Link
              href="/login"
              className="focus-ring block w-full rounded-lg bg-indigo-studio px-4 py-2.5 text-center text-sm font-semibold text-white hover:bg-indigo-deep"
            >
              Return to Sign in
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
