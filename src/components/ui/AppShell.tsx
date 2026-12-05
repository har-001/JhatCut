"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  Clapperboard,
  FolderKanban,
  LogOut,
  Menu,
  Palette,
  Scissors,
  Settings,
  Share2,
  Sparkles,
  X,
} from "lucide-react";
import { BRAND_CONFIG } from "@/features/shared/brand";
import { useAuth } from "@/features/shared/auth-context";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: FolderKanban },
  { href: "/studio", label: "AI Studio", icon: Sparkles },
  { href: "/editor", label: "Video Editor", icon: Scissors },
  { href: "/social", label: "Social Hub", icon: Share2 },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/brand-kit", label: "Brand Kit", icon: Palette },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, workspace, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    router.push("/login");
  };

  const navContent = (
    <div className="flex h-full flex-col justify-between p-4">
      <div>
        <Link href="/dashboard" className="focus-ring flex items-center gap-2.5 rounded-lg px-2 py-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-indigo-400/40 bg-indigo-600/20 text-indigo-300">
            <Clapperboard className="h-5 w-5" />
          </div>
          <div>
            <p className="font-display text-sm font-semibold tracking-tight text-white">
              {BRAND_CONFIG.name}
            </p>
            <p className="text-[11px] text-slate-400">{workspace?.name || "Creator Studio"}</p>
          </div>
        </Link>

        <nav className="mt-6 space-y-1" aria-label="Workspace navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`focus-ring flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                  active
                    ? "border border-indigo-400/35 bg-indigo-500/15 text-white shadow-bezel"
                    : "border border-transparent text-slate-400 hover:bg-slate-900/70 hover:text-slate-100"
                }`}
              >
                <Icon className={`h-4 w-4 ${active ? "text-sky-400" : "text-slate-500"}`} />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3 border-t border-hairline pt-4">
        <div className="studio-inset rounded-lg p-3 text-xs">
          <div className="flex items-center justify-between text-slate-300">
            <span className="font-medium uppercase tracking-wider text-slate-400">
              {workspace?.plan_tier || "free"} Plan
            </span>
            <span className="font-mono text-sky-400">
              {workspace?.monthly_minutes_limit ?? 30}m cap
            </span>
          </div>
          <p className="mt-1 truncate text-slate-400">{user?.email}</p>
        </div>
        <button
          type="button"
          onClick={handleLogout}
          className="focus-ring flex w-full items-center justify-center gap-2 rounded-lg border border-hairline bg-slate-900/70 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-slate-500 hover:text-white"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-obsidian text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-hairline bg-graphite lg:block">
        {navContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 w-64 border-r border-hairline bg-graphite">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation menu"
              className="focus-ring absolute right-3 top-3 rounded-md p-1.5 text-slate-400 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
            {navContent}
          </aside>
        </div>
      )}

      {/* Main Workspace */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-hairline bg-obsidian/90 backdrop-blur-md">
          <div className="flex flex-wrap items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation menu"
                className="focus-ring rounded-lg border border-hairline bg-graphite p-2 text-slate-300 lg:hidden"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div>
                <h1 className="font-display text-lg font-semibold tracking-tight text-white sm:text-xl">
                  {title}
                </h1>
                {subtitle && <p className="text-xs text-slate-400">{subtitle}</p>}
              </div>
            </div>
            {actions && <div className="flex items-center gap-2.5">{actions}</div>}
          </div>
        </header>
        <main className="flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
