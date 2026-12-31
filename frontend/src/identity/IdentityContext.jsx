import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { env } from '../config/env.js';
import { formatFastApiErrorDetail } from '../services/responseHandler.js';

const IdentityContext = createContext(null);
const SESSION_STORAGE_KEY = 'ocean_intel_identity_session_v1';

function readStoredSession() {
  try {
    const raw = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed.access_token !== 'string' || !parsed.access_token) {
      return null;
    }
    if (parsed.expires_at && new Date(parsed.expires_at).getTime() <= Date.now()) {
      window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function writeStoredSession(session) {
  try {
    if (!session || !session.access_token) {
      window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
      return;
    }
    window.sessionStorage.setItem(
      SESSION_STORAGE_KEY,
      JSON.stringify({
        access_token: session.access_token,
        token_type: session.token_type || 'bearer',
        expires_at: session.expires_at || null,
      })
    );
  } catch {
    // Ignore storage quota/privacy-mode errors; keep in-memory state working.
  }
}

export function IdentityProvider({ children }) {
  const [session, setSessionState] = useState(() => readStoredSession());
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(() => Boolean(readStoredSession()));

  const clearSession = useCallback(() => {
    setSessionState(null);
    setUser(null);
    writeStoredSession(null);
  }, []);

  const setSession = useCallback((next) => {
    if (!next || !next.access_token) {
      clearSession();
      return;
    }
    setSessionState({
      access_token: next.access_token,
      token_type: next.token_type || 'bearer',
      expires_at: next.expires_at || null,
    });
    if (next.user) {
      setUser(next.user);
    }
    writeStoredSession(next);
  }, [clearSession]);

  const request = useCallback(
    async (path, options = {}, overrideToken = null) => {
      const baseUrl = env.apiBaseUrl;
      if (!baseUrl) {
        throw new Error('VITE_API_BASE_URL is not configured in frontend/.env.');
      }
      const token = overrideToken ?? session?.access_token ?? null;
      const response = await fetch(`${baseUrl}/api/v1/identity${path}`, {
        ...options,
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...options.headers,
        },
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 401 && token && path !== '/login') {
          clearSession();
        }
        const message = formatFastApiErrorDetail(body, `Request failed (${response.status})`);
        const error = new Error(message);
        error.status = response.status;
        error.data = body;
        throw error;
      }
      return body;
    },
    [session?.access_token, clearSession]
  );

  const refreshUser = useCallback(
    async (overrideToken = null) => {
      const token = overrideToken ?? session?.access_token ?? null;
      if (!token) {
        setUser(null);
        return null;
      }
      const profile = await request('/me', { method: 'GET' }, token);
      setUser(profile);
      return profile;
    },
    [request, session?.access_token]
  );

  // Validate stored session token against the backend on initial mount / page refresh.
  useEffect(() => {
    let active = true;
    const initial = readStoredSession();
    if (!initial?.access_token) {
      setLoading(false);
      return undefined;
    }
    (async () => {
      try {
        const profile = await request('/me', { method: 'GET' }, initial.access_token);
        if (!active) return;
        setSessionState(initial);
        setUser(profile);
      } catch {
        if (!active) return;
        clearSession();
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const login = useCallback(
    async (credentials) => {
      const result = await request('/login', {
        method: 'POST',
        body: JSON.stringify(credentials),
      });
      setSession(result);
      try {
        await refreshUser(result.access_token);
      } catch {
        // Keep the verified login user payload if secondary /me enrichment fails transiently.
      }
      return result;
    },
    [request, setSession, refreshUser]
  );

  const logout = useCallback(async () => {
    try {
      if (session?.access_token) {
        await request('/logout', { method: 'POST' });
      }
    } catch {
      // Ignore network/already-revoked errors on logout; always clear local state.
    } finally {
      clearSession();
    }
  }, [request, session?.access_token, clearSession]);

  const hasRole = useCallback(
    (...roles) => Boolean(user?.role && roles.includes(user.role)),
    [user?.role]
  );

  const value = useMemo(
    () => ({
      session: session && user ? { ...session, user } : session,
      token: session?.access_token || null,
      user,
      loading,
      isAuthenticated: Boolean(session?.access_token && user),
      request,
      setSession,
      login,
      logout,
      refreshUser,
      hasRole,
    }),
    [session, user, loading, request, setSession, login, logout, refreshUser, hasRole]
  );

  return <IdentityContext.Provider value={value}>{children}</IdentityContext.Provider>;
}

export function useIdentity() {
  const value = useContext(IdentityContext);
  if (!value) throw new Error('useIdentity must be inside IdentityProvider');
  return value;
}
