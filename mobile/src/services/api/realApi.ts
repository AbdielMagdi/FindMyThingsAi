/**
 * REAL FastAPI Backend API Service.
 * Strictly follows the shared REST API contracts defined for FindMyThings AI.
 * Never fabricates fake AI results if the backend is unavailable — errors
 * propagate clearly to the UI.
 */
import {
  AuthResponse,
  ComparisonReport,
  ConfirmChangesRequest,
  ConfirmChangesResponse,
  CreateHouseholdRequest,
  CreateLocationRequest,
  DashboardStats,
  DetectionResponse,
  FreshnessReport,
  HealthCheckResponse,
  Household,
  HouseholdMember,
  HouseholdRole,
  InventoryObject,
  InviteMemberRequest,
  Location,
  LocationObservation,
  LoginRequest,
  ObjectAssociation,
  OCRResult,
  RegisterObjectRequest,
  RegisterRequest,
  SearchResponse,
  UpdateLocationRequest,
  UpdateObjectRequest,
  User,
} from '../../types/api';
import { apiClient, appendFileToFormData, setApiAuthToken } from './client';
import { API_ENDPOINTS } from './endpoints';
import { IApiService, ObjectQueryFilters } from './interface';

export const realApiService: IApiService = {
  mode: 'real',

  async checkHealth(): Promise<HealthCheckResponse> {
    const { data } = await apiClient.get<HealthCheckResponse>(API_ENDPOINTS.HEALTH);
    return data;
  },

  // --- Authentication ---
  async login(payload: LoginRequest): Promise<AuthResponse> {
    const { data } = await apiClient.post<AuthResponse>(API_ENDPOINTS.AUTH_LOGIN, payload);
    setApiAuthToken(data.tokens.access_token);
    return data;
  },

  async register(payload: RegisterRequest): Promise<AuthResponse> {
    const { data } = await apiClient.post<AuthResponse>(API_ENDPOINTS.AUTH_REGISTER, payload);
    setApiAuthToken(data.tokens.access_token);
    return data;
  },

  async logout(): Promise<void> {
    try {
      await apiClient.post(API_ENDPOINTS.AUTH_LOGOUT);
    } finally {
      setApiAuthToken(null);
    }
  },

  async getProfile(): Promise<User> {
    const { data } = await apiClient.get<User>(API_ENDPOINTS.AUTH_PROFILE);
    return data;
  },

  async updateProfile(payload: { full_name?: string; avatar_url?: string }): Promise<User> {
    const { data } = await apiClient.patch<User>(API_ENDPOINTS.AUTH_PROFILE, payload);
    return data;
  },

  // --- Households ---
  async getHouseholds(): Promise<Household[]> {
    const { data } = await apiClient.get<Household[]>(API_ENDPOINTS.HOUSEHOLDS);
    return data;
  },

  async createHousehold(payload: CreateHouseholdRequest): Promise<Household> {
    const { data } = await apiClient.post<Household>(API_ENDPOINTS.HOUSEHOLDS, payload);
    return data;
  },

  async getHouseholdMembers(householdId: string): Promise<HouseholdMember[]> {
    const { data } = await apiClient.get<HouseholdMember[]>(
      API_ENDPOINTS.HOUSEHOLD_MEMBERS(householdId)
    );
    return data;
  },

  async inviteHouseholdMember(
    householdId: string,
    payload: InviteMemberRequest
  ): Promise<HouseholdMember> {
    const { data } = await apiClient.post<HouseholdMember>(
      API_ENDPOINTS.HOUSEHOLD_MEMBERS(householdId),
      payload
    );
    return data;
  },

  async updateMemberRole(
    householdId: string,
    memberId: string,
    role: HouseholdRole
  ): Promise<HouseholdMember> {
    const { data } = await apiClient.patch<HouseholdMember>(
      API_ENDPOINTS.HOUSEHOLD_MEMBER_DETAIL(householdId, memberId),
      { role }
    );
    return data;
  },

  async removeHouseholdMember(householdId: string, memberId: string): Promise<void> {
    await apiClient.delete(API_ENDPOINTS.HOUSEHOLD_MEMBER_DETAIL(householdId, memberId));
  },

  async joinHouseholdByCode(inviteCode: string): Promise<Household> {
    const { data } = await apiClient.post<Household>(API_ENDPOINTS.HOUSEHOLD_JOIN, {
      invite_code: inviteCode,
    });
    return data;
  },

  // --- Dashboard ---
  async getDashboard(householdId: string): Promise<DashboardStats> {
    const { data } = await apiClient.get<DashboardStats>(API_ENDPOINTS.DASHBOARD, {
      params: { household_id: householdId },
    });
    return data;
  },

  // --- Hierarchical Locations ---
  async getLocationHierarchy(householdId: string): Promise<Location[]> {
    const { data } = await apiClient.get<Location[]>(API_ENDPOINTS.LOCATIONS_HIERARCHY, {
      params: { household_id: householdId },
    });
    return data;
  },

  async createLocation(payload: CreateLocationRequest): Promise<Location> {
    const { data } = await apiClient.post<Location>(API_ENDPOINTS.LOCATIONS, payload);
    return data;
  },

  async updateLocation(
    locationId: string,
    payload: UpdateLocationRequest
  ): Promise<Location> {
    const { data } = await apiClient.put<Location>(
      API_ENDPOINTS.LOCATION_DETAIL(locationId),
      payload
    );
    return data;
  },

  async deleteLocation(locationId: string): Promise<void> {
    await apiClient.delete(API_ENDPOINTS.LOCATION_DETAIL(locationId));
  },

  // --- Inventory Objects ---
  async getObjects(filters: ObjectQueryFilters): Promise<InventoryObject[]> {
    const { data } = await apiClient.get<InventoryObject[]>(API_ENDPOINTS.OBJECTS, {
      params: filters,
    });
    return data;
  },

  async getObjectDetails(objectId: string): Promise<InventoryObject> {
    const { data } = await apiClient.get<InventoryObject>(
      API_ENDPOINTS.OBJECT_DETAIL(objectId)
    );
    return data;
  },

  async registerObject(payload: RegisterObjectRequest): Promise<InventoryObject> {
    if (payload.image_uri && !payload.image_url) {
      const formData = new FormData();
      await appendFileToFormData(
        formData,
        'image',
        payload.image_uri,
        `object_${Date.now()}.jpg`,
        'image/jpeg'
      );
      formData.append('metadata', JSON.stringify(payload));
      const { data } = await apiClient.post<InventoryObject>(
        API_ENDPOINTS.OBJECTS,
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } }
      );
      return data;
    }

    const { data } = await apiClient.post<InventoryObject>(API_ENDPOINTS.OBJECTS, payload);
    return data;
  },

  async registerObjectsBatch(
    payloads: RegisterObjectRequest[]
  ): Promise<InventoryObject[]> {
    const results: InventoryObject[] = [];
    for (const item of payloads) {
      results.push(await this.registerObject(item));
    }
    return results;
  },

  async updateObject(
    objectId: string,
    payload: UpdateObjectRequest
  ): Promise<InventoryObject> {
    const { data } = await apiClient.put<InventoryObject>(
      API_ENDPOINTS.OBJECT_DETAIL(objectId),
      payload
    );
    return data;
  },

  async archiveObject(objectId: string): Promise<void> {
    await apiClient.post(API_ENDPOINTS.OBJECT_ARCHIVE(objectId));
  },

  async verifyObjectLocation(
    objectId: string,
    note?: string,
    newLocationId?: string
  ): Promise<InventoryObject> {
    const { data } = await apiClient.post<InventoryObject>(
      API_ENDPOINTS.OBJECT_VERIFY(objectId),
      { note, location_id: newLocationId }
    );
    return data;
  },

  async reportObjectMoved(
    objectId: string,
    note?: string,
    newLocationId?: string
  ): Promise<InventoryObject> {
    const { data } = await apiClient.post<InventoryObject>(
      API_ENDPOINTS.OBJECT_REPORT_MOVED(objectId),
      { note, new_location_id: newLocationId }
    );
    return data;
  },

  // --- AI Vision, OCR & Multimodal Search ---
  async detectObjectsInImage(
    imageUri: string,
    options?: { household_id?: string; run_ocr?: boolean; redact_sensitive?: boolean }
  ): Promise<DetectionResponse> {
    const formData = new FormData();
    await appendFileToFormData(
      formData,
      'file',
      imageUri,
      `scan_${Date.now()}.jpg`,
      'image/jpeg'
    );
    if (options?.household_id) formData.append('household_id', options.household_id);
    if (options?.run_ocr) formData.append('run_ocr', 'true');
    if (options?.redact_sensitive !== undefined) {
      formData.append('redact_sensitive', String(options.redact_sensitive));
    }

    const { data } = await apiClient.post<DetectionResponse>(
      API_ENDPOINTS.AI_UPLOAD_DETECT,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return data;
  },

  async extractOcrFromImage(
    imageUri: string,
    options?: { redact_sensitive?: boolean }
  ): Promise<OCRResult> {
    const formData = new FormData();
    await appendFileToFormData(
      formData,
      'file',
      imageUri,
      `doc_${Date.now()}.jpg`,
      'image/jpeg'
    );
    formData.append('redact_sensitive', String(options?.redact_sensitive ?? true));

    const { data } = await apiClient.post<OCRResult>(
      API_ENDPOINTS.AI_OCR_EXTRACT,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return data;
  },

  async searchByText(
    householdId: string,
    query: string,
    options?: { documents_only?: boolean }
  ): Promise<SearchResponse> {
    const { data } = await apiClient.post<SearchResponse>(API_ENDPOINTS.AI_SEARCH_TEXT, {
      household_id: householdId,
      query,
      documents_only: options?.documents_only ?? false,
    });
    return data;
  },

  async searchByImage(householdId: string, imageUri: string): Promise<SearchResponse> {
    const formData = new FormData();
    await appendFileToFormData(
      formData,
      'file',
      imageUri,
      `ref_${Date.now()}.jpg`,
      'image/jpeg'
    );
    formData.append('household_id', householdId);

    const { data } = await apiClient.post<SearchResponse>(
      API_ENDPOINTS.AI_SEARCH_IMAGE,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return data;
  },

  async searchByVoice(
    householdId: string,
    payload: { audioUri?: string; fallbackTranscript?: string }
  ): Promise<SearchResponse> {
    const formData = new FormData();
    formData.append('household_id', householdId);
    if (payload.audioUri) {
      await appendFileToFormData(
        formData,
        'audio',
        payload.audioUri,
        `voice_${Date.now()}.m4a`,
        'audio/m4a'
      );
    }
    if (payload.fallbackTranscript) {
      formData.append('transcript', payload.fallbackTranscript);
    }

    const { data } = await apiClient.post<SearchResponse>(
      API_ENDPOINTS.AI_SEARCH_VOICE,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return data;
  },

  // --- Intelligence ---
  async getFreshnessReport(objectId: string): Promise<FreshnessReport> {
    const { data } = await apiClient.get<FreshnessReport>(
      API_ENDPOINTS.INTELLIGENCE_FRESHNESS(objectId)
    );
    return data;
  },

  async getLocationHistory(objectId: string): Promise<LocationObservation[]> {
    const { data } = await apiClient.get<LocationObservation[]>(
      API_ENDPOINTS.INTELLIGENCE_HISTORY(objectId)
    );
    return data;
  },

  async compareStorageImage(
    householdId: string,
    locationId: string,
    imageUri: string
  ): Promise<ComparisonReport> {
    const formData = new FormData();
    await appendFileToFormData(
      formData,
      'file',
      imageUri,
      `compare_${Date.now()}.jpg`,
      'image/jpeg'
    );
    formData.append('household_id', householdId);
    formData.append('location_id', locationId);

    const { data } = await apiClient.post<ComparisonReport>(
      API_ENDPOINTS.INTELLIGENCE_COMPARE,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return data;
  },

  async confirmInventoryChanges(
    payload: ConfirmChangesRequest
  ): Promise<ConfirmChangesResponse> {
    const { data } = await apiClient.post<ConfirmChangesResponse>(
      API_ENDPOINTS.INTELLIGENCE_CONFIRM_CHANGES,
      payload
    );
    return data;
  },

  async getRecommendationsForObject(objectId: string): Promise<ObjectAssociation[]> {
    const { data } = await apiClient.get<ObjectAssociation[]>(
      API_ENDPOINTS.INTELLIGENCE_RECOMMENDATIONS(objectId)
    );
    return data;
  },

  async getHouseholdRecommendations(householdId: string): Promise<ObjectAssociation[]> {
    const { data } = await apiClient.get<ObjectAssociation[]>(
      API_ENDPOINTS.INTELLIGENCE_HOUSEHOLD_RECOMMENDATIONS,
      { params: { household_id: householdId } }
    );
    return data;
  },
};
