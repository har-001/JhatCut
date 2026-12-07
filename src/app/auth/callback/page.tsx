"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Clapperboard, X } from "lucide-react";
import { safeInternalPath } from "@/components/ui/AuthDialog";
import { ApiError, apiRequest, AuthResponse } from "@/features/shared/api";
import { useAuth } from "@/features/shared/auth-context";
import { BRAND_CONFIG } from "@/features/shared/brand";

function AuthOAuthCallbackInner() {
  const router = useRouter();
  const params = useSearchParams();
  const { establishSession } = useAuth();
  const [statusText, setStatusText] = useState("Completing Google / Facebook verification...");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const oauthError = params.get("error");
    const oauthErrorDesc = params.get("error_description");
    if (oauthError) {
      setError(oauthErrorDesc || `Sign-in cancelled or denied (${oauthError}).`);
      return;
    }

    const provider = params.get("provider");
    const code = params.get("code");
    const state = params.get("state");
    if (!provider || !code || !state) {
      setError("Missing OAuth callback parameters (provider, code, or state).");
      return;
    }

    let cancelled = false;
    void (async () => {
      try {
        const res = await apiRequest<AuthResponse>(`/auth/oauth/${provider}/callback`, {
          method: "POST",
          body: JSON.stringify({ code, state }),
        });
        if (cancelled) return;
        establishSession(res);
        const storedNext =
          typeof window !== "undefined" ? window.sessionStorage.getItem("cf_oauth_next") : null;
        if (typeof window !== "undefined") {
          window.sessionStorage.removeItem("cf_oauth_next");
        }
        const destination = safeInternalPath(storedNext, "/dashboard");
        setStatusText("Signed in! Opening studio...");
        router.replace(destination);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.detail : "OAuth verification failed");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [params, router, establishSession]);

  return (
    <div
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) router.push("/");
      }}
      className="studio-grid-bg flex min-h-screen items-center justify-center bg-obsidian px-4"
    >
      <div
        onMouseDown={(e) => e.stopPropagation()}
        className="studio-panel relative w-full max-w-md rounded-2xl p-7 text-center"
      >
        <Link
          href="/"
          aria-label="Close"
          className="focus-ring absolute right-4 top-4 inline-flex h-8 w-8 items-center justify-center rounded-lg border border-hairline bg-obsidian text-slate-400 hover:text-white"
        >
          <X className="h-4 w-4" />
        </Link>

        <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-xl border border-indigo-400/40 bg-indigo-600/20 text-indigo-300">
          <Clapperboard className="h-5 w-5" />
        </div>
        <h1 className="mt-4 font-display text-lg font-semibold text-white">
          {BRAND_CONFIG.name} Sign-In
        </h1>

        {error ? (
          <div className="mt-4 space-y-4">
            <p className="rounded-lg border border-rose-500/40 bg-rose-950/60 p-3 text-xs text-rose-200">
              {error}
            </p>
            <div className="flex items-center justify-center gap-3">
              <Link
                href="/login"
                className="focus-ring rounded-lg bg-indigo-studio px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-deep"
              >
                Try Again
              </Link>
              <Link
                href="/"
                className="focus-ring rounded-lg border border-hairline bg-obsidian px-4 py-2 text-xs font-medium text-slate-300 hover:text-white"
              >
                Back Home
              </Link>
            </div>
          </div>
        ) : (
          <p className="mt-3 text-sm text-slate-300">{statusText}</p>
        )}
      </div>
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-obsidian text-sm text-slate-400">
          Completing OAuth sign-in...
        </div>
      }
    >
      <AuthOAuthCallbackInner />
    </Suspense>
  );
}
