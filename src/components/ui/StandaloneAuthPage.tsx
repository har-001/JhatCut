"use client";

import React, { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AuthDialog, AuthMode, safeInternalPath } from "@/components/ui/AuthDialog";

function StandaloneAuthInner({ initialMode }: { initialMode: AuthMode }) {
  const router = useRouter();
  const params = useSearchParams();
  const [mode, setMode] = useState<AuthMode>(initialMode);

  const nextPath = safeInternalPath(params.get("next"), "/dashboard");

  const handleClose = () => {
    router.push("/");
  };

  return (
    <AuthDialog
      isPage
      mode={mode}
      onModeChange={setMode}
      onClose={handleClose}
      nextPath={nextPath}
    />
  );
}

export function StandaloneAuthPage({ initialMode }: { initialMode: AuthMode }) {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-obsidian text-sm text-slate-400">
          Loading Studio authentication...
        </div>
      }
    >
      <StandaloneAuthInner initialMode={initialMode} />
    </Suspense>
  );
}
