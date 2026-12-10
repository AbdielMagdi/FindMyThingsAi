/**
 * Authentication Context.
 * Manages Supabase / FastAPI JWT session persistence, login, registration,
 * profile updates, and logout.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useContext, useEffect, useState } from 'react';
import { getApiService } from '../services';
import { setApiAuthToken } from '../services/api/client';
import { LoginRequest, RegisterRequest, User } from '../types/api';
import { useAppConfig } from './AppConfigContext';

const TOKEN_KEY = '@fmt_auth_token';
const USER_KEY = '@fmt_auth_user';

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

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isReady } = useAppConfig();
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    if (!isReady) return;
    (async () => {
      try {
        const [storedToken, storedUser] = await Promise.all([
          AsyncStorage.getItem(TOKEN_KEY),
          AsyncStorage.getItem(USER_KEY),
        ]);
        if (storedToken && storedUser) {
          setApiAuthToken(storedToken);
          setUser(JSON.parse(storedUser) as User);
        }
      } catch {
        setApiAuthToken(null);
        setUser(null);
      } finally {
        setIsLoading(false);
      }
    })();
  }, [isReady]);

  const login = async (payload: LoginRequest) => {
    const api = getApiService();
    const res = await api.login(payload);
    setApiAuthToken(res.tokens.access_token);
    setUser(res.user);
    await Promise.all([
      AsyncStorage.setItem(TOKEN_KEY, res.tokens.access_token),
      AsyncStorage.setItem(USER_KEY, JSON.stringify(res.user)),
    ]);
  };

  const register = async (payload: RegisterRequest) => {
    const api = getApiService();
    const res = await api.register(payload);
    setApiAuthToken(res.tokens.access_token);
    setUser(res.user);
    await Promise.all([
      AsyncStorage.setItem(TOKEN_KEY, res.tokens.access_token),
      AsyncStorage.setItem(USER_KEY, JSON.stringify(res.user)),
    ]);
  };

  const logout = async () => {
    try {
      await getApiService().logout();
    } catch {
      // Proceed with local sign-out even if network call fails
    } finally {
      setApiAuthToken(null);
      setUser(null);
      await AsyncStorage.multiRemove([TOKEN_KEY, USER_KEY]);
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
