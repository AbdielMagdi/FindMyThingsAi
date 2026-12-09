# FindMyThings AI — Mobile Frontend (Member 1)

**FindMyThings AI** is an intelligent visual household inventory and object retrieval mobile application built with **React Native, Expo, TypeScript, React Navigation, and React Native Paper**.

This repository delivers the complete **Member 1 (Mobile Frontend)** implementation, structured to integrate cleanly with the shared **FastAPI + PostgreSQL + Supabase Storage + ML (YOLO, CLIP, Sentence Transformers, FAISS, EasyOCR, STT)** backend contracts.

---

## Implemented Screens (All 22 Required Screens)

| # | Screen | Path | Key Capabilities |
|---|---|---|---|
| 1 | Splash Screen | `src/screens/auth/SplashScreen.tsx` | Branded launch loader while restoring config & session |
| 2 | Onboarding Screen | `src/screens/auth/OnboardingScreen.tsx` | 3-slide feature walkthrough (YOLO, Multimodal Search, Freshness) |
| 3 | Login Screen | `src/screens/auth/LoginScreen.tsx` | Email/password auth, validation, Mock vs Live FastAPI toggle |
| 4 | Registration Screen | `src/screens/auth/RegisterScreen.tsx` | Account creation with form validation |
| 5 | Home Dashboard | `src/screens/dashboard/HomeDashboardScreen.tsx` | KPI cards, verification queue, recent searches, recently added, quick camera/search |
| 6 | Household Management | `src/screens/dashboard/HouseholdManagementScreen.tsx` | Create/switch/join household, invite codes, RBAC member management |
| 7 | Camera Capture | `src/screens/capture/CameraCaptureScreen.tsx` | Live `expo-camera` viewfinder, flash, flip, gallery picker & manual entry |
| 8 | Image Preview | `src/screens/capture/ImagePreviewScreen.tsx` | Preview photo, EasyOCR document toggle, launch YOLO / CLIP / Diff |
| 9 | Object Detection Results | `src/screens/capture/ObjectDetectionResultsScreen.tsx` | Interactive bounding boxes, confidence scores, select/ignore/rename/category |
| 10 | Object Confirmation | `src/screens/capture/ObjectConfirmationScreen.tsx` | Batch visual + manual registration, OCR privacy controls, required location confirmation |
| 11 | Location Selection & Tree | `src/screens/locations/LocationSelectionScreen.tsx` | Hierarchical storage tree (Home → Room → Furniture → Shelf/Drawer), CRUD + selection mode |
| 12 | Inventory Screen | `src/screens/inventory/InventoryScreen.tsx` | Filter by search text, freshness status, category, and OCR documents |
| 13 | Object Details | `src/screens/inventory/ObjectDetailsScreen.tsx` | Last recorded location, honest freshness breakdown, verify/move/edit/archive, OCR text, related items |
| 14 | Search Screen | `src/screens/search/SearchScreen.tsx` | Natural-language semantic + keyword search, OCR-only filter, quick examples |
| 15 | Image Search | `src/screens/search/ImageSearchScreen.tsx` | Reference photo capture/upload → CLIP + FAISS similarity retrieval |
| 16 | Voice Search | `src/screens/search/VoiceSearchScreen.tsx` | `expo-av` voice recorder + editable transcript → STT + semantic search |
| 17 | Search Results | `src/screens/search/SearchResultsScreen.tsx` | Ranked results with image, location, last verified date, freshness badge & recommendations |
| 18 | Location History | `src/screens/intelligence/LocationHistoryScreen.tsx` | Temporal freshness score factors + chronological observation timeline |
| 19 | Storage Comparison | `src/screens/intelligence/StorageComparisonScreen.tsx` | Before/After shelf diff (New, Missing, Possibly Moved, Verified) with safe human confirmation (no auto-delete) |
| 20 | Recommendations | `src/screens/intelligence/RecommendationsScreen.tsx` | Evidence-backed related object suggestions (co-location & co-search counts) |
| 21 | User Profile | `src/screens/profile/UserProfileScreen.tsx` | Editable user profile, household role badge, intelligence shortcuts, sign out |
| 22 | Settings | `src/screens/profile/SettingsScreen.tsx` | Live FastAPI URL config, `/health` model connectivity test, Mock Mode toggle, EasyOCR redaction toggle |

---

## Clean Separation of Mock vs. Real FastAPI Services

Mock services and real backend services are strictly separated behind the unified `IApiService` contract (`src/services/api/interface.ts`):

- **Real FastAPI Service**: `src/services/api/realApi.ts` + `src/services/api/client.ts` + `src/services/api/endpoints.ts`
  - Uses Axios with JWT Bearer token injection, `multipart/form-data` image/audio uploads, and real error surfacing (never silently falls back to fake AI results).
- **UI Development Mock Service**: `src/services/mock/mockApi.ts` + `src/services/mock/mockData.ts`
  - Stateful in-memory implementation used **only** when Mock Mode is explicitly enabled (`EXPO_PUBLIC_USE_MOCK_API=true` or toggled in Settings). A clear banner always indicates when Mock Mode is active.

### Shared FastAPI REST API Endpoints (`src/services/api/endpoints.ts`)

- **Health**: `GET /health`
- **Auth**: `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/profile`, `PATCH /auth/profile`
- **Households**: `GET /households`, `POST /households`, `POST /households/join`, `GET/POST /households/{id}/members`, `PATCH/DELETE /households/{id}/members/{member_id}`
- **Locations**: `GET /locations/hierarchy`, `POST /locations`, `PUT/DELETE /locations/{id}`
- **Inventory**: `GET /objects`, `POST /objects`, `GET/PUT /objects/{id}`, `POST /objects/{id}/archive`, `POST /objects/{id}/verify`, `POST /objects/{id}/report-moved`
- **Dashboard**: `GET /dashboard`
- **AI**: `POST /ai/detect`, `POST /ai/ocr`, `POST /ai/search/text`, `POST /ai/search/image`, `POST /ai/search/voice`
- **Intelligence**: `GET /intelligence/freshness/{object_id}`, `GET /intelligence/history/{object_id}`, `POST /intelligence/compare`, `POST /intelligence/confirm-changes`, `GET /intelligence/recommendations/{object_id}`, `GET /intelligence/recommendations`

---

## Setup & Running Instructions

### Prerequisites
- Node.js 18+ (verified on Node v20)
- npm 9+
- Expo Go app on iOS/Android (or Android Studio Emulator / iOS Simulator / Web browser)

### 1. Install Dependencies
```bash
cd findmythings/mobile
cp .env.example .env
npm install --legacy-peer-deps
```

### 2. Configure Backend Connection (`.env` or In-App Settings)
Edit `findmythings/mobile/.env`:
```env
# Android Emulator: http://10.0.2.2:8000/api/v1
# iOS Simulator / Web: http://localhost:8000/api/v1
# Physical Phone (same Wi-Fi): http://<YOUR_PC_LAN_IP>:8000/api/v1
EXPO_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1

# Set to "false" once your FastAPI backend is running
EXPO_PUBLIC_USE_MOCK_API=true
```
You can also switch between **UI Mock Mode** and **Live FastAPI Backend** anytime inside the app under **Profile → Settings**, and tap **Test `/health`** to verify connectivity and loaded ML models.

### 3. Run the App
```bash
# Start Expo dev server (scan QR code in Expo Go)
npm start

# Or launch directly on a target platform
npm run web
npm run android
npm run ios
```

### 4. Verify TypeScript & Run Automated Tests
```bash
npm run typecheck
npm test
```
