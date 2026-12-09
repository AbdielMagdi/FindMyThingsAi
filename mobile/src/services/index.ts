/**
 * Service Registry for FindMyThings AI.
 * Clearly separates the Mock UI Development Service from the Real FastAPI Service.
 * Controlled explicitly by runtime configuration (AppConfigContext / .env).
 */
import { IApiService } from './api/interface';
import { realApiService } from './api/realApi';
import { mockApiService } from './mock/mockApi';

let useMockMode: boolean =
  (process.env.EXPO_PUBLIC_USE_MOCK_API ?? 'true').toLowerCase() !== 'false';

export function setUseMockApi(enabled: boolean): void {
  useMockMode = enabled;
}

export function isMockApiEnabled(): boolean {
  return useMockMode;
}

export function getApiService(): IApiService {
  return useMockMode ? mockApiService : realApiService;
}

export { realApiService, mockApiService };
export type { IApiService };
