/**
 * Unified API Service Interface.
 * Both `realApi` (FastAPI backend) and `mockApi` (standalone UI dev)
 * strictly implement this contract so switching requires zero UI changes.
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

export interface ObjectQueryFilters {
  household_id: string;
  location_id?: string;
  category?: string;
  freshness_status?: string;
  include_archived?: boolean;
  documents_only?: boolean;
  search?: string;
}

export interface IApiService {
  readonly mode: 'real' | 'mock';

  // Health
  checkHealth(): Promise<HealthCheckResponse>;

  // Auth
  login(payload: LoginRequest): Promise<AuthResponse>;
  register(payload: RegisterRequest): Promise<AuthResponse>;
  logout(): Promise<void>;
  getProfile(): Promise<User>;
  updateProfile(payload: { full_name?: string; avatar_url?: string }): Promise<User>;

  // Households
  getHouseholds(): Promise<Household[]>;
  createHousehold(payload: CreateHouseholdRequest): Promise<Household>;
  getHouseholdMembers(householdId: string): Promise<HouseholdMember[]>;
  inviteHouseholdMember(
    householdId: string,
    payload: InviteMemberRequest
  ): Promise<HouseholdMember>;
  updateMemberRole(
    householdId: string,
    memberId: string,
    role: HouseholdRole
  ): Promise<HouseholdMember>;
  removeHouseholdMember(householdId: string, memberId: string): Promise<void>;
  joinHouseholdByCode(inviteCode: string): Promise<Household>;

  // Dashboard
  getDashboard(householdId: string): Promise<DashboardStats>;

  // Locations
  getLocationHierarchy(householdId: string): Promise<Location[]>;
  createLocation(payload: CreateLocationRequest): Promise<Location>;
  updateLocation(locationId: string, payload: UpdateLocationRequest): Promise<Location>;
  deleteLocation(locationId: string): Promise<void>;

  // Inventory Objects
  getObjects(filters: ObjectQueryFilters): Promise<InventoryObject[]>;
  getObjectDetails(objectId: string): Promise<InventoryObject>;
  registerObject(payload: RegisterObjectRequest): Promise<InventoryObject>;
  registerObjectsBatch(payloads: RegisterObjectRequest[]): Promise<InventoryObject[]>;
  updateObject(objectId: string, payload: UpdateObjectRequest): Promise<InventoryObject>;
  archiveObject(objectId: string): Promise<void>;
  verifyObjectLocation(
    objectId: string,
    note?: string,
    newLocationId?: string
  ): Promise<InventoryObject>;
  reportObjectMoved(
    objectId: string,
    note?: string,
    newLocationId?: string
  ): Promise<InventoryObject>;

  // AI Vision, OCR & Multimodal Search
  detectObjectsInImage(
    imageUri: string,
    options?: { household_id?: string; run_ocr?: boolean; redact_sensitive?: boolean }
  ): Promise<DetectionResponse>;
  extractOcrFromImage(
    imageUri: string,
    options?: { redact_sensitive?: boolean }
  ): Promise<OCRResult>;
  searchByText(
    householdId: string,
    query: string,
    options?: { documents_only?: boolean }
  ): Promise<SearchResponse>;
  searchByImage(householdId: string, imageUri: string): Promise<SearchResponse>;
  searchByVoice(
    householdId: string,
    payload: { audioUri?: string; fallbackTranscript?: string }
  ): Promise<SearchResponse>;

  // Intelligence (Freshness, History, Comparison, Recommendations)
  getFreshnessReport(objectId: string): Promise<FreshnessReport>;
  getLocationHistory(objectId: string): Promise<LocationObservation[]>;
  compareStorageImage(
    householdId: string,
    locationId: string,
    imageUri: string
  ): Promise<ComparisonReport>;
  confirmInventoryChanges(
    payload: ConfirmChangesRequest
  ): Promise<ConfirmChangesResponse>;
  getRecommendationsForObject(objectId: string): Promise<ObjectAssociation[]>;
  getHouseholdRecommendations(householdId: string): Promise<ObjectAssociation[]>;
}
