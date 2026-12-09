/**
 * Application Configuration Context.
 * Manages Live FastAPI Backend URL, Mock API toggle, OCR privacy preferences,
 * and onboarding state, persisted via AsyncStorage.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useContext, useEffect, useState } from 'react';
import { getApiBaseUrl, setApiBaseUrl } from '../services/api/client';
import { isMockApiEnabled, setUseMockApi } from '../services';

const KEYS = {
  API_BASE_URL: '@fmt_api_base_url',
  USE_MOCK_API: '@fmt_use_mock_api',
  OCR_REDACT_SENSITIVE: '@fmt_ocr_redact_sensitive',
  HAS_SEEN_ONBOARDING: '@fmt_has_seen_onboarding',
  FRESHNESS_ALERT_DAYS: '@fmt_freshness_alert_days',
};

interface AppConfigContextValue {
  isReady: boolean;
  apiBaseUrl: string;
  useMockApi: boolean;
  ocrRedactSensitive: boolean;
  freshnessAlertDays: number;
  hasSeenOnboarding: boolean;
  updateApiBaseUrl: (url: string) => Promise<void>;
  toggleMockApi: (enabled: boolean) => Promise<void>;
  setOcrRedactSensitive: (enabled: boolean) => Promise<void>;
  setFreshnessAlertDays: (days: number) => Promise<void>;
  completeOnboarding: () => Promise<void>;
  resetOnboarding: () => Promise<void>;
}

const AppConfigContext = createContext<AppConfigContextValue | undefined>(undefined);

export const AppConfigProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [isReady, setIsReady] = useState(false);
  const [apiBaseUrl, setBaseUrlState] = useState(getApiBaseUrl());
  const [useMockApi, setUseMockState] = useState(isMockApiEnabled());
  const [ocrRedactSensitive, setOcrRedactState] = useState(true);
  const [freshnessAlertDays, setFreshnessDaysState] = useState(14);
  const [hasSeenOnboarding, setHasSeenOnboarding] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const [storedUrl, storedMock, storedRedact, storedOnb, storedDays] =
          await Promise.all([
            AsyncStorage.getItem(KEYS.API_BASE_URL),
            AsyncStorage.getItem(KEYS.USE_MOCK_API),
            AsyncStorage.getItem(KEYS.OCR_REDACT_SENSITIVE),
            AsyncStorage.getItem(KEYS.HAS_SEEN_ONBOARDING),
            AsyncStorage.getItem(KEYS.FRESHNESS_ALERT_DAYS),
          ]);

        if (storedUrl) {
          setApiBaseUrl(storedUrl);
          setBaseUrlState(storedUrl);
        }
        if (storedMock !== null) {
          const mockBool = storedMock === 'true';
          setUseMockApi(mockBool);
          setUseMockState(mockBool);
        }
        if (storedRedact !== null) {
          setOcrRedactState(storedRedact !== 'false');
        }
        if (storedOnb === 'true') {
          setHasSeenOnboarding(true);
        }
        if (storedDays) {
          const parsed = Number(storedDays);
          if (!Number.isNaN(parsed) && parsed > 0) setFreshnessDaysState(parsed);
        }
      } catch {
        // Fallback safely to defaults if storage is unavailable
      } finally {
        setIsReady(true);
      }
    })();
  }, []);

  const updateApiBaseUrl = async (url: string) => {
    const clean = url.trim().replace(/\/+$/, '');
    setApiBaseUrl(clean);
    setBaseUrlState(clean);
    await AsyncStorage.setItem(KEYS.API_BASE_URL, clean);
  };

  const toggleMockApi = async (enabled: boolean) => {
    setUseMockApi(enabled);
    setUseMockState(enabled);
    await AsyncStorage.setItem(KEYS.USE_MOCK_API, String(enabled));
  };

  const setOcrRedactSensitive = async (enabled: boolean) => {
    setOcrRedactState(enabled);
    await AsyncStorage.setItem(KEYS.OCR_REDACT_SENSITIVE, String(enabled));
  };

  const setFreshnessAlertDays = async (days: number) => {
    setFreshnessDaysState(days);
    await AsyncStorage.setItem(KEYS.FRESHNESS_ALERT_DAYS, String(days));
  };

  const completeOnboarding = async () => {
    setHasSeenOnboarding(true);
    await AsyncStorage.setItem(KEYS.HAS_SEEN_ONBOARDING, 'true');
  };

  const resetOnboarding = async () => {
    setHasSeenOnboarding(false);
    await AsyncStorage.setItem(KEYS.HAS_SEEN_ONBOARDING, 'false');
  };

  return (
    <AppConfigContext.Provider
      value={{
        isReady,
        apiBaseUrl,
        useMockApi,
        ocrRedactSensitive,
        freshnessAlertDays,
        hasSeenOnboarding,
        updateApiBaseUrl,
        toggleMockApi,
        setOcrRedactSensitive,
        setFreshnessAlertDays,
        completeOnboarding,
        resetOnboarding,
      }}
    >
      {children}
    </AppConfigContext.Provider>
  );
};

export function useAppConfig(): AppConfigContextValue {
  const ctx = useContext(AppConfigContext);
  if (!ctx) throw new Error('useAppConfig must be used inside AppConfigProvider');
  return ctx;
}
