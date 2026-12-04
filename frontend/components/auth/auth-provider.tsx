
"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import {
  apiRequest,
  restoreSession,
  setAccessToken,
  type AuthUser,
} from "@/lib/api/client";

interface LoginCredentials {
  email: string;
  password: string;
}

type AuthStatus =
  | "loading"
  | "authenticated"
  | "unauthenticated";

interface AuthContextValue {
  user: AuthUser | null;
  status: AuthStatus;
  isAuthenticated: boolean;
  login: (credentials: LoginCredentials) => Promise<AuthUser>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<AuthUser | null>;
}

const AuthContext = createContext<AuthContextValue | undefined>(
  undefined,
);

export function AuthProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");

  const refreshSession = useCallback(async () => {
    try {
      const response = await restoreSession();

      setAccessToken(response.access_token);
      setUser(response.user);
      setStatus("authenticated");

      return response.user;
    } catch {
      setAccessToken(null);
      setUser(null);
      setStatus("unauthenticated");

      return null;
    }
  }, []);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  const login = useCallback(
    async (credentials: LoginCredentials) => {
      const response = await apiRequest<{
        access_token: string;
        user: AuthUser;
      }>("/auth/login", {
        method: "POST",
        authenticated: false,
        retryOnUnauthorized: false,
        body: JSON.stringify(credentials),
      });

      setAccessToken(response.access_token);
      setUser(response.user);
      setStatus("authenticated");

      return response.user;
    },
    [],
  );

  const logout = useCallback(async () => {
    try {
      if (user) {
        await apiRequest("/auth/logout", {
          method: "POST",
          retryOnUnauthorized: false,
        });
      }
    } finally {
      setAccessToken(null);
      setUser(null);
      setStatus("unauthenticated");
    }
  }, [user]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      status,
      isAuthenticated: status === "authenticated",
      login,
      logout,
      refreshSession,
    }),
    [user, status, login, logout, refreshSession],
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error(
      "useAuth must be used inside AuthProvider.",
    );
  }

  return context;
}
