"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useSyncExternalStore } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { me as fetchMe } from "@/lib/api/auth";
import {
  clearAuth,
  getToken,
  setRefreshToken,
  setToken,
  AuthExpiredError,
} from "@/lib/api/client";
import type { UserInfo } from "@/lib/types";

interface AuthContextValue {
  user: UserInfo | null;
  isLoading: boolean;
  setSession: (user: UserInfo, accessToken: string, refreshToken?: string) => void;
  logout: () => void;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);
const AUTH_CHANGED_EVENT = "jvlang-auth-changed";

function getHasTokenSnapshot() {
  return typeof window !== "undefined" && Boolean(getToken());
}

function getServerHasTokenSnapshot() {
  return false;
}

function subscribeAuthTokenChange(callback: () => void) {
  if (typeof window === "undefined") return () => {};
  const sync = () => callback();
  window.addEventListener("storage", sync);
  window.addEventListener(AUTH_CHANGED_EVENT, sync);
  return () => {
    window.removeEventListener("storage", sync);
    window.removeEventListener(AUTH_CHANGED_EVENT, sync);
  };
}

function notifyAuthChanged() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(AUTH_CHANGED_EVENT));
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const hasToken = useSyncExternalStore(
    subscribeAuthTokenChange,
    getHasTokenSnapshot,
    getServerHasTokenSnapshot,
  );

  const query = useQuery({
    queryKey: ["auth", "me"],
    queryFn: () => fetchMe(),
    enabled: hasToken,
    staleTime: 5 * 60_000,
    retry: (failureCount, error) => {
      if (error instanceof AuthExpiredError) return false;
      return failureCount < 1;
    },
  });

  useEffect(() => {
    if (query.error instanceof AuthExpiredError) {
      clearAuth();
      qc.removeQueries({ queryKey: ["auth", "me"] });
      qc.removeQueries({ queryKey: ["app-config"] });
      notifyAuthChanged();
    }
  }, [query.error, qc]);

  const setSession = useCallback(
    (user: UserInfo, accessToken: string, refreshToken?: string) => {
      setToken(accessToken);
      if (refreshToken) setRefreshToken(refreshToken);
      qc.removeQueries({ queryKey: ["app-config"] });
      qc.setQueryData(["auth", "me"], user);
      notifyAuthChanged();
    },
    [qc],
  );

  const logout = useCallback(() => {
    clearAuth();
    if (typeof window !== "undefined") {
      localStorage.removeItem("jvlang_saved_user");
      localStorage.removeItem("jvlang_saved_pwd");
      localStorage.removeItem("jvlang_auto_login");
    }
    qc.removeQueries({ queryKey: ["auth", "me"] });
    qc.clear();
    notifyAuthChanged();
  }, [qc]);

  const refresh = useCallback(async () => {
    await qc.invalidateQueries({ queryKey: ["auth", "me"] });
  }, [qc]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user: query.data ?? null,
      isLoading: hasToken && query.isLoading,
      setSession,
      logout,
      refresh,
    }),
    [query.data, query.isLoading, hasToken, setSession, logout, refresh],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
