/**
 * Shared API Contracts for FindMyThings AI
 * Maps directly to the FastAPI Pydantic schemas and PostgreSQL tables.
 */

export type HouseholdRole = 'owner' | 'admin' | 'member' | 'viewer';

export type LocationType =
  | 'home'
  | 'room'
  | 'furniture'
  | 'shelf'
  | 'drawer'
  | 'box'
  | 'other';

export type FreshnessStatus =
  | 'recently_verified'
  | 'needs_verification'
  | 'possibly_moved'
  | 'outdated';

export type ObservationType =
  | 'registered'
  | 'confirmed'
  | 'redetected'
  | 'moved'
  | 'missing_in_scan'
  | 'manual_update';

export type SearchQueryType = 'text' | 'image' | 'voice' | 'ocr';

export interface User {
  id: string;
  email: string;
  full_name: string;
  avatar_url?: string | null;
  created_at: string;
  updated_at?: string;
}

export interface AuthTokens {
  access_token: string;
  refresh_token?: string;
  token_type: 'bearer';
  expires_in?: number;
}

export interface AuthResponse {
  user: User;
  tokens: AuthTokens;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  full_name: string;
}

export interface Household {
  id: string;
  name: string;
  description?: string | null;
  invite_code: string;
  created_by: string;
  member_count: number;
  object_count: number;
  created_at: string;
}

export interface HouseholdMember {
  id: string;
  household_id: string;
  user_id: string;
  role: HouseholdRole;
  user: User;
  joined_at: string;
}

export interface CreateHouseholdRequest {
  name: string;
  description?: string;
}

export interface InviteMemberRequest {
  email: string;
  role: HouseholdRole;
}

export interface Location {
  id: string;
  household_id: string;
  parent_id?: string | null;
  name: string;
  location_type: LocationType;
  description?: string | null;
  image_url?: string | null;
  object_count: number;
  full_path: string;
  children?: Location[];
  created_at: string;
  updated_at: string;
}

export interface CreateLocationRequest {
  household_id: string;
  parent_id?: string | null;
  name: string;
  location_type: LocationType;
  description?: string;
}

export interface UpdateLocationRequest {
  name?: string;
  parent_id?: string | null;
  location_type?: LocationType;
  description?: string;
}

/** Normalized bounding box coordinates in [0, 1] relative to image dimensions */
export interface BoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface ObjectImage {
  id: string;
  object_id: string;
  storage_path: string;
  image_url: string;
  thumbnail_url?: string | null;
  is_primary: boolean;
  bbox?: BoundingBox | null;
  source_type: 'camera' | 'gallery' | 'crop' | 'document';
  captured_at: string;
}

export interface FreshnessFactors {
  days_since_verification: number;
  newer_location_image_exists: boolean;
  redetected_in_latest_scan: boolean;
  reported_moved_by?: string | null;
}

export interface FreshnessReport {
  object_id: string;
  score: number; // 0 to 100
  status: FreshnessStatus;
  label: string;
  /** Important temporal honesty note: never claims guaranteed presence */
  disclaimer: string;
  factors: FreshnessFactors;
  last_verified_at: string;
}

export interface InventoryObject {
  id: string;
  household_id: string;
  location_id: string;
  location_path: string;
  name: string;
  category: string;
  description?: string | null;
  color?: string | null;
  brand?: string | null;
  tags: string[];
  quantity: number;
  is_archived: boolean;
  is_document: boolean;
  ocr_extracted_text?: string | null;
  ocr_redacted?: boolean;
  primary_image_url?: string | null;
  images: ObjectImage[];
  freshness: FreshnessReport;
  last_verified_at: string;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface RegisterObjectRequest {
  household_id: string;
  location_id: string;
  name: string;
  category: string;
  description?: string;
  color?: string;
  brand?: string;
  tags?: string[];
  quantity?: number;
  image_uri?: string | null;
  image_url?: string | null;
  bbox?: BoundingBox | null;
  is_document?: boolean;
  ocr_extracted_text?: string | null;
  store_ocr_text?: boolean;
  detection_confidence?: number;
}

export interface UpdateObjectRequest {
  name?: string;
  category?: string;
  location_id?: string;
  description?: string;
  color?: string;
  brand?: string;
  tags?: string[];
  quantity?: number;
  is_archived?: boolean;
}

export interface LocationObservation {
  id: string;
  object_id: string;
  location_id: string;
  location_path: string;
  observed_by_user_id: string;
  observed_by_name: string;
  observation_type: ObservationType;
  confidence?: number | null;
  note?: string | null;
  reference_image_url?: string | null;
  observed_at: string;
}

export interface SearchEvent {
  id: string;
  household_id: string;
  user_id: string;
  query_type: SearchQueryType;
  query_text?: string | null;
  result_count: number;
  top_object_id?: string | null;
  top_object_name?: string | null;
  created_at: string;
}

export interface ObjectAssociation {
  id: string;
  source_object_id: string;
  source_object_name?: string;
  related_object_id: string;
  related_object: InventoryObject;
  association_type: 'co_located' | 'co_searched' | 'both';
  strength_score: number; // 0 to 1
  co_location_count: number;
  co_search_count: number;
  /** Evidence-based reason derived from real inventory & search records */
  reason: string;
}

export interface OCRResult {
  extracted_text: string;
  redacted_sensitive_fields: string[];
  confidence: number;
  document_type: 'bill' | 'warranty' | 'label' | 'receipt' | 'other';
}

export interface DetectedObjectCandidate {
  detection_id: string;
  label: string;
  category: string;
  confidence: number; // 0 to 1
  bbox: BoundingBox;
  cropped_image_url?: string | null;
}

export interface DetectionResponse {
  image_id: string;
  uploaded_image_url: string;
  image_width: number;
  image_height: number;
  model_name: string;
  inference_time_ms: number;
  detections: DetectedObjectCandidate[];
  ocr_preview?: OCRResult | null;
}

export interface SearchResultItem {
  object: InventoryObject;
  relevance_score: number; // 0 to 1
  match_type: 'keyword' | 'semantic' | 'visual' | 'ocr' | 'hybrid';
  matched_snippet?: string | null;
}

export interface SearchResponse {
  query_type: SearchQueryType;
  query_text: string;
  transcribed_text?: string | null;
  total_results: number;
  search_event_id: string;
  results: SearchResultItem[];
  recommendations: ObjectAssociation[];
}

export interface ComparisonItem {
  temp_id: string;
  change_type: 'added' | 'missing' | 'possibly_moved' | 'unchanged';
  detected_label?: string | null;
  confidence?: number | null;
  bbox?: BoundingBox | null;
  existing_object?: InventoryObject | null;
  suggested_location_id?: string | null;
  suggested_location_path?: string | null;
  note: string;
}

export interface ComparisonReport {
  comparison_id: string;
  location_id: string;
  location_path: string;
  previous_image_url?: string | null;
  new_image_url: string;
  previous_scan_at?: string | null;
  compared_at: string;
  summary: {
    added_count: number;
    missing_count: number;
    moved_count: number;
    unchanged_count: number;
  };
  items: ComparisonItem[];
}

export interface ChangeConfirmationAction {
  temp_id: string;
  action:
    | 'confirm_add'
    | 'mark_possibly_moved'
    | 'confirm_moved'
    | 'keep_present'
    | 'archive'
    | 'ignore';
  object_id?: string;
  object_name?: string;
  category?: string;
  new_location_id?: string;
}

export interface ConfirmChangesRequest {
  comparison_id: string;
  location_id: string;
  actions: ChangeConfirmationAction[];
}

export interface ConfirmChangesResponse {
  updated_count: number;
  added_count: number;
  history_entries_created: number;
  message: string;
}

export interface DashboardStats {
  active_household_name: string;
  total_objects: number;
  total_locations: number;
  items_needing_verification: number;
  recent_objects: InventoryObject[];
  recent_searches: SearchEvent[];
  verification_queue: InventoryObject[];
}

export interface HealthCheckResponse {
  status: 'ok' | 'degraded' | 'unavailable';
  version?: string;
  models_loaded?: {
    yolo: boolean;
    clip: boolean;
    sentence_transformers: boolean;
    faiss: boolean;
    easyocr: boolean;
    stt: boolean;
  };
  message?: string;
}

export const OBJECT_CATEGORIES = [
  'Electronics',
  'Chargers & Cables',
  'Stationery',
  'Tools',
  'Documents & Bills',
  'Accessories',
  'Kitchen & Dining',
  'Clothing',
  'Health & Personal Care',
  'Audio & Media',
  'Other',
] as const;
