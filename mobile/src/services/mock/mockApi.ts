/**
 * Stateful Mock API Service for UI Development Mode.
 * Strictly separated from `realApiService` (FastAPI).
 * Implements every method in `IApiService` so all forms, buttons, workflows,
 * detection review, search, freshness, history, comparison, and recommendations
 * work end-to-end before or alongside connecting the FastAPI backend.
 */
import {
  AuthResponse,
  ComparisonItem,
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
  SearchResultItem,
  UpdateLocationRequest,
  UpdateObjectRequest,
  User,
} from '../../types/api';
import { buildLocationTree } from '../../utils/formatters';
import { computeFreshnessReport } from '../../utils/freshness';
import { redactSensitiveOcrText } from '../../utils/validation';
import { IApiService, ObjectQueryFilters } from '../api/interface';
import {
  INITIAL_CO_SEARCH_PAIRS,
  INITIAL_HOUSEHOLDS,
  INITIAL_LOCATIONS,
  INITIAL_MEMBERS,
  INITIAL_OBJECTS,
  INITIAL_OBSERVATIONS,
  INITIAL_SEARCH_EVENTS,
  MOCK_USERS,
} from './mockData';

const delay = (ms = 260) => new Promise((res) => setTimeout(res, ms));

interface MockCredential {
  user: User;
  password: string;
}

let currentUser: User | null = { ...MOCK_USERS[0] };
let mockCredentials: MockCredential[] = MOCK_USERS.map((u) => ({
  user: { ...u },
  password: 'password123',
}));
let households: Household[] = INITIAL_HOUSEHOLDS.map((h) => ({ ...h }));
let members: HouseholdMember[] = INITIAL_MEMBERS.map((m) => ({ ...m }));
let locations: Location[] = INITIAL_LOCATIONS.map((l) => ({ ...l }));
let objects: InventoryObject[] = INITIAL_OBJECTS.map((o) => ({ ...o }));
let observations: LocationObservation[] = INITIAL_OBSERVATIONS.map((obs) => ({ ...obs }));
let searchEvents = INITIAL_SEARCH_EVENTS.map((se) => ({ ...se }));
let coSearchPairs = INITIAL_CO_SEARCH_PAIRS.map((p) => ({ ...p }));
const pendingComparisons = new Map<string, ComparisonReport>();

function requireMockUser(): User {
  if (!currentUser) {
    throw new Error('Not authenticated. Please sign in.');
  }
  return currentUser;
}

function assertHouseholdAccess(householdId: string): void {
  const activeUser = requireMockUser();
  const isMember = members.some(
    (m) => m.household_id === householdId && m.user_id === activeUser.id
  );
  if (!isMember) {
    throw new Error('You do not have access to this household.');
  }
}

/** Allows unit tests to reset mock state deterministically */
export function resetMockState(): void {
  currentUser = { ...MOCK_USERS[0] };
  mockCredentials = MOCK_USERS.map((u) => ({
    user: { ...u },
    password: 'password123',
  }));
  households = INITIAL_HOUSEHOLDS.map((h) => ({ ...h }));
  members = INITIAL_MEMBERS.map((m) => ({ ...m }));
  locations = INITIAL_LOCATIONS.map((l) => ({ ...l }));
  objects = INITIAL_OBJECTS.map((o) => ({ ...o }));
  observations = INITIAL_OBSERVATIONS.map((obs) => ({ ...obs }));
  searchEvents = INITIAL_SEARCH_EVENTS.map((se) => ({ ...se }));
  coSearchPairs = INITIAL_CO_SEARCH_PAIRS.map((p) => ({ ...p }));
  pendingComparisons.clear();
}

function getLocationPath(locationId: string): string {
  const loc = locations.find((l) => l.id === locationId);
  return loc?.full_path ?? 'Home';
}

function recomputeLocationCounts(householdId: string): void {
  for (const loc of locations) {
    if (loc.household_id === householdId) {
      loc.object_count = objects.filter(
        (o) => !o.is_archived && o.location_id === loc.id
      ).length;
    }
  }
  const hh = households.find((h) => h.id === householdId);
  if (hh) {
    hh.object_count = objects.filter(
      (o) => !o.is_archived && o.household_id === householdId
    ).length;
    hh.member_count = members.filter((m) => m.household_id === householdId).length;
  }
}

function buildRecommendationsForObject(sourceId: string): ObjectAssociation[] {
  const source = objects.find((o) => o.id === sourceId && !o.is_archived);
  if (!source) return [];

  const candidates = objects.filter(
    (o) =>
      o.id !== source.id &&
      !o.is_archived &&
      o.household_id === source.household_id
  );

  const associations: ObjectAssociation[] = [];

  for (const candidate of candidates) {
    const coLocated = candidate.location_id === source.location_id ? 1 : 0;
    const pair = coSearchPairs.find(
      (p) =>
        (p.a === source.id && p.b === candidate.id) ||
        (p.b === source.id && p.a === candidate.id)
    );
    const coSearchCount = pair?.co_search_count ?? 0;

    // Never generate arbitrary recommendations without supporting inventory/search data
    if (coLocated === 0 && coSearchCount === 0) continue;

    const strength = Math.min(
      0.99,
      Number((coLocated * 0.45 + Math.min(coSearchCount, 6) * 0.09).toFixed(2))
    );

    const associationType =
      coLocated > 0 && coSearchCount > 0
        ? 'both'
        : coLocated > 0
          ? 'co_located'
          : 'co_searched';

    const reasons: string[] = [];
    if (coLocated > 0) {
      reasons.push(`Stored together in ${source.location_path.split(' > ').slice(-2).join(' > ')}`);
    }
    if (coSearchCount > 0) {
      reasons.push(`Searched together ${coSearchCount} time${coSearchCount > 1 ? 's' : ''}`);
    }

    associations.push({
      id: `assoc-${source.id}-${candidate.id}`,
      source_object_id: source.id,
      source_object_name: source.name,
      related_object_id: candidate.id,
      related_object: candidate,
      association_type: associationType,
      strength_score: strength,
      co_location_count: coLocated,
      co_search_count: coSearchCount,
      reason: reasons.join(' · '),
    });
  }

  return associations.sort((a, b) => b.strength_score - a.strength_score).slice(0, 6);
}

/** Semantic + keyword scoring for natural language mock search queries */
const SYNONYM_MAP: Record<string, string[]> = {
  charger: ['power', 'adapter', 'cable', 'usb-c', 'brick', 'charging'],
  laptop: ['macbook', 'computer', 'notebook', 'pc'],
  headphones: ['earphones', 'headset', 'audio', 'sony', 'music'],
  screwdriver: ['tool', 'repair', 'phillips', 'screw'],
  calculator: ['casio', 'math', 'scientific', 'exam'],
  warranty: ['bill', 'receipt', 'invoice', 'document', 'certificate'],
  mouse: ['pointer', 'logitech', 'bluetooth'],
  bag: ['sleeve', 'backpack', 'case'],
};

function scoreTextMatch(obj: InventoryObject, query: string): {
  score: number;
  matchType: SearchResultItem['match_type'];
  snippet?: string;
} {
  const stopWords = new Set([
    'where',
    'is',
    'my',
    'the',
    'did',
    'i',
    'keep',
    'put',
    'find',
    'show',
    'me',
    'a',
    'an',
    'for',
    'in',
    'on',
  ]);
  const tokens = query
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, ' ')
    .split(/\s+/)
    .filter((t) => t.length > 1 && !stopWords.has(t));

  if (tokens.length === 0) return { score: 0, matchType: 'keyword' };

  const searchable = [
    obj.name,
    obj.category,
    obj.description ?? '',
    obj.color ?? '',
    obj.brand ?? '',
    obj.location_path,
    ...obj.tags,
  ]
    .join(' ')
    .toLowerCase();

  const ocrLower = (obj.ocr_extracted_text ?? '').toLowerCase();

  let directHits = 0;
  let semanticHits = 0;
  let ocrHits = 0;

  for (const token of tokens) {
    if (searchable.includes(token)) {
      directHits += 1;
    } else if (ocrLower.includes(token)) {
      ocrHits += 1;
    } else {
      const synonyms = SYNONYM_MAP[token] ?? [];
      if (synonyms.some((syn) => searchable.includes(syn) || ocrLower.includes(syn))) {
        semanticHits += 1;
      }
    }
  }

  const totalHits = directHits + semanticHits * 0.8 + ocrHits * 0.9;
  if (totalHits === 0) return { score: 0, matchType: 'keyword' };

  const score = Math.min(0.99, Number((0.45 + (totalHits / tokens.length) * 0.52).toFixed(2)));

  if (ocrHits > 0 && directHits === 0) {
    return {
      score,
      matchType: 'ocr',
      snippet: obj.ocr_extracted_text?.slice(0, 120),
    };
  }
  if (directHits > 0 && semanticHits > 0) {
    return { score, matchType: 'hybrid', snippet: obj.description ?? undefined };
  }
  if (semanticHits > 0) {
    return { score, matchType: 'semantic', snippet: obj.description ?? undefined };
  }
  return { score, matchType: 'keyword', snippet: obj.description ?? undefined };
}

export const mockApiService: IApiService = {
  mode: 'mock',

  async checkHealth(): Promise<HealthCheckResponse> {
    await delay(120);
    return {
      status: 'ok',
      version: '1.0.0-mock-ui-dev',
      models_loaded: {
        yolo: false,
        clip: false,
        sentence_transformers: false,
        faiss: false,
        easyocr: false,
        stt: false,
      },
      message:
        'Running in local UI Mock Mode. Switch to Live FastAPI Backend in Settings to invoke real YOLO, CLIP, FAISS, Sentence Transformers & EasyOCR models.',
    };
  },

  // --- Auth ---
  async login(payload: LoginRequest): Promise<AuthResponse> {
    await delay(220);
    const emailNorm = payload.email?.trim().toLowerCase();
    if (!emailNorm || !payload.password) {
      throw new Error('Email and password are required.');
    }
    const cred = mockCredentials.find(
      (c) => c.user.email.toLowerCase() === emailNorm
    );
    if (!cred || cred.password !== payload.password) {
      throw new Error('Invalid email or password.');
    }
    currentUser = { ...cred.user };

    return {
      user: { ...currentUser },
      tokens: {
        access_token: `mock-dev-jwt-${currentUser.id}`,
        token_type: 'bearer',
        expires_in: 86400,
      },
    };
  },

  async register(payload: RegisterRequest): Promise<AuthResponse> {
    await delay(250);
    const emailNorm = payload.email.trim().toLowerCase();
    const exists = mockCredentials.some(
      (c) => c.user.email.toLowerCase() === emailNorm
    );
    if (exists) {
      throw new Error('An account with this email already exists.');
    }
    const newUser: User = {
      id: `user-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
      email: emailNorm,
      full_name: payload.full_name.trim(),
      created_at: new Date().toISOString(),
    };
    mockCredentials.push({ user: newUser, password: payload.password });
    currentUser = { ...newUser };
    return {
      user: { ...currentUser },
      tokens: {
        access_token: `mock-dev-jwt-${currentUser.id}`,
        token_type: 'bearer',
        expires_in: 86400,
      },
    };
  },

  async logout(): Promise<void> {
    await delay(80);
    currentUser = null;
  },

  async getProfile(): Promise<User> {
    await delay(100);
    return { ...requireMockUser() };
  },

  async updateProfile(payload: { full_name?: string; avatar_url?: string }): Promise<User> {
    await delay(150);
    const active = requireMockUser();
    currentUser = {
      ...active,
      ...payload,
      updated_at: new Date().toISOString(),
    };
    const cred = mockCredentials.find((c) => c.user.id === currentUser!.id);
    if (cred) cred.user = { ...currentUser };
    return { ...currentUser };
  },

  // --- Households ---
  async getHouseholds(): Promise<Household[]> {
    await delay(120);
    const active = requireMockUser();
    const memberHhIds = new Set(
      members.filter((m) => m.user_id === active.id).map((m) => m.household_id)
    );
    const visible = households.filter((h) => memberHhIds.has(h.id));
    visible.forEach((h) => recomputeLocationCounts(h.id));
    return visible.map((h) => ({ ...h }));
  },

  async createHousehold(payload: CreateHouseholdRequest): Promise<Household> {
    await delay(200);
    const active = requireMockUser();
    const id = `hh-${Date.now()}-${Math.floor(Math.random() * 1000)}`;
    const inviteCode = `${payload.name
      .replace(/[^A-Za-z]/g, '')
      .slice(0, 5)
      .toUpperCase() || 'HOME'}-${Math.floor(1000 + Math.random() * 9000)}`;

    const created: Household = {
      id,
      name: payload.name.trim(),
      description: payload.description?.trim() ?? null,
      invite_code: inviteCode,
      created_by: active.id,
      member_count: 1,
      object_count: 0,
      created_at: new Date().toISOString(),
    };
    households.push(created);

    members.push({
      id: `mem-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
      household_id: id,
      user_id: active.id,
      role: 'owner',
      user: { ...active },
      joined_at: new Date().toISOString(),
    });

    // Seed a default root "Home" location for the new household
    locations.push({
      id: `loc-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
      household_id: id,
      parent_id: null,
      name: 'Home',
      location_type: 'home',
      description: 'Root storage container',
      object_count: 0,
      full_path: 'Home',
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });

    return { ...created };
  },

  async getHouseholdMembers(householdId: string): Promise<HouseholdMember[]> {
    await delay(120);
    assertHouseholdAccess(householdId);
    return members.filter((m) => m.household_id === householdId);
  },

  async inviteHouseholdMember(
    householdId: string,
    payload: InviteMemberRequest
  ): Promise<HouseholdMember> {
    await delay(250);
    const email = payload.email.trim().toLowerCase();
    const already = members.find(
      (m) => m.household_id === householdId && m.user.email.toLowerCase() === email
    );
    if (already) {
      throw new Error('This person is already a member of the household.');
    }

    const newUser: User = {
      id: `user-${Date.now()}`,
      email,
      full_name: email
        .split('@')[0]
        .replace(/[._-]/g, ' ')
        .replace(/\b\w/g, (c) => c.toUpperCase()),
      created_at: new Date().toISOString(),
    };

    const newMember: HouseholdMember = {
      id: `mem-${Date.now()}`,
      household_id: householdId,
      user_id: newUser.id,
      role: payload.role,
      user: newUser,
      joined_at: new Date().toISOString(),
    };
    members.push(newMember);
    recomputeLocationCounts(householdId);
    return newMember;
  },

  async updateMemberRole(
    householdId: string,
    memberId: string,
    role: HouseholdRole
  ): Promise<HouseholdMember> {
    await delay(180);
    const target = members.find(
      (m) => m.household_id === householdId && m.id === memberId
    );
    if (!target) throw new Error('Member not found.');
    target.role = role;
    return { ...target };
  },

  async removeHouseholdMember(householdId: string, memberId: string): Promise<void> {
    await delay(180);
    members = members.filter(
      (m) => !(m.household_id === householdId && m.id === memberId)
    );
    recomputeLocationCounts(householdId);
  },

  async joinHouseholdByCode(inviteCode: string): Promise<Household> {
    await delay(200);
    const active = requireMockUser();
    const found = households.find(
      (h) => h.invite_code.toUpperCase() === inviteCode.trim().toUpperCase()
    );
    if (!found) {
      throw new Error('No household found for that invite code.');
    }
    const alreadyMember = members.some(
      (m) => m.household_id === found.id && m.user_id === active.id
    );
    if (!alreadyMember) {
      members.push({
        id: `mem-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
        household_id: found.id,
        user_id: active.id,
        role: 'member',
        user: { ...active },
        joined_at: new Date().toISOString(),
      });
      recomputeLocationCounts(found.id);
    }
    return { ...found };
  },

  // --- Dashboard ---
  async getDashboard(householdId: string): Promise<DashboardStats> {
    await delay(150);
    assertHouseholdAccess(householdId);
    recomputeLocationCounts(householdId);
    const hh = households.find((h) => h.id === householdId);
    const hhObjects = objects.filter(
      (o) => !o.is_archived && o.household_id === householdId
    );
    const hhLocations = locations.filter((l) => l.household_id === householdId);
    const verificationQueue = hhObjects
      .filter((o) => o.freshness.status !== 'recently_verified')
      .sort((a, b) => a.freshness.score - b.freshness.score);

    const recentObjects = [...hhObjects]
      .sort(
        (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      )
      .slice(0, 6);

    const hhSearches = searchEvents
      .filter((s) => s.household_id === householdId)
      .sort(
        (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      )
      .slice(0, 5);

    return {
      active_household_name: hh?.name ?? 'My Household',
      total_objects: hhObjects.length,
      total_locations: hhLocations.length,
      items_needing_verification: verificationQueue.length,
      recent_objects: recentObjects,
      recent_searches: hhSearches,
      verification_queue: verificationQueue,
    };
  },

  // --- Locations ---
  async getLocationHierarchy(householdId: string): Promise<Location[]> {
    await delay(150);
    recomputeLocationCounts(householdId);
    const flat = locations
      .filter((l) => l.household_id === householdId)
      .map((l) => ({ ...l }));
    return buildLocationTree(flat);
  },

  async createLocation(payload: CreateLocationRequest): Promise<Location> {
    await delay(220);
    const parent = payload.parent_id
      ? locations.find((l) => l.id === payload.parent_id)
      : null;
    const fullPath = parent ? `${parent.full_path} > ${payload.name.trim()}` : payload.name.trim();
    const now = new Date().toISOString();

    const created: Location = {
      id: `loc-${Date.now()}`,
      household_id: payload.household_id,
      parent_id: payload.parent_id ?? null,
      name: payload.name.trim(),
      location_type: payload.location_type,
      description: payload.description?.trim() ?? null,
      object_count: 0,
      full_path: fullPath,
      created_at: now,
      updated_at: now,
    };
    locations.push(created);
    return created;
  },

  async updateLocation(
    locationId: string,
    payload: UpdateLocationRequest
  ): Promise<Location> {
    await delay(200);
    const loc = locations.find((l) => l.id === locationId);
    if (!loc) throw new Error('Location not found.');

    const oldPath = loc.full_path;
    if (payload.name !== undefined) loc.name = payload.name.trim();
    if (payload.location_type !== undefined) loc.location_type = payload.location_type;
    if (payload.description !== undefined) loc.description = payload.description;
    if (payload.parent_id !== undefined) loc.parent_id = payload.parent_id;

    const parent = loc.parent_id
      ? locations.find((l) => l.id === loc.parent_id)
      : null;
    const newPath = parent ? `${parent.full_path} > ${loc.name}` : loc.name;
    loc.full_path = newPath;
    loc.updated_at = new Date().toISOString();

    // Cascade path rename to descendants and associated objects
    if (oldPath !== newPath) {
      locations.forEach((child) => {
        if (child.full_path.startsWith(`${oldPath} > `)) {
          child.full_path = child.full_path.replace(oldPath, newPath);
        }
      });
      objects.forEach((obj) => {
        if (obj.location_path === oldPath || obj.location_path.startsWith(`${oldPath} > `)) {
          obj.location_path = obj.location_path.replace(oldPath, newPath);
        }
      });
    }

    return { ...loc };
  },

  async deleteLocation(locationId: string): Promise<void> {
    await delay(200);
    const hasChildren = locations.some((l) => l.parent_id === locationId);
    if (hasChildren) {
      throw new Error('Remove or move sub-locations before deleting this location.');
    }
    const hasObjects = objects.some(
      (o) => !o.is_archived && o.location_id === locationId
    );
    if (hasObjects) {
      throw new Error('Move or archive items stored in this location before deleting it.');
    }
    locations = locations.filter((l) => l.id !== locationId);
  },

  // --- Inventory Objects ---
  async getObjects(filters: ObjectQueryFilters): Promise<InventoryObject[]> {
    await delay(150);
    assertHouseholdAccess(filters.household_id);
    let result = objects.filter((o) => o.household_id === filters.household_id);

    if (!filters.include_archived) {
      result = result.filter((o) => !o.is_archived);
    }
    if (filters.location_id) {
      const targetLoc = locations.find((l) => l.id === filters.location_id);
      if (targetLoc) {
        result = result.filter(
          (o) =>
            o.location_id === filters.location_id ||
            o.location_path.startsWith(`${targetLoc.full_path} > `)
        );
      }
    }
    if (filters.category && filters.category !== 'All') {
      result = result.filter((o) => o.category === filters.category);
    }
    if (filters.freshness_status && filters.freshness_status !== 'all') {
      result = result.filter((o) => o.freshness.status === filters.freshness_status);
    }
    if (filters.documents_only) {
      result = result.filter((o) => o.is_document);
    }
    if (filters.search && filters.search.trim()) {
      const q = filters.search.trim().toLowerCase();
      result = result.filter(
        (o) =>
          o.name.toLowerCase().includes(q) ||
          o.category.toLowerCase().includes(q) ||
          o.location_path.toLowerCase().includes(q) ||
          o.tags.some((t) => t.toLowerCase().includes(q)) ||
          (o.ocr_extracted_text ?? '').toLowerCase().includes(q)
      );
    }

    return result.sort(
      (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
    );
  },

  async getObjectDetails(objectId: string): Promise<InventoryObject> {
    await delay(150);
    const obj = objects.find((o) => o.id === objectId);
    if (!obj) throw new Error('Object not found.');
    return { ...obj };
  },

  async registerObject(payload: RegisterObjectRequest): Promise<InventoryObject> {
    await delay(260);
    const active = requireMockUser();
    assertHouseholdAccess(payload.household_id);
    const now = new Date().toISOString();
    const id = `obj-${Date.now()}-${Math.floor(Math.random() * 1000)}`;
    const locPath = getLocationPath(payload.location_id);
    const imageUrl = payload.image_url || payload.image_uri || null;

    let sanitizedOcr: string | null = null;
    let ocrRedacted = false;
    if (payload.is_document && payload.store_ocr_text !== false && payload.ocr_extracted_text) {
      const res = redactSensitiveOcrText(payload.ocr_extracted_text);
      sanitizedOcr = res.sanitizedText;
      ocrRedacted = res.redactedFields.length > 0;
    }

    const newObj: InventoryObject = {
      id,
      household_id: payload.household_id,
      location_id: payload.location_id,
      location_path: locPath,
      name: payload.name.trim(),
      category: payload.category,
      description: payload.description?.trim() ?? null,
      color: payload.color?.trim() ?? null,
      brand: payload.brand?.trim() ?? null,
      tags: payload.tags ?? [],
      quantity: payload.quantity ?? 1,
      is_archived: false,
      is_document: Boolean(payload.is_document),
      ocr_extracted_text: sanitizedOcr,
      ocr_redacted: ocrRedacted,
      primary_image_url: imageUrl,
      images: imageUrl
        ? [
            {
              id: `img-${id}`,
              object_id: id,
              storage_path: `households/${payload.household_id}/${id}.jpg`,
              image_url: imageUrl,
              thumbnail_url: imageUrl,
              is_primary: true,
              bbox: payload.bbox ?? null,
              source_type: payload.is_document ? 'document' : 'camera',
              captured_at: now,
            },
          ]
        : [],
      freshness: computeFreshnessReport(id, now, {
        newer_location_image_exists: false,
        redetected_in_latest_scan: true,
      }),
      last_verified_at: now,
      created_by: active.id,
      created_at: now,
      updated_at: now,
    };

    objects.unshift(newObj);

    observations.unshift({
      id: `obs-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
      object_id: id,
      location_id: payload.location_id,
      location_path: locPath,
      observed_by_user_id: active.id,
      observed_by_name: active.full_name,
      observation_type: 'registered',
      confidence: payload.detection_confidence ?? null,
      note: 'Registered with confirmed storage location.',
      reference_image_url: imageUrl ?? undefined,
      observed_at: now,
    });

    recomputeLocationCounts(payload.household_id);
    return newObj;
  },

  async registerObjectsBatch(
    payloads: RegisterObjectRequest[]
  ): Promise<InventoryObject[]> {
    const created: InventoryObject[] = [];
    for (const p of payloads) {
      created.push(await this.registerObject(p));
    }
    return created;
  },

  async updateObject(
    objectId: string,
    payload: UpdateObjectRequest
  ): Promise<InventoryObject> {
    await delay(200);
    const obj = objects.find((o) => o.id === objectId);
    if (!obj) throw new Error('Object not found.');

    const now = new Date().toISOString();
    const locationChanged =
      payload.location_id !== undefined && payload.location_id !== obj.location_id;

    if (payload.name !== undefined) obj.name = payload.name.trim();
    if (payload.category !== undefined) obj.category = payload.category;
    if (payload.description !== undefined) obj.description = payload.description;
    if (payload.color !== undefined) obj.color = payload.color;
    if (payload.brand !== undefined) obj.brand = payload.brand;
    if (payload.tags !== undefined) obj.tags = payload.tags;
    if (payload.quantity !== undefined) obj.quantity = payload.quantity;
    if (payload.is_archived !== undefined) obj.is_archived = payload.is_archived;

    if (locationChanged && payload.location_id) {
      obj.location_id = payload.location_id;
      obj.location_path = getLocationPath(payload.location_id);
      obj.last_verified_at = now;
      obj.freshness = computeFreshnessReport(obj.id, now, {
        newer_location_image_exists: false,
        redetected_in_latest_scan: true,
      });

      observations.unshift({
        id: `obs-${Date.now()}`,
        object_id: obj.id,
        location_id: obj.location_id,
        location_path: obj.location_path,
        observed_by_user_id: requireMockUser().id,
        observed_by_name: requireMockUser().full_name,
        observation_type: 'moved',
        note: `Location updated to ${obj.location_path}.`,
        observed_at: now,
      });
    }

    obj.updated_at = now;
    recomputeLocationCounts(obj.household_id);
    return { ...obj };
  },

  async archiveObject(objectId: string): Promise<void> {
    await delay(180);
    const obj = objects.find((o) => o.id === objectId);
    if (!obj) throw new Error('Object not found.');
    obj.is_archived = true;
    obj.updated_at = new Date().toISOString();
    recomputeLocationCounts(obj.household_id);
  },

  async verifyObjectLocation(
    objectId: string,
    note?: string,
    newLocationId?: string
  ): Promise<InventoryObject> {
    await delay(220);
    const obj = objects.find((o) => o.id === objectId);
    if (!obj) throw new Error('Object not found.');

    const now = new Date().toISOString();
    if (newLocationId && newLocationId !== obj.location_id) {
      obj.location_id = newLocationId;
      obj.location_path = getLocationPath(newLocationId);
    }

    obj.last_verified_at = now;
    obj.updated_at = now;
    obj.freshness = computeFreshnessReport(obj.id, now, {
      newer_location_image_exists: false,
      redetected_in_latest_scan: true,
      reported_moved_by: null,
    });

    observations.unshift({
      id: `obs-${Date.now()}`,
      object_id: obj.id,
      location_id: obj.location_id,
      location_path: obj.location_path,
      observed_by_user_id: requireMockUser().id,
      observed_by_name: requireMockUser().full_name,
      observation_type: 'confirmed',
      note: note?.trim() || 'Confirmed present by user.',
      observed_at: now,
    });

    recomputeLocationCounts(obj.household_id);
    return { ...obj };
  },

  async reportObjectMoved(
    objectId: string,
    note?: string,
    newLocationId?: string
  ): Promise<InventoryObject> {
    await delay(220);
    const obj = objects.find((o) => o.id === objectId);
    if (!obj) throw new Error('Object not found.');

    const now = new Date().toISOString();

    if (newLocationId) {
      obj.location_id = newLocationId;
      obj.location_path = getLocationPath(newLocationId);
      obj.last_verified_at = now;
      obj.freshness = computeFreshnessReport(obj.id, now, {
        newer_location_image_exists: false,
        redetected_in_latest_scan: true,
        reported_moved_by: null,
      });
    } else {
      obj.freshness = computeFreshnessReport(obj.id, obj.last_verified_at, {
        newer_location_image_exists: false,
        redetected_in_latest_scan: false,
        reported_moved_by: requireMockUser().full_name,
      });
    }

    obj.updated_at = now;

    observations.unshift({
      id: `obs-${Date.now()}`,
      object_id: obj.id,
      location_id: obj.location_id,
      location_path: obj.location_path,
      observed_by_user_id: requireMockUser().id,
      observed_by_name: requireMockUser().full_name,
      observation_type: 'moved',
      note:
        note?.trim() ||
        (newLocationId
          ? `Moved to ${obj.location_path}.`
          : 'Reported moved; new location not yet confirmed.'),
      observed_at: now,
    });

    recomputeLocationCounts(obj.household_id);
    return { ...obj };
  },

  // --- AI Vision, OCR & Search (Mock Mode UI Preview Only) ---
  async detectObjectsInImage(
    imageUri: string,
    options?: { household_id?: string; run_ocr?: boolean; redact_sensitive?: boolean }
  ): Promise<DetectionResponse> {
    await delay(650);
    const ocrPreview: OCRResult | null = options?.run_ocr
      ? {
          extracted_text:
            options.redact_sensitive !== false
              ? 'WARRANTY RECEIPT\nModel: Smart Home Gadget\nDate: 2026-11-18\nCard: [REDACTED-NUMBER]'
              : 'WARRANTY RECEIPT\nModel: Smart Home Gadget\nDate: 2026-11-18\nCard: 4532-1109-8821-4410',
          redacted_sensitive_fields:
            options.redact_sensitive !== false ? ['Card / Account Number'] : [],
          confidence: 0.91,
          document_type: 'warranty',
        }
      : null;

    return {
      image_id: `scan-${Date.now()}`,
      uploaded_image_url: imageUri,
      image_width: 1200,
      image_height: 900,
      model_name: 'MOCK-UI-PREVIEW (Switch to Live FastAPI for YOLOv8)',
      inference_time_ms: 142,
      detections: [
        {
          detection_id: `det-${Date.now()}-1`,
          label: 'Laptop Charger',
          category: 'Chargers & Cables',
          confidence: 0.94,
          bbox: { x: 0.08, y: 0.16, width: 0.36, height: 0.34 },
        },
        {
          detection_id: `det-${Date.now()}-2`,
          label: 'Wireless Mouse',
          category: 'Electronics',
          confidence: 0.89,
          bbox: { x: 0.54, y: 0.22, width: 0.32, height: 0.28 },
        },
        {
          detection_id: `det-${Date.now()}-3`,
          label: 'Scientific Calculator',
          category: 'Stationery',
          confidence: 0.82,
          bbox: { x: 0.22, y: 0.58, width: 0.42, height: 0.3 },
        },
      ],
      ocr_preview: ocrPreview,
    };
  },

  async extractOcrFromImage(
    _imageUri: string,
    options?: { redact_sensitive?: boolean }
  ): Promise<OCRResult> {
    await delay(450);
    const raw =
      'PURCHASE RECEIPT - ELECTRONICS MART\nItem: USB-C Hub & HDMI Cable\nWarranty: 18 Months\nOrder ID: ORD-2026-9042\nCard Number: 4111-2222-3333-4444';
    if (options?.redact_sensitive !== false) {
      const { sanitizedText, redactedFields } = redactSensitiveOcrText(raw);
      return {
        extracted_text: sanitizedText,
        redacted_sensitive_fields: redactedFields,
        confidence: 0.92,
        document_type: 'receipt',
      };
    }
    return {
      extracted_text: raw,
      redacted_sensitive_fields: [],
      confidence: 0.92,
      document_type: 'receipt',
    };
  },

  async searchByText(
    householdId: string,
    query: string,
    options?: { documents_only?: boolean }
  ): Promise<SearchResponse> {
    await delay(300);
    const pool = objects.filter(
      (o) =>
        !o.is_archived &&
        o.household_id === householdId &&
        (!options?.documents_only || o.is_document)
    );

    const scored: SearchResultItem[] = pool
      .map((obj) => {
        const res = scoreTextMatch(obj, query);
        return {
          object: obj,
          relevance_score: res.score,
          match_type: res.matchType,
          matched_snippet: res.snippet ?? null,
        };
      })
      .filter((item) => item.relevance_score > 0)
      .sort((a, b) => b.relevance_score - a.relevance_score);

    const eventId = `se-${Date.now()}`;
    searchEvents.unshift({
      id: eventId,
      household_id: householdId,
      user_id: requireMockUser().id,
      query_type: options?.documents_only ? 'ocr' : 'text',
      query_text: query,
      result_count: scored.length,
      top_object_id: scored[0]?.object.id ?? null,
      top_object_name: scored[0]?.object.name ?? null,
      created_at: new Date().toISOString(),
    });

    const recommendations = scored[0]
      ? buildRecommendationsForObject(scored[0].object.id)
      : [];

    return {
      query_type: options?.documents_only ? 'ocr' : 'text',
      query_text: query,
      total_results: scored.length,
      search_event_id: eventId,
      results: scored,
      recommendations,
    };
  },

  async searchByImage(householdId: string, _imageUri: string): Promise<SearchResponse> {
    await delay(550);
    const pool = objects.filter(
      (o) => !o.is_archived && o.household_id === householdId && !o.is_document
    );
    const topMatches: SearchResultItem[] = pool.slice(0, 4).map((obj, idx) => ({
      object: obj,
      relevance_score: Number((0.93 - idx * 0.08).toFixed(2)),
      match_type: 'visual',
      matched_snippet: 'Mock visual similarity preview (Connect FastAPI for CLIP + FAISS)',
    }));

    const eventId = `se-${Date.now()}`;
    searchEvents.unshift({
      id: eventId,
      household_id: householdId,
      user_id: requireMockUser().id,
      query_type: 'image',
      query_text: 'Visual reference image search',
      result_count: topMatches.length,
      top_object_id: topMatches[0]?.object.id ?? null,
      top_object_name: topMatches[0]?.object.name ?? null,
      created_at: new Date().toISOString(),
    });

    return {
      query_type: 'image',
      query_text: 'Reference Image Match',
      total_results: topMatches.length,
      search_event_id: eventId,
      results: topMatches,
      recommendations: topMatches[0]
        ? buildRecommendationsForObject(topMatches[0].object.id)
        : [],
    };
  },

  async searchByVoice(
    householdId: string,
    payload: { audioUri?: string; fallbackTranscript?: string }
  ): Promise<SearchResponse> {
    await delay(450);
    const transcript =
      payload.fallbackTranscript?.trim() || 'Where is my charger?';
    const textResult = await this.searchByText(householdId, transcript);
    return {
      ...textResult,
      query_type: 'voice',
      query_text: transcript,
      transcribed_text: transcript,
    };
  },

  // --- Intelligence ---
  async getFreshnessReport(objectId: string): Promise<FreshnessReport> {
    await delay(150);
    const obj = objects.find((o) => o.id === objectId);
    if (!obj) throw new Error('Object not found.');
    return { ...obj.freshness };
  },

  async getLocationHistory(objectId: string): Promise<LocationObservation[]> {
    await delay(180);
    const list = observations
      .filter((obs) => obs.object_id === objectId)
      .sort(
        (a, b) => new Date(b.observed_at).getTime() - new Date(a.observed_at).getTime()
      );
    if (list.length > 0) return list;

    const obj = objects.find((o) => o.id === objectId);
    if (!obj) return [];
    return [
      {
        id: `obs-init-${obj.id}`,
        object_id: obj.id,
        location_id: obj.location_id,
        location_path: obj.location_path,
        observed_by_user_id: obj.created_by,
        observed_by_name: requireMockUser().full_name,
        observation_type: 'registered',
        note: 'Initial storage registration.',
        observed_at: obj.created_at,
      },
    ];
  },

  async compareStorageImage(
    householdId: string,
    locationId: string,
    imageUri: string
  ): Promise<ComparisonReport> {
    await delay(650);
    const loc = locations.find((l) => l.id === locationId);
    const locPath = loc?.full_path ?? 'Selected Location';
    const existingHere = objects.filter(
      (o) => !o.is_archived && o.household_id === householdId && o.location_id === locationId
    );

    const items: ComparisonItem[] = [];

    // 1. Possible new object detected in the new scan
    items.push({
      temp_id: `cmp-add-${Date.now()}`,
      change_type: 'added',
      detected_label: 'Power Bank 20000mAh',
      confidence: 0.91,
      bbox: { x: 0.62, y: 0.18, width: 0.28, height: 0.3 },
      note: 'Newly detected in this scan and not currently registered at this location.',
    });

    // 2. Compare existing registered items (never auto-deletes missing items!)
    existingHere.forEach((obj, index) => {
      if (index === 0) {
        items.push({
          temp_id: `cmp-miss-${obj.id}`,
          change_type: 'missing',
          existing_object: obj,
          note:
            'Not detected in the new scan. Confirm whether it was moved or simply occluded — FindMyThings AI never auto-deletes items from a single scan.',
        });
      } else if (index === 1 && existingHere.length >= 3) {
        items.push({
          temp_id: `cmp-move-${obj.id}`,
          change_type: 'possibly_moved',
          existing_object: obj,
          suggested_location_id: 'loc-top-shelf',
          suggested_location_path: 'Home > Bedroom > Wardrobe > Top Shelf',
          note: 'Similar object signature seen in another recent scan; confirm if relocated.',
        });
      } else {
        items.push({
          temp_id: `cmp-ok-${obj.id}`,
          change_type: 'unchanged',
          existing_object: obj,
          confidence: 0.95,
          note: 'Re-detected in the same storage area.',
        });
      }
    });

    const report: ComparisonReport = {
      comparison_id: `cmp-${Date.now()}`,
      location_id: locationId,
      location_path: locPath,
      previous_image_url: loc?.image_url ?? null,
      new_image_url: imageUri,
      previous_scan_at: loc?.updated_at ?? null,
      compared_at: new Date().toISOString(),
      summary: {
        added_count: items.filter((i) => i.change_type === 'added').length,
        missing_count: items.filter((i) => i.change_type === 'missing').length,
        moved_count: items.filter((i) => i.change_type === 'possibly_moved').length,
        unchanged_count: items.filter((i) => i.change_type === 'unchanged').length,
      },
      items,
    };

    pendingComparisons.set(report.comparison_id, report);
    return report;
  },

  async confirmInventoryChanges(
    payload: ConfirmChangesRequest
  ): Promise<ConfirmChangesResponse> {
    await delay(300);
    const report = pendingComparisons.get(payload.comparison_id);
    const loc = locations.find((l) => l.id === payload.location_id);
    const householdId = loc?.household_id ?? households[0].id;
    const now = new Date().toISOString();

    let updatedCount = 0;
    let addedCount = 0;
    let historyCount = 0;

    for (const act of payload.actions) {
      if (act.action === 'ignore') continue;

      if (act.action === 'confirm_add' && act.object_name) {
        await this.registerObject({
          household_id: householdId,
          location_id: payload.location_id,
          name: act.object_name,
          category: act.category || 'Other',
          image_url: report?.new_image_url ?? null,
        });
        addedCount += 1;
        historyCount += 1;
      } else if (act.action === 'mark_possibly_moved' && act.object_id) {
        const obj = objects.find((o) => o.id === act.object_id);
        if (obj) {
          obj.freshness = computeFreshnessReport(obj.id, obj.last_verified_at, {
            newer_location_image_exists: true,
            redetected_in_latest_scan: false,
            reported_moved_by: null,
          });
          obj.updated_at = now;
          observations.unshift({
            id: `obs-${Date.now()}-${Math.random()}`,
            object_id: obj.id,
            location_id: obj.location_id,
            location_path: obj.location_path,
            observed_by_user_id: requireMockUser().id,
            observed_by_name: requireMockUser().full_name,
            observation_type: 'missing_in_scan',
            note: 'Marked possibly moved after storage comparison (not deleted).',
            observed_at: now,
          });
          updatedCount += 1;
          historyCount += 1;
        }
      } else if (act.action === 'confirm_moved' && act.object_id && act.new_location_id) {
        await this.reportObjectMoved(
          act.object_id,
          'Relocated via Storage Comparison report.',
          act.new_location_id
        );
        updatedCount += 1;
        historyCount += 1;
      } else if (act.action === 'keep_present' && act.object_id) {
        await this.verifyObjectLocation(
          act.object_id,
          'Confirmed still present during storage comparison.'
        );
        updatedCount += 1;
        historyCount += 1;
      } else if (act.action === 'archive' && act.object_id) {
        await this.archiveObject(act.object_id);
        updatedCount += 1;
      }
    }

    if (loc && report?.new_image_url) {
      loc.image_url = report.new_image_url;
      loc.updated_at = now;
    }

    return {
      updated_count: updatedCount,
      added_count: addedCount,
      history_entries_created: historyCount,
      message: `Inventory updated: ${addedCount} added, ${updatedCount} updated, ${historyCount} history record(s) appended.`,
    };
  },

  async getRecommendationsForObject(objectId: string): Promise<ObjectAssociation[]> {
    await delay(180);
    return buildRecommendationsForObject(objectId);
  },

  async getHouseholdRecommendations(householdId: string): Promise<ObjectAssociation[]> {
    await delay(200);
    const active = objects.filter(
      (o) => !o.is_archived && o.household_id === householdId
    );
    const seenPairs = new Set<string>();
    const all: ObjectAssociation[] = [];

    for (const obj of active) {
      const recs = buildRecommendationsForObject(obj.id);
      for (const r of recs) {
        const key = [r.source_object_id, r.related_object_id].sort().join('::');
        if (!seenPairs.has(key)) {
          seenPairs.add(key);
          all.push(r);
        }
      }
    }

    return all.sort((a, b) => b.strength_score - a.strength_score).slice(0, 12);
  },
};
