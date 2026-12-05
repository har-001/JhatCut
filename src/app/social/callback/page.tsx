"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { RequireAuth } from "@/components/ui/RequireAuth";
import { ApiError, apiRequest } from "@/features/shared/api";

function OAuthCallbackInner() {
  const router = useRouter();
  const params = useSearchParams();
  const [statusText, setStatusText] = useState("Completing encrypted OAuth token exchange...");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const platform = params.get("platform");
    const code = params.get("code");
    const state = params.get("state");
    if (!platform || !code || !state) {
      setError("Missing OAuth callback parameters (platform, code, or state).");
      return;
    }

    void (async () => {
      try {
        await apiRequest(`/social/oauth/${platform}/callback`, {
          method: "POST",
          body: JSON.stringify({ code, state }),
        });
        setStatusText("Connected! Redirecting to Social Hub...");
        router.replace("/social");
      } catch (err) {
        setError(err instanceof ApiError ? err.detail : "OAuth verification failed");
      }
    })();
  }, [params, router]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-obsidian px-4">
      <div className="studio-panel max-w-md rounded-2xl p-6 text-center">
        <h1 className="font-display text-lg font-semibold text-white">Social Account Authorization</h1>
        {error ? (
          <div className="mt-4 space-y-4">
            <p className="rounded-lg border border-rose-500/40 bg-rose-950/60 p-3 text-sm text-rose-200">
              {error}
            </p>
            <Link
              href="/social"
              className="inline-block rounded-lg bg-indigo-studio px-4 py-2 text-sm font-semibold text-white"
            >
              Back to Social Hub
            </Link>
          </div>
        ) : (
          <p className="mt-3 text-sm text-slate-300">{statusText}</p>
        )}
      </div>
    </div>
  );
}

export default function SocialCallbackPage() {
  return (
    <RequireAuth>
      <Suspense fallback={<div className="flex min-h-screen items-center justify-center bg-obsidian text-sm text-slate-400">Processing OAuth...</div>}>
        <OAuthCallbackInner />
      </Suspense>
    </RequireAuth>
  );
}
