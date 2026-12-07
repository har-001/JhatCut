/** Typed API client with automatic JWT bearer injection and refresh-token rotation. */

export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "/api/v1").replace(/\/$/, "");

const ACCESS_KEY = "cf_access_token";
const REFRESH_KEY = "cf_refresh_token";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: string;
  auth_provider?: string;
  avatar_url?: string | null;
  is_active: boolean;
  email_verified: boolean;
  created_at: string;
}

export interface AuthOAuthProviderInfo {
  provider: "google" | "facebook" | string;
  display_name: string;
  configured: boolean;
  missing_env_keys: string[];
  callback_path: string;
  backend_callback_hint: string;
  setup_url: string;
  documentation_notes: string;
}

export interface WorkspaceSummary {
  id: string;
  name: string;
  slug: string;
  plan_tier: string;
  monthly_minutes_limit: number;
  storage_limit_mb: number;
}

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserProfile;
  workspace: WorkspaceSummary;
}

export interface ProjectItem {
  id: string;
  workspace_id: string;
  owner_id: string;
  title: string;
  description: string | null;
  status: "active" | "archived";
  default_language: string;
  target_platforms: string[];
  brand_kit_id: string | null;
  created_at: string;
  updated_at: string;
  media_count: number;
  candidate_count: number;
  clip_count: number;
  render_count: number;
  thumbnail_url: string | null;
  latest_job_status: string | null;
}

export function getStoredAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ACCESS_KEY);
}

export function getStoredRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(REFRESH_KEY);
}

export function saveTokens(access: string, refresh: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(ACCESS_KEY, access);
  window.localStorage.setItem(REFRESH_KEY, refresh);
}

export function clearTokens(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(ACCESS_KEY);
  window.localStorage.removeItem(REFRESH_KEY);
}

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

let inflightRefresh: Promise<string | null> | null = null;

async function attemptTokenRefresh(): Promise<string | null> {
  const refresh = getStoredRefreshToken();
  if (!refresh) return null;
  if (!inflightRefresh) {
    inflightRefresh = (async () => {
      try {
        const res = await fetch(`${API_BASE}/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refresh }),
        });
        if (!res.ok) {
          clearTokens();
          return null;
        }
        const data = (await res.json()) as AuthResponse;
        saveTokens(data.access_token, data.refresh_token);
        return data.access_token;
      } catch {
        clearTokens();
        return null;
      } finally {
        inflightRefresh = null;
      }
    })();
  }
  return inflightRefresh;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  retryOnAuth = true
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = getStoredAccessToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401 && retryOnAuth && !path.startsWith("/auth/refresh")) {
    const newAccess = await attemptTokenRefresh();
    if (newAccess) {
      headers.set("Authorization", `Bearer ${newAccess}`);
      const retried = await fetch(`${API_BASE}${path}`, { ...options, headers });
      if (retried.ok) {
        return (await retried.json()) as T;
      }
      const errBody = await retried.json().catch(() => ({ detail: retried.statusText }));
      throw new ApiError(retried.status, errBody.detail || "Request failed");
    }
  }

  if (!response.ok) {
    const errBody = await response.json().catch(() => ({ detail: response.statusText }));
    const detail =
      typeof errBody.detail === "string"
        ? errBody.detail
        : Array.isArray(errBody.detail)
          ? errBody.detail.map((e: { msg?: string }) => e.msg).filter(Boolean).join(", ")
          : "Request failed";
    throw new ApiError(response.status, detail);
  }

  if (response.status === 204) {
    return {} as T;
  }
  return (await response.json()) as T;
}

export function formatMsToTimecode(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const idx = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  const val = bytes / Math.pow(1024, idx);
  return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}
