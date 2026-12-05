"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  apiRequest,
  AuthResponse,
  clearTokens,
  getStoredAccessToken,
  getStoredRefreshToken,
  saveTokens,
  UserProfile,
  WorkspaceSummary,
} from "./api";

interface AuthContextValue {
  user: UserProfile | null;
  workspace: WorkspaceSummary | null;
  loading: boolean;
  refreshMe: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    workspace_name?: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [workspace, setWorkspace] = useState<WorkspaceSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshMe = useCallback(async () => {
    const token = getStoredAccessToken();
    const refresh = getStoredRefreshToken();
    if (!token && !refresh) {
      setUser(null);
      setWorkspace(null);
      setLoading(false);
      return;
    }
    try {
      const me = await apiRequest<{ user: UserProfile; workspace: WorkspaceSummary }>("/auth/me");
      setUser(me.user);
      setWorkspace(me.workspace);
    } catch {
      clearTokens();
      setUser(null);
      setWorkspace(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshMe();
  }, [refreshMe]);

  const login = useCallback(async (email: string, password: string) => {
    const data = await apiRequest<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    saveTokens(data.access_token, data.refresh_token);
    setUser(data.user);
    setWorkspace(data.workspace);
  }, []);

  const register = useCallback(
    async (payload: {
      email: string;
      password: string;
      full_name: string;
      workspace_name?: string;
    }) => {
      const data = await apiRequest<AuthResponse>("/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      saveTokens(data.access_token, data.refresh_token);
      setUser(data.user);
      setWorkspace(data.workspace);
    },
    []
  );

  const logout = useCallback(async () => {
    const refresh = getStoredRefreshToken();
    try {
      await apiRequest("/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: refresh }),
      });
    } catch {
      // Ignore logout network error when clearing client session
    } finally {
      clearTokens();
      setUser(null);
      setWorkspace(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ user, workspace, loading, refreshMe, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
