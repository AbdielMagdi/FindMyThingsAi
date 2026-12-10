import {
  getApiService,
  isMockApiEnabled,
  mockApiService,
  realApiService,
  setUseMockApi,
} from '../src/services';
import { API_ENDPOINTS } from '../src/services/api/endpoints';

describe('Shared FastAPI API Contracts & Service Separation', () => {
  afterEach(() => {
    setUseMockApi(true);
  });

  test('switches cleanly between isolated realApiService and mockApiService', () => {
    setUseMockApi(true);
    expect(isMockApiEnabled()).toBe(true);
    expect(getApiService().mode).toBe('mock');
    expect(getApiService()).toBe(mockApiService);

    setUseMockApi(false);
    expect(isMockApiEnabled()).toBe(false);
    expect(getApiService().mode).toBe('real');
    expect(getApiService()).toBe(realApiService);
  });

  test('realApiService and mockApiService expose identical contract methods', () => {
    const realKeys = Object.keys(realApiService).sort();
    const mockKeys = Object.keys(mockApiService).sort();
    expect(realKeys).toEqual(mockKeys);
  });

  test('defines all required FastAPI REST endpoints', () => {
    expect(API_ENDPOINTS.AUTH_LOGIN).toBe('/auth/login');
    expect(API_ENDPOINTS.AUTH_REGISTER).toBe('/auth/register');
    expect(API_ENDPOINTS.LOCATIONS_HIERARCHY).toBe('/locations/hierarchy');
    expect(API_ENDPOINTS.OBJECTS).toBe('/objects');
    expect(API_ENDPOINTS.AI_UPLOAD_DETECT).toBe('/ai/detect');
    expect(API_ENDPOINTS.AI_SEARCH_TEXT).toBe('/ai/search/text');
    expect(API_ENDPOINTS.AI_SEARCH_IMAGE).toBe('/ai/search/image');
    expect(API_ENDPOINTS.AI_SEARCH_VOICE).toBe('/ai/search/voice');
    expect(API_ENDPOINTS.INTELLIGENCE_COMPARE).toBe('/intelligence/compare');
    expect(API_ENDPOINTS.INTELLIGENCE_CONFIRM_CHANGES).toBe('/intelligence/confirm-changes');
    expect(API_ENDPOINTS.INTELLIGENCE_FRESHNESS('obj-1')).toBe('/intelligence/freshness/obj-1');
    expect(API_ENDPOINTS.INTELLIGENCE_HISTORY('obj-1')).toBe('/intelligence/history/obj-1');
    expect(API_ENDPOINTS.INTELLIGENCE_RECOMMENDATIONS('obj-1')).toBe(
      '/intelligence/recommendations/obj-1'
    );
  });
});
