"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { AuthDialog, AuthMode } from "@/components/ui/AuthDialog";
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
  establishSession: (data: AuthResponse) => void;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    workspace_name?: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  openAuthModal: (mode?: AuthMode, nextPath?: string) => void;
  closeAuthModal: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [workspace, setWorkspace] = useState<WorkspaceSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [modalMode, setModalMode] = useState<AuthMode | null>(null);
  const [modalNextPath, setModalNextPath] = useState<string>("/dashboard");

  const establishSession = useCallback((data: AuthResponse) => {
    saveTokens(data.access_token, data.refresh_token);
    setUser(data.user);
    setWorkspace(data.workspace);
    setLoading(false);
  }, []);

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

  const login = useCallback(
    async (email: string, password: string) => {
      const data = await apiRequest<AuthResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      establishSession(data);
    },
    [establishSession]
  );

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
      establishSession(data);
    },
    [establishSession]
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

  const openAuthModal = useCallback((mode: AuthMode = "login", nextPath = "/dashboard") => {
    setModalNextPath(nextPath);
    setModalMode(mode);
  }, []);

  const closeAuthModal = useCallback(() => {
    setModalMode(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        workspace,
        loading,
        refreshMe,
        establishSession,
        login,
        register,
        logout,
        openAuthModal,
        closeAuthModal,
      }}
    >
      {children}
      {modalMode !== null && (
        <AuthDialog
          mode={modalMode}
          onModeChange={setModalMode}
          onClose={closeAuthModal}
          nextPath={modalNextPath}
        />
      )}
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
