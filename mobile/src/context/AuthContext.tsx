/**
 * Authentication Context.
 * Manages Supabase / FastAPI JWT session persistence, live token validation on
 * app restart, clean logout with full state/storage clearing, and safe user switching.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import { getApiService } from '../services';
import {
  ApiError,
  setApiAuthToken,
  setUnauthorizedHandler,
} from '../services/api/client';
import { LoginRequest, RegisterRequest, User } from '../types/api';
import { useAppConfig } from './AppConfigContext';

export const TOKEN_KEY = '@fmt_auth_token';
export const USER_KEY = '@fmt_auth_user';
export const AUTH_MODE_KEY = '@fmt_auth_mode';
export const LEGACY_ACTIVE_HH_KEY = '@fmt_active_household_id';

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (payload: LoginRequest) => Promise<void>;
  register: (payload: RegisterRequest) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  updateProfile: (payload: { full_name?: string }) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

async function clearPersistedAuthStorage(): Promise<void> {
  await AsyncStorage.multiRemove([
    TOKEN_KEY,
    USER_KEY,
    AUTH_MODE_KEY,
    LEGACY_ACTIVE_HH_KEY,
  ]);
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isReady, useMockApi } = useAppConfig();
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const isSigningOutRef = useRef(false);

  const clearLocalSession = useCallback(async () => {
    setApiAuthToken(null);
    setUser(null);
    try {
      await clearPersistedAuthStorage();
    } catch {
      // Ignore storage cleanup errors
    }
  }, []);

  // Register global 401 handler so revoked/expired tokens cleanly sign out
  useEffect(() => {
    setUnauthorizedHandler(() => {
      if (isSigningOutRef.current) return;
      isSigningOutRef.current = true;
      clearLocalSession().finally(() => {
        isSigningOutRef.current = false;
      });
    });
    return () => setUnauthorizedHandler(null);
  }, [clearLocalSession]);

  // Restore & validate session on startup or when API mode (Mock vs Live) changes
  useEffect(() => {
    if (!isReady) return;
    let cancelled = false;
    const expectedMode = useMockApi ? 'mock' : 'live';

    (async () => {
      setIsLoading(true);
      try {
        const [storedToken, storedUserRaw, storedMode] = await Promise.all([
          AsyncStorage.getItem(TOKEN_KEY),
          AsyncStorage.getItem(USER_KEY),
          AsyncStorage.getItem(AUTH_MODE_KEY),
        ]);

        if (!storedToken || !storedUserRaw) {
          if (!cancelled) {
            setApiAuthToken(null);
            setUser(null);
          }
          return;
        }

        // Never reuse a mock token against the live FastAPI backend or vice versa
        const isMockToken = storedToken.startsWith('mock-');
        if (
          (storedMode && storedMode !== expectedMode) ||
          (!useMockApi && isMockToken) ||
          (useMockApi && !isMockToken)
        ) {
          await clearPersistedAuthStorage();
          if (!cancelled) {
            setApiAuthToken(null);
            setUser(null);
          }
          return;
        }

        // Attach token and validate against live profile endpoint
        setApiAuthToken(storedToken);
        const parsedUser = JSON.parse(storedUserRaw) as User;

        try {
          const freshProfile = await getApiService().getProfile();
          if (!cancelled) {
            setUser(freshProfile);
            await AsyncStorage.setItem(USER_KEY, JSON.stringify(freshProfile));
          }
        } catch (err) {
          // If token is invalid/revoked (401) or user not found (404), force clean logout
          const status = err instanceof ApiError ? err.status : 0;
          if (status === 401 || status === 403 || status === 404 || useMockApi) {
            await clearPersistedAuthStorage();
            if (!cancelled) {
              setApiAuthToken(null);
              setUser(null);
            }
          } else {
            // Transient offline network error: keep stored session until connectivity resumes
            if (!cancelled) {
              setUser(parsedUser);
            }
          }
        }
      } catch {
        await clearPersistedAuthStorage();
        if (!cancelled) {
          setApiAuthToken(null);
          setUser(null);
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [isReady, useMockApi]);

  const login = async (payload: LoginRequest) => {
    // Clear any prior user's token and legacy household selection before authenticating
    setApiAuthToken(null);
    await clearPersistedAuthStorage();

    const api = getApiService();
    const res = await api.login({
      email: payload.email.trim().toLowerCase(),
      password: payload.password,
    });

    const modeTag = useMockApi ? 'mock' : 'live';
    setApiAuthToken(res.tokens.access_token);
    await Promise.all([
      AsyncStorage.setItem(TOKEN_KEY, res.tokens.access_token),
      AsyncStorage.setItem(USER_KEY, JSON.stringify(res.user)),
      AsyncStorage.setItem(AUTH_MODE_KEY, modeTag),
    ]);
    // Set user LAST so HouseholdProvider refreshes with the new token already active
    setUser(res.user);
  };

  const register = async (payload: RegisterRequest) => {
    // Clear any prior user's token and legacy household selection before registering
    setApiAuthToken(null);
    await clearPersistedAuthStorage();

    const api = getApiService();
    const res = await api.register({
      full_name: payload.full_name.trim(),
      email: payload.email.trim().toLowerCase(),
      password: payload.password,
    });

    const modeTag = useMockApi ? 'mock' : 'live';
    setApiAuthToken(res.tokens.access_token);
    await Promise.all([
      AsyncStorage.setItem(TOKEN_KEY, res.tokens.access_token),
      AsyncStorage.setItem(USER_KEY, JSON.stringify(res.user)),
      AsyncStorage.setItem(AUTH_MODE_KEY, modeTag),
    ]);
    setUser(res.user);
  };

  const logout = async () => {
    isSigningOutRef.current = true;
    try {
      await getApiService().logout();
    } catch {
      // Proceed with complete local sign-out even if backend logout request fails
    } finally {
      await clearLocalSession();
      isSigningOutRef.current = false;
    }
  };

  const refreshProfile = async () => {
    const profile = await getApiService().getProfile();
    setUser(profile);
    await AsyncStorage.setItem(USER_KEY, JSON.stringify(profile));
  };

  const updateProfile = async (payload: { full_name?: string }) => {
    const updated = await getApiService().updateProfile(payload);
    setUser(updated);
    await AsyncStorage.setItem(USER_KEY, JSON.stringify(updated));
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        isAuthenticated: Boolean(user),
        login,
        register,
        logout,
        refreshProfile,
        updateProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
