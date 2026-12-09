/**
 * Shared FastAPI REST API Endpoint Paths (Contract with Backend Team)
 * Base URL defaults to: http://localhost:8000/api/v1
 */

export const API_ENDPOINTS = {
  // System
  HEALTH: '/health',

  // Authentication
  AUTH_REGISTER: '/auth/register',
  AUTH_LOGIN: '/auth/login',
  AUTH_LOGOUT: '/auth/logout',
  AUTH_PROFILE: '/auth/profile',

  // Households
  HOUSEHOLDS: '/households',
  HOUSEHOLD_DETAIL: (householdId: string) => `/households/${householdId}`,
  HOUSEHOLD_MEMBERS: (householdId: string) => `/households/${householdId}/members`,
  HOUSEHOLD_MEMBER_DETAIL: (householdId: string, memberId: string) =>
    `/households/${householdId}/members/${memberId}`,
  HOUSEHOLD_JOIN: '/households/join',

  // Locations (Hierarchical Storage)
  LOCATIONS: '/locations',
  LOCATIONS_HIERARCHY: '/locations/hierarchy',
  LOCATION_DETAIL: (locationId: string) => `/locations/${locationId}`,

  // Inventory Objects
  OBJECTS: '/objects',
  OBJECT_DETAIL: (objectId: string) => `/objects/${objectId}`,
  OBJECT_ARCHIVE: (objectId: string) => `/objects/${objectId}/archive`,
  OBJECT_VERIFY: (objectId: string) => `/objects/${objectId}/verify`,
  OBJECT_REPORT_MOVED: (objectId: string) => `/objects/${objectId}/report-moved`,

  // Dashboard Summary
  DASHBOARD: '/dashboard',

  // AI Endpoints (YOLO, CLIP, Sentence Transformers, FAISS, EasyOCR, STT)
  AI_UPLOAD_DETECT: '/ai/detect',
  AI_OCR_EXTRACT: '/ai/ocr',
  AI_IMAGE_EMBEDDING: '/ai/embeddings/image',
  AI_TEXT_EMBEDDING: '/ai/embeddings/text',
  AI_SEARCH_TEXT: '/ai/search/text',
  AI_SEARCH_IMAGE: '/ai/search/image',
  AI_SEARCH_VOICE: '/ai/search/voice',

  // Intelligence Endpoints (Freshness, History, Comparison, Recommendations)
  INTELLIGENCE_FRESHNESS: (objectId: string) => `/intelligence/freshness/${objectId}`,
  INTELLIGENCE_HISTORY: (objectId: string) => `/intelligence/history/${objectId}`,
  INTELLIGENCE_COMPARE: '/intelligence/compare',
  INTELLIGENCE_CONFIRM_CHANGES: '/intelligence/confirm-changes',
  INTELLIGENCE_RECOMMENDATIONS: (objectId: string) =>
    `/intelligence/recommendations/${objectId}`,
  INTELLIGENCE_HOUSEHOLD_RECOMMENDATIONS: '/intelligence/recommendations',
} as const;
