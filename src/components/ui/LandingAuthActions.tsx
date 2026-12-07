"use client";

import React from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { AuthMode } from "@/components/ui/AuthDialog";
import { useAuth } from "@/features/shared/auth-context";

export function LandingHeaderAuth() {
  const { user, openAuthModal } = useAuth();

  if (user) {
    return (
      <div className="flex items-center gap-3">
        <span className="hidden text-xs text-slate-400 sm:inline">{user.email}</span>
        <Link
          href="/dashboard"
          className="focus-ring inline-flex items-center gap-1.5 rounded-lg bg-indigo-studio px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-deep"
        >
          Open Studio
          <ArrowRight className="h-4 w-4" />
        </Link>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-3">
      <button
        type="button"
        onClick={() => openAuthModal("login", "/dashboard")}
        className="focus-ring rounded-lg border border-hairline bg-graphite px-4 py-2 text-sm font-medium text-slate-200 transition hover:border-slate-500 hover:text-white"
      >
        Sign in
      </button>
      <button
        type="button"
        onClick={() => openAuthModal("register", "/studio")}
        className="focus-ring inline-flex items-center gap-1.5 rounded-lg bg-indigo-studio px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-deep"
      >
        Open Studio
        <ArrowRight className="h-4 w-4" />
      </button>
    </div>
  );
}

export function LandingAuthButton({
  mode,
  nextPath = "/dashboard",
  className,
  children,
}: {
  mode: AuthMode;
  nextPath?: string;
  className: string;
  children: React.ReactNode;
}) {
  const { user, openAuthModal } = useAuth();

  if (user) {
    return (
      <Link href={nextPath} className={className}>
        {children}
      </Link>
    );
  }

  return (
    <button
      type="button"
      onClick={() => openAuthModal(mode, nextPath)}
      className={className}
    >
      {children}
    </button>
  );
}
