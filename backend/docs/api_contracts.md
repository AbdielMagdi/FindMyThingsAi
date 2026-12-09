# FindMyThings AI — Coordinated REST API Contracts (Frontend + Backend + ML)

**Base URL**: `http://localhost:8000/api/v1`  
**Interactive Swagger UI**: `http://localhost:8000/docs`  
**OpenAPI JSON**: `http://localhost:8000/openapi.json`

All protected routes require `Authorization: Bearer <access_token>`.  
All errors use FastAPI's standard shape: `{"detail": "Human-readable error message"}`.

---

## 1. Authentication (`/auth`)

### `POST /auth/register` (201)
```json
{
  "email": "alex@example.com",
  "password": "StrongPassword123!",
  "full_name": "Alex Rivera"
}
```
Response:
```json
{
  "user": {
    "id": "uuid",
    "email": "alex@example.com",
    "full_name": "Alex Rivera",
    "avatar_url": null,
    "created_at": "2026-12-07T10:00:00Z",
    "updated_at": "2026-12-07T10:00:00Z"
  },
  "tokens": {
    "access_token": "<jwt>",
    "refresh_token": null,
    "token_type": "bearer",
    "expires_in": 86400
  }
}
```

- `POST /auth/login` — Email/password login returning `AuthResponse`.
- `POST /auth/logout` — Revokes active JWT `jti` immediately (+ Supabase logout if enabled).
- `GET /auth/profile` / `PATCH /auth/profile` — Read or update `full_name` and `avatar_url`.

---

## 2. Households & RBAC (`/households`)

Roles ranked: `viewer < member < admin < owner`. Every domain route enforces household membership.

- `GET /households` — Lists households the caller belongs to.
- `POST /households` — Creates household and assigns caller as `owner`.
- `POST /households/join` — Body `{"invite_code": "FMT-XXXX-XXXX"}`; joins as `member`.
- `GET /households/{household_id}` — Household metadata with `member_count` & `object_count`.
- `GET /households/{household_id}/members` — Lists members with nested `user`.
- `POST /households/{household_id}/members` — Invite registered user by `email` + `role` (`admin`+).
- `PATCH /households/{household_id}/members/{member_id}` — Update role (protects last owner).
- `DELETE /households/{household_id}/members/{member_id}` — Remove member or leave household.

---

## 3. Hierarchical Storage Locations (`/locations`)

- `GET /locations/hierarchy?household_id=<uuid>` — Nested tree (`children`, `full_path`, `object_count`).
- `GET /locations?household_id=<uuid>` — Flat list of household locations.
- `POST /locations` — Create root or child location (`parent_id` validated in same household).
- `PUT /locations/{location_id}` — Rename, change type/description, or reparent (cycle-protected).
- `DELETE /locations/{location_id}` — Admin+ only; blocked with `409` if objects remain assigned.

---

## 4. Inventory Objects & Supabase Storage (`/objects`)

- `GET /objects?household_id=<uuid>&location_id=&category=&freshness_status=&include_archived=&documents_only=&search=`
- `POST /objects` — Accepts **either**:
  - `application/json` matching `RegisterObjectRequest`, **or**
  - `multipart/form-data` with `image` file + `metadata` JSON string (exact format sent by `mobile/src/services/api/realApi.ts`).
  - Uploads image to Supabase Storage (or local `/uploads` in dev mode), creates `ObjectImage`, appends `registered` `LocationObservation`, and updates co-location `ObjectAssociation` evidence.
- `GET /objects/{object_id}` / `PUT /objects/{object_id}` / `DELETE /objects/{object_id}`
- `POST /objects/{object_id}/archive` — Soft archive (`is_archived = true`).
- `POST /objects/{object_id}/verify` — Confirms location and appends `confirmed` observation.
- `POST /objects/{object_id}/report-moved` — Appends `moved` observation; if `new_location_id` is omitted, freshness immediately becomes `possibly_moved`.
- `POST /objects/{object_id}/images` & `DELETE /objects/{object_id}/images/{image_id}` — Manage object image metadata & storage files.

---

## 5. Intelligence, History, Dashboard & Search Events

- `GET /dashboard?household_id=<uuid>` — Totals, recent objects, recent searches, verification queue.
- `GET /intelligence/freshness/{object_id}` — Honest freshness score + factors + non-guarantee disclaimer.
- `GET /intelligence/history/{object_id}` — Chronological `LocationObservation` timeline.
- `POST /intelligence/confirm-changes` — Safely applies human-confirmed comparison actions (`confirm_add`, `mark_possibly_moved`, `confirm_moved`, `keep_present`, `archive`, `ignore`).
- `GET /intelligence/recommendations/{object_id}` & `GET /intelligence/recommendations?household_id=<uuid>` — Evidence-backed co-location & co-search associations.
- `POST /intelligence/associations` — Explicit evidence upsert for ML pipelines.
- `GET /search/events?household_id=<uuid>` — Logged household search history.

---

## 6. Member 3 ML Integration Hooks (`/ai` & `app/ml/interfaces.py`)

Member 3 binds concrete implementations onto `app.ml.registry.ml_registry`:
- `ml_registry.detector` (`POST /ai/detect`, `POST /intelligence/compare`)
- `ml_registry.image_embedder` + `ml_registry.vector_search` (`POST /ai/embeddings/image`, `POST /ai/search/image`)
- `ml_registry.text_embedder` + `ml_registry.vector_search` (`POST /ai/embeddings/text`, semantic boost in `POST /ai/search/text`)
- `ml_registry.ocr` (`POST /ai/ocr`)
- `ml_registry.stt` (`POST /ai/search/voice` audio transcription; transcript fallback already works out of the box)

When a model is not loaded, the backend returns HTTP `503 Service Unavailable` and reports `models_loaded.<name>: false` in `GET /api/v1/health` — never returning fabricated AI outputs.
