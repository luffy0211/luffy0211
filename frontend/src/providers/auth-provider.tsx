"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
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

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const [hasToken, setHasToken] = useState<boolean>(false);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    setHasToken(!!getToken());
    setHydrated(true);
    if (typeof window === "undefined") return;
    const sync = () => setHasToken(!!getToken());
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);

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
      setHasToken(false);
      qc.removeQueries({ queryKey: ["auth", "me"] });
    }
  }, [query.error, qc]);

  const setSession = useCallback(
    (user: UserInfo, accessToken: string, refreshToken?: string) => {
      setToken(accessToken);
      if (refreshToken) setRefreshToken(refreshToken);
      qc.setQueryData(["auth", "me"], user);
      setHasToken(true);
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
    setHasToken(false);
  }, [qc]);

  const refresh = useCallback(async () => {
    await qc.invalidateQueries({ queryKey: ["auth", "me"] });
  }, [qc]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user: query.data ?? null,
      isLoading: !hydrated || (hasToken && query.isLoading),
      setSession,
      logout,
      refresh,
    }),
    [query.data, query.isLoading, hydrated, hasToken, setSession, logout, refresh],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
