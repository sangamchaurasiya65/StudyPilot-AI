import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, getStoredSession, setStoredSession } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => getStoredSession()?.user || null);
  const [profile, setProfile] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);

  const loadSession = useCallback(async () => {
    const stored = getStoredSession();
    if (!stored?.access_token) {
      setUser(null);
      setProfile(null);
      setAuthLoading(false);
      return;
    }

    try {
      const me = await api.me();
      setUser(me);
      const prof = await api.getProfile().catch(() => null);
      if (prof) setProfile(prof);
    } catch {
      setStoredSession(null);
      setUser(null);
      setProfile(null);
    } finally {
      setAuthLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  const login = useCallback(async ({ email, password }) => {
    const res = await api.login({ email, password });
    setStoredSession({
      access_token: res.access_token,
      refresh_token: res.refresh_token,
      user: res.user,
    });
    setUser(res.user);
    const prof = await api.getProfile().catch(() => null);
    setProfile(prof);
    return res;
  }, []);

  const signup = useCallback(async ({ email, password, full_name }) => {
    const res = await api.signup({ email, password, full_name });
    if (res.access_token && !res.requires_email_confirmation) {
      setStoredSession({
        access_token: res.access_token,
        refresh_token: res.refresh_token,
        user: res.user,
      });
      setUser(res.user);
      const prof = await api.getProfile().catch(() => null);
      setProfile(prof);
    }
    return res;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // always clear local session even if server unreachable
    } finally {
      setStoredSession(null);
      setUser(null);
      setProfile(null);
    }
  }, []);

  const updateProfile = useCallback(async (updates) => {
    const updated = await api.updateProfile(updates);
    setProfile(updated);
    if (updated.full_name !== undefined) {
      setUser((prev) => (prev ? { ...prev, full_name: updated.full_name } : prev));
    }
    return updated;
  }, []);

  const value = useMemo(
    () => ({
      user,
      profile,
      authLoading,
      isAuthenticated: Boolean(user),
      login,
      signup,
      logout,
      updateProfile,
      refreshSession: loadSession,
    }),
    [user, profile, authLoading, login, signup, logout, updateProfile, loadSession]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
