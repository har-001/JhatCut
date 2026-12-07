"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Check,
  Clapperboard,
  Copy,
  ExternalLink,
  KeyRound,
  Settings2,
  X,
} from "lucide-react";
import { ApiError, apiRequest, AuthOAuthProviderInfo } from "@/features/shared/api";
import { useAuth } from "@/features/shared/auth-context";
import { BRAND_CONFIG } from "@/features/shared/brand";

export type AuthMode = "login" | "register" | "reset";

interface AuthDialogProps {
  mode: AuthMode;
  onModeChange: (mode: AuthMode) => void;
  onClose: () => void;
  nextPath?: string;
  isPage?: boolean;
}

function GoogleMark() {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" aria-hidden="true">
      <path
        fill="#EA4335"
        d="M12 10.2v3.9h5.4c-.2 1.3-.9 2.4-2 3.1l3.2 2.5c1.9-1.7 3-4.3 3-7.4 0-.7-.1-1.4-.2-2.1H12z"
      />
      <path
        fill="#4285F4"
        d="M12 22c2.7 0 5-.9 6.6-2.3l-3.2-2.5c-.9.6-2 .9-3.4.9-2.6 0-4.9-1.8-5.7-4.2l-3.3 2.5C4.7 19.7 8.1 22 12 22z"
      />
      <path
        fill="#FBBC05"
        d="M6.3 13.9c-.2-.6-.3-1.2-.3-1.9s.1-1.3.3-1.9L3 7.6C2.4 8.9 2 10.4 2 12s.4 3.1 1 4.4l3.3-2.5z"
      />
      <path
        fill="#34A853"
        d="M12 5.9c1.5 0 2.8.5 3.8 1.5l2.8-2.8C16.9 3 14.7 2 12 2 8.1 2 4.7 4.3 3 7.6l3.3 2.5C7.1 7.7 9.4 5.9 12 5.9z"
      />
    </svg>
  );
}

function FacebookMark() {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" aria-hidden="true">
      <circle cx="12" cy="12" r="10" fill="#1877F2" />
      <path
        fill="#FFFFFF"
        d="M13.3 19.5v-6.8h2.3l.3-2.7h-2.6V8.3c0-.8.2-1.3 1.3-1.3h1.4V4.6c-.2 0-1.1-.1-2-.1-2 0-3.4 1.2-3.4 3.5v2H8.4v2.7h2.2v6.8h2.7z"
      />
    </svg>
  );
}

export function safeInternalPath(candidate?: string | null, fallback = "/dashboard"): string {
  if (!candidate) return fallback;
  const trimmed = candidate.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//")) return fallback;
  if (trimmed.startsWith("/login") || trimmed.startsWith("/register") || trimmed.startsWith("/reset-password")) {
    return fallback;
  }
  return trimmed;
}

export function AuthDialog({
  mode,
  onModeChange,
  onClose,
  nextPath = "/dashboard",
  isPage = false,
}: AuthDialogProps) {
  const router = useRouter();
  const { login, register } = useAuth();
  const backdropRef = useRef<HTMLDivElement | null>(null);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");

  // Reset flow state
  const [resetStep, setResetStep] = useState<"request" | "confirm" | "done">("request");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [devResetToken, setDevResetToken] = useState<string | null>(null);
  const [resetMessage, setResetMessage] = useState<string | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [oauthBusy, setOauthBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [providers, setProviders] = useState<AuthOAuthProviderInfo[]>([]);
  const [setupInfo, setSetupInfo] = useState<AuthOAuthProviderInfo | null>(null);
  const [copiedUri, setCopiedUri] = useState(false);

  const destination = safeInternalPath(nextPath, "/dashboard");

  useEffect(() => {
    let active = true;
    apiRequest<AuthOAuthProviderInfo[]>("/auth/oauth/providers")
      .then((list) => {
        if (active) setProviders(list);
      })
      .catch(() => {
        // Fallback metadata if backend offline briefly
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const switchMode = useCallback(
    (nextMode: AuthMode) => {
      setError(null);
      setSetupInfo(null);
      if (nextMode === "reset") {
        setResetStep("request");
      }
      onModeChange(nextMode);
    },
    [onModeChange]
  );

  const finishAuthNavigation = () => {
    onClose();
    router.push(destination);
  };

  const handleBackdropMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.target === backdropRef.current) {
      onClose();
    }
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      finishAuthNavigation();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to sign in");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegisterSubmit = async (e: React.FormEvent) => {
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
      finishAuthNavigation();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Registration failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleResetRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await apiRequest<{ message: string; dev_reset_token?: string }>(
        "/auth/password-reset/request",
        {
          method: "POST",
          body: JSON.stringify({ email }),
        }
      );
      setResetMessage(res.message);
      if (res.dev_reset_token) {
        setDevResetToken(res.dev_reset_token);
        setResetToken(res.dev_reset_token);
      }
      setResetStep("confirm");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to request password reset");
    } finally {
      setSubmitting(false);
    }
  };

  const handleResetConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await apiRequest("/auth/password-reset/confirm", {
        method: "POST",
        body: JSON.stringify({ token: resetToken, new_password: newPassword }),
      });
      setResetStep("done");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to reset password");
    } finally {
      setSubmitting(false);
    }
  };

  const handleOAuthStart = async (providerName: "google" | "facebook") => {
    setError(null);
    setSetupInfo(null);
    const meta = providers.find((p) => p.provider === providerName);
    const origin = typeof window !== "undefined" ? window.location.origin : "http://127.0.0.1:3001";
    const callbackUrl = `${origin}/auth/callback?provider=${providerName}`;

    if (meta && !meta.configured) {
      setSetupInfo({ ...meta, backend_callback_hint: callbackUrl });
      return;
    }

    setOauthBusy(providerName);
    try {
      if (typeof window !== "undefined") {
        window.sessionStorage.setItem("cf_oauth_next", destination);
      }
      const res = await apiRequest<{ provider: string; state: string; authorization_url: string }>(
        `/auth/oauth/${providerName}/authorize`,
        {
          method: "POST",
          body: JSON.stringify({ redirect_uri: callbackUrl }),
        }
      );
      window.location.assign(res.authorization_url);
    } catch (err) {
      if (err instanceof ApiError && err.status === 412) {
        setSetupInfo(
          meta
            ? { ...meta, backend_callback_hint: callbackUrl }
            : {
                provider: providerName,
                display_name: providerName === "google" ? "Google" : "Facebook",
                configured: false,
                missing_env_keys:
                  providerName === "google"
                    ? ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"]
                    : ["FACEBOOK_APP_ID", "FACEBOOK_APP_SECRET"],
                callback_path: `/auth/callback?provider=${providerName}`,
                backend_callback_hint: callbackUrl,
                setup_url:
                  providerName === "google"
                    ? "https://console.cloud.google.com/apis/credentials"
                    : "https://developers.facebook.com/apps/",
                documentation_notes: err.detail,
              }
        );
      } else {
        setError(err instanceof ApiError ? err.detail : `Unable to start ${providerName} login`);
      }
      setOauthBusy(null);
    }
  };

  const copyUri = async (uri: string) => {
    try {
      await navigator.clipboard.writeText(uri);
      setCopiedUri(true);
      window.setTimeout(() => setCopiedUri(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  const googleMeta = providers.find((p) => p.provider === "google");
  const fbMeta = providers.find((p) => p.provider === "facebook");

  return (
    <div
      ref={backdropRef}
      onMouseDown={handleBackdropMouseDown}
      role="dialog"
      aria-modal="true"
      aria-label="ClipForge AI Authentication"
      className={`${
        isPage ? "studio-grid-bg min-h-screen bg-obsidian/95" : "fixed inset-0 z-50 bg-black/75 backdrop-blur-sm"
      } flex items-center justify-center overflow-y-auto px-4 py-8`}
    >
      <div
        onMouseDown={(e) => e.stopPropagation()}
        className="studio-panel relative w-full max-w-md rounded-2xl border border-slate-700/80 bg-graphite/95 p-6 shadow-2xl sm:p-7"
      >
        {/* Top bar: Brand + Close Button */}
        <div className="flex items-center justify-between">
          <Link
            href="/"
            onClick={() => {
              if (!isPage) onClose();
            }}
            className="focus-ring inline-flex items-center gap-2.5 rounded-lg"
          >
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-indigo-400/40 bg-indigo-600/20 text-indigo-300">
              <Clapperboard className="h-4 w-4" />
            </div>
            <span className="font-display text-sm font-semibold text-white">{BRAND_CONFIG.name}</span>
          </Link>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            title="Close (Esc or click outside)"
            className="focus-ring inline-flex h-8 w-8 items-center justify-center rounded-lg border border-hairline bg-obsidian/80 text-slate-400 transition hover:border-slate-500 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Unified Sign In / Sign Up Switcher */}
        {mode !== "reset" ? (
          <div className="mt-5 grid grid-cols-2 rounded-xl border border-hairline bg-obsidian p-1">
            <button
              type="button"
              onClick={() => switchMode("login")}
              className={`focus-ring rounded-lg py-2 text-xs font-semibold transition ${
                mode === "login"
                  ? "bg-indigo-studio text-white shadow-sm"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode("register")}
              className={`focus-ring rounded-lg py-2 text-xs font-semibold transition ${
                mode === "register"
                  ? "bg-indigo-studio text-white shadow-sm"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Create Account
            </button>
          </div>
        ) : null}

        {/* Heading */}
        <div className="mt-5">
          <h1 className="font-display text-xl font-semibold text-white">
            {mode === "login"
              ? "Welcome back to Studio"
              : mode === "register"
                ? "Create your ClipForge studio"
                : "Reset password"}
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            {mode === "login"
              ? "Continue with Google, Facebook, or email to access your clips & renders."
              : mode === "register"
                ? "Instant private workspace, Brand Kit defaults, and AI clip pipeline."
                : "Generate a time-limited token and set a new password."}
          </p>
        </div>

        {/* One-Click OAuth Providers (shown on Sign In & Sign Up) */}
        {mode !== "reset" && (
          <div className="mt-4 space-y-2.5">
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <button
                type="button"
                disabled={oauthBusy !== null}
                onClick={() => void handleOAuthStart("google")}
                className="focus-ring inline-flex items-center justify-center gap-2 rounded-lg border border-hairline bg-obsidian px-3.5 py-2.5 text-xs font-semibold text-slate-100 transition hover:border-slate-500 hover:bg-slate-900 disabled:opacity-60"
              >
                <GoogleMark />
                <span>{oauthBusy === "google" ? "Connecting..." : "Google"}</span>
                {googleMeta && !googleMeta.configured && (
                  <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
                    Setup
                  </span>
                )}
              </button>

              <button
                type="button"
                disabled={oauthBusy !== null}
                onClick={() => void handleOAuthStart("facebook")}
                className="focus-ring inline-flex items-center justify-center gap-2 rounded-lg border border-hairline bg-obsidian px-3.5 py-2.5 text-xs font-semibold text-slate-100 transition hover:border-slate-500 hover:bg-slate-900 disabled:opacity-60"
              >
                <FacebookMark />
                <span>{oauthBusy === "facebook" ? "Connecting..." : "Facebook"}</span>
                {fbMeta && !fbMeta.configured && (
                  <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
                    Setup
                  </span>
                )}
              </button>
            </div>

            {setupInfo && (
              <div className="rounded-xl border border-amber-500/35 bg-amber-950/30 p-3.5 text-xs text-slate-200">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-1.5 font-semibold text-amber-300">
                    <Settings2 className="h-3.5 w-3.5 shrink-0" />
                    <span>{setupInfo.display_name} OAuth Setup Required</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSetupInfo(null)}
                    aria-label="Dismiss setup info"
                    className="text-slate-400 hover:text-white"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <p className="mt-1.5 leading-relaxed text-slate-300">
                  Add <code className="rounded bg-black/50 px-1 py-0.5 font-mono text-[11px] text-sky-300">{setupInfo.missing_env_keys.join(", ")}</code> in <code className="font-mono text-[11px]">.env</code> (or cloud env), then whitelist this Redirect URI:
                </p>
                <div className="mt-2 flex items-center gap-1.5 rounded-lg border border-hairline bg-black/50 px-2.5 py-1.5">
                  <code className="min-w-0 flex-1 truncate font-mono text-[11px] text-emerald-300">
                    {setupInfo.backend_callback_hint}
                  </code>
                  <button
                    type="button"
                    onClick={() => void copyUri(setupInfo.backend_callback_hint)}
                    className="inline-flex shrink-0 items-center gap-1 rounded border border-hairline bg-graphite px-2 py-0.5 text-[10px] font-medium text-slate-200 hover:text-white"
                  >
                    {copiedUri ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                    {copiedUri ? "Copied" : "Copy"}
                  </button>
                </div>
                <a
                  href={setupInfo.setup_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-2.5 inline-flex items-center gap-1 text-[11px] font-medium text-sky-400 hover:text-sky-300"
                >
                  Open {setupInfo.display_name} Developer Console
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            )}

            <div className="relative py-1">
              <div className="absolute inset-0 flex items-center" aria-hidden="true">
                <div className="w-full border-t border-hairline" />
              </div>
              <div className="relative flex justify-center text-[11px] uppercase tracking-wider">
                <span className="bg-graphite px-2.5 text-slate-500">or with email</span>
              </div>
            </div>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mt-3 rounded-lg border border-rose-500/40 bg-rose-950/60 px-3.5 py-2.5 text-xs text-rose-200"
          >
            {error}
          </div>
        )}

        {/* Email Sign In */}
        {mode === "login" && (
          <form onSubmit={handleLoginSubmit} className="mt-3 space-y-3.5">
            <div>
              <label htmlFor="auth-login-email" className="block text-xs font-medium text-slate-300">
                Email address
              </label>
              <input
                id="auth-login-email"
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
                <label htmlFor="auth-login-password" className="block text-xs font-medium text-slate-300">
                  Password
                </label>
                <button
                  type="button"
                  onClick={() => switchMode("reset")}
                  className="text-xs text-sky-400 hover:text-sky-300"
                >
                  Forgot password?
                </button>
              </div>
              <input
                id="auth-login-password"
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
        )}

        {/* Email Create Account */}
        {mode === "register" && (
          <form onSubmit={handleRegisterSubmit} className="mt-3 space-y-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="auth-reg-name" className="block text-xs font-medium text-slate-300">
                  Full name
                </label>
                <input
                  id="auth-reg-name"
                  type="text"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Aarav Sharma"
                  className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3 py-2 text-sm text-white placeholder-slate-500"
                />
              </div>

              <div>
                <label htmlFor="auth-reg-ws" className="block text-xs font-medium text-slate-300">
                  Studio name (optional)
                </label>
                <input
                  id="auth-reg-ws"
                  type="text"
                  value={workspaceName}
                  onChange={(e) => setWorkspaceName(e.target.value)}
                  placeholder="Aarav Media"
                  className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3 py-2 text-sm text-white placeholder-slate-500"
                />
              </div>
            </div>

            <div>
              <label htmlFor="auth-reg-email" className="block text-xs font-medium text-slate-300">
                Email address
              </label>
              <input
                id="auth-reg-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="creator@studio.com"
                className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2 text-sm text-white placeholder-slate-500"
              />
            </div>

            <div>
              <label htmlFor="auth-reg-pw" className="block text-xs font-medium text-slate-300">
                Password (8+ characters)
              </label>
              <input
                id="auth-reg-pw"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Create a strong password"
                className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2 text-sm text-white placeholder-slate-500"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="focus-ring inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-studio px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-deep disabled:opacity-60"
            >
              {submitting ? "Creating workspace..." : "Create Studio Account"}
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>
        )}

        {/* Inline Reset Password */}
        {mode === "reset" && (
          <div className="mt-4 space-y-4">
            {resetStep === "request" && (
              <form onSubmit={handleResetRequest} className="space-y-3.5">
                <div>
                  <label htmlFor="auth-reset-email" className="block text-xs font-medium text-slate-300">
                    Account email
                  </label>
                  <input
                    id="auth-reset-email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="creator@studio.com"
                    className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3.5 py-2.5 text-sm text-white"
                  />
                </div>
                <button
                  type="submit"
                  disabled={submitting}
                  className="focus-ring inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-studio px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-deep disabled:opacity-60"
                >
                  <KeyRound className="h-4 w-4" />
                  {submitting ? "Sending..." : "Send reset instructions"}
                </button>
              </form>
            )}

            {resetStep === "confirm" && (
              <form onSubmit={handleResetConfirm} className="space-y-3.5">
                {resetMessage && (
                  <p className="rounded-lg border border-sky-500/30 bg-sky-950/40 p-2.5 text-xs text-sky-200">
                    {resetMessage}
                  </p>
                )}
                {devResetToken && (
                  <p className="rounded-lg border border-amber-500/30 bg-amber-950/40 p-2.5 font-mono text-[11px] text-amber-200">
                    Local dev reset token pre-filled: {devResetToken}
                  </p>
                )}
                <div>
                  <label htmlFor="auth-reset-token" className="block text-xs font-medium text-slate-300">
                    Reset token
                  </label>
                  <input
                    id="auth-reset-token"
                    type="text"
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3 py-2 font-mono text-xs text-white"
                  />
                </div>
                <div>
                  <label htmlFor="auth-reset-pw" className="block text-xs font-medium text-slate-300">
                    New password
                  </label>
                  <input
                    id="auth-reset-pw"
                    type="password"
                    required
                    minLength={8}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className="focus-ring studio-inset mt-1.5 w-full rounded-lg px-3 py-2 text-sm text-white"
                  />
                </div>
                <button
                  type="submit"
                  disabled={submitting}
                  className="focus-ring w-full rounded-lg bg-indigo-studio px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-deep disabled:opacity-60"
                >
                  {submitting ? "Updating..." : "Update password"}
                </button>
              </form>
            )}

            {resetStep === "done" && (
              <p className="rounded-lg border border-emerald-500/40 bg-emerald-950/50 p-3 text-xs text-emerald-200">
                Password updated. Previous sessions have been revoked.
              </p>
            )}

            <button
              type="button"
              onClick={() => switchMode("login")}
              className="w-full text-center text-xs font-medium text-sky-400 hover:text-sky-300"
            >
              Back to Sign In
            </button>
          </div>
        )}

        <p className="mt-4 text-center text-[11px] text-slate-500">
          Click outside or press <kbd className="rounded border border-hairline bg-obsidian px-1 py-0.5 text-[10px] text-slate-300">Esc</kbd> to close
        </p>
      </div>
    </div>
  );
}
