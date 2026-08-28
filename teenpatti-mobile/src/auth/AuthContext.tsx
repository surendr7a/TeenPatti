import React, { createContext, useContext, useEffect, useState, useCallback } from "react";

import { exchangeAuth0Token, me as fetchMe } from "../api/auth";
import { clearTokens, getTokens, setOnAuthExpired, setTokens } from "../api/client";
import type { Me } from "../api/types";

type AuthState = {
  loading: boolean;
  user: Me | null;
  loginWithAuth0IdToken: (idToken: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<Me | null>(null);

  const logout = useCallback(async () => {
    await clearTokens();
    setUser(null);
  }, []);

  useEffect(() => {
    setOnAuthExpired(() => setUser(null));
  }, []);

  useEffect(() => {
    (async () => {
      const { access } = await getTokens();
      if (access) {
        try {
          setUser(await fetchMe());
        } catch {
          await clearTokens();
        }
      }
      setLoading(false);
    })();
  }, []);

  const loginWithAuth0IdToken = useCallback(async (idToken: string) => {
    const { access, refresh, user: loggedInUser } = await exchangeAuth0Token(idToken);
    await setTokens(access, refresh);
    setUser(loggedInUser);
  }, []);

  const refreshMe = useCallback(async () => {
    setUser(await fetchMe());
  }, []);

  return (
    <AuthContext.Provider value={{ loading, user, loginWithAuth0IdToken, logout, refreshMe }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
