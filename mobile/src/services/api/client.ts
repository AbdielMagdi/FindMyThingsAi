/**
 * Axios HTTP client configured for the FindMyThings AI FastAPI backend.
 * Handles dynamic base URLs, JWT Bearer tokens, multipart image/audio uploads,
 * automatic 401 session-expiry notification, and normalized error reporting.
 */
import axios, { AxiosError, AxiosInstance, InternalAxiosRequestConfig } from 'axios';
import { Platform } from 'react-native';

export class ApiError extends Error {
  public readonly status: number;
  public readonly detail: string;
  public readonly isNetworkError: boolean;

  constructor(message: string, status = 0, detail?: string, isNetworkError = false) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail ?? message;
    this.isNetworkError = isNetworkError;
  }
}

const DEFAULT_BASE_URL =
  process.env.EXPO_PUBLIC_API_BASE_URL ||
  (Platform.OS === 'android'
    ? 'http://10.0.2.2:8000/api/v1'
    : 'http://localhost:8000/api/v1');

const DEFAULT_TIMEOUT = Number(process.env.EXPO_PUBLIC_API_TIMEOUT_MS) || 30000;

let authToken: string | null = null;
let currentBaseUrl: string = DEFAULT_BASE_URL;
let unauthorizedHandler: (() => void) | null = null;

export function setApiAuthToken(token: string | null): void {
  authToken = token;
  if (!token && apiClient.defaults.headers.common) {
    delete apiClient.defaults.headers.common.Authorization;
  }
}

export function getApiAuthToken(): string | null {
  return authToken;
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function setApiBaseUrl(url: string): void {
  currentBaseUrl = url.replace(/\/+$/, '');
  apiClient.defaults.baseURL = currentBaseUrl;
}

export function getApiBaseUrl(): string {
  return currentBaseUrl;
}

export const apiClient: AxiosInstance = axios.create({
  baseURL: currentBaseUrl,
  timeout: DEFAULT_TIMEOUT,
  headers: {
    Accept: 'application/json',
  },
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  config.baseURL = currentBaseUrl;
  if (authToken) {
    config.headers.Authorization = `Bearer ${authToken}`;
  } else {
    delete config.headers.Authorization;
  }

  // On Web, let the browser automatically set `multipart/form-data; boundary=...`
  if (
    Platform.OS === 'web' &&
    typeof FormData !== 'undefined' &&
    config.data instanceof FormData
  ) {
    delete config.headers['Content-Type'];
  }

  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<{ detail?: string | Array<{ msg: string }> }>) => {
    if (!error.response) {
      return Promise.reject(
        new ApiError(
          `Unable to reach the FindMyThings backend at ${currentBaseUrl}. Check that FastAPI is running or enable Mock Mode in Settings.`,
          0,
          error.message,
          true
        )
      );
    }

    const status = error.response.status;
    const reqUrl = error.config?.url ?? '';
    const isAuthCredentialRoute =
      reqUrl.includes('/auth/login') ||
      reqUrl.includes('/auth/register') ||
      reqUrl.includes('/auth/logout');

    // Automatically clear stale/revoked sessions on 401 from protected routes
    if (status === 401 && !isAuthCredentialRoute && authToken && unauthorizedHandler) {
      unauthorizedHandler();
    }

    const rawDetail = error.response.data?.detail;
    let message = `Request failed (${status})`;

    if (typeof rawDetail === 'string') {
      message = rawDetail;
    } else if (Array.isArray(rawDetail) && rawDetail.length > 0) {
      message = rawDetail.map((e) => e.msg).join('; ');
    }

    return Promise.reject(new ApiError(message, status, message, false));
  }
);

/**
 * Helper to append a local file URI (image or audio) to FormData
 * compatible with iOS, Android, and Web.
 */
export async function appendFileToFormData(
  formData: FormData,
  fieldName: string,
  uri: string,
  defaultName: string,
  mimeType: string
): Promise<void> {
  if (Platform.OS === 'web') {
    const response = await fetch(uri);
    const blob = await response.blob();
    const webFormData = formData as unknown as {
      append: (name: string, value: Blob, fileName?: string) => void;
    };
    webFormData.append(fieldName, blob, defaultName);
  } else {
    const filePart = {
      uri,
      name: defaultName,
      type: mimeType,
    } as unknown as Blob;
    formData.append(fieldName, filePart);
  }
}
