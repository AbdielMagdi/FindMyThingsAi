# FindMyThings AI
### Intelligent Visual Household Inventory and Object Retrieval System

**FindMyThings AI** is a complete, integrated full-stack AI household inventory platform uniting all four modules across mobile, backend, computer vision/NLP, and temporal intelligence.

---

## Integrated Architecture (All 4 Members)

```text
FindMyThings-main/
├── mobile/                # Member 1 — React Native + Expo + TypeScript (All 22 Screens)
├── backend/               # Member 2 — FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL/Supabase
│   ├── app/ml/            # Member 3 — YOLO, CLIP, Sentence Transformers, Persistent FAISS, EasyOCR
│   │   └── intelligence_bridge.py  # Member 4 <-> Member 2/3 live bridge (Freshness, Voice STT)
│   └── ml_eval/           # Member 3 — Empirical CV/ML evaluation benchmark
└── intelligence/          # Member 4 — Temporal Freshness, Append-Only History, Comparison &
                           #            Human Reconciliation, Recommendations, Voice STT & Adapters
```

### Module Highlights

1. **Member 1 — Mobile Frontend (`mobile/`)**
   - All **22 screens** built with React Native, Expo, TypeScript, React Navigation, and React Native Paper (Splash, Onboarding, Auth, Home Dashboard, Household RBAC, Camera Capture, Image Preview, YOLO Bounding Boxes, Batch Confirmation, Hierarchical Location Tree, Inventory, Object Details, Text/Image/Voice Search, Search Results, Location History, Storage Comparison, Recommendations, Profile, Settings).
   - Unified `IApiService` contract (`mobile/src/services/api/realApi.ts`) aligned 1-to-1 with FastAPI routes.

2. **Member 2 — FastAPI Backend & Database (`backend/`)**
   - 9 core relational tables (`users`, `households`, `household_members`, `locations`, `objects`, `object_images`, `location_observations`, `search_events`, `object_associations`) + `revoked_tokens` with Alembic migrations (`alembic/versions/0001_initial_schema.py`) and PostgreSQL init script (`scripts/init_db.sql`).
   - Supabase Auth + local JWT/bcrypt fallback, Supabase Storage + local `/uploads` dev adapter, strict 4-tier household RBAC (`owner`, `admin`, `member`, `viewer`) and tenant isolation.
   - Interactive Swagger UI at `/docs` and ReDoc at `/redoc`.

3. **Member 3 — Computer Vision & ML (`backend/app/ml/`)**
   - **YOLO (`yolov8n.pt`)** multi-object detection & crop extraction.
   - **CLIP (`openai/clip-vit-base-patch32`)** image-to-image and cross-modal text-to-image retrieval.
   - **Sentence Transformers (`all-MiniLM-L6-v2`)** semantic text retrieval.
   - **Persistent FAISS (`IndexIDMap2(IndexFlatIP)`)** with atomic disk persistence and household isolation.
   - **EasyOCR** document extraction with automatic PII/financial redaction.
   - **Hungarian bipartite visual change detector** (`app/ml/comparison/change_detector.py`).

4. **Member 4 — Intelligence, Voice & Full-Stack Integration (`intelligence/` + `backend/app/ml/intelligence_bridge.py`)**
   - **Location Freshness Engine**: transparent, configurable temporal freshness scoring with honest non-guarantee disclaimers — delegated directly from `backend/app/services/freshness_service.py`.
   - **Append-Only Location History**: immutable timestamped observation trails preserving every move.
   - **Inventory Change Detection & Human-Confirmed Reconciliation**: never auto-deletes or auto-moves items; requires explicit user confirmation.
   - **Evidence-Based Recommendations**: strictly driven by household co-location, historical co-location, and co-search sessions.
   - **Decoupled Voice Search & STT**: swappable pretrained STT providers (`faster-whisper`, `openai-whisper`, `SpeechRecognition`), spoken query filler normalization, and document-intent detection wired into `POST /api/v1/ai/search/voice` and `ml_registry.stt`.

---

## Quick Start (Full Integrated System)

### 1. Start the Unified FastAPI Backend (Members 2 + 3 + 4)

```powershell
cd backend
copy .env.example .env
pip install -r requirements.txt

# Optional: Install Member 3 CV/ML stack (CPU PyTorch + YOLO + CLIP + ST + FAISS + EasyOCR)
# pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
# pip install -r requirements-ml.txt

# Optional: Install a local STT provider for live audio transcription (Member 4)
# pip install faster-whisper

alembic upgrade head
python -m scripts.seed_sample_data
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- **Swagger API Docs**: `http://localhost:8000/docs`
- **Health & Loaded Models**: `http://localhost:8000/api/v1/health`

### 2. Start the Mobile Application (Member 1)

```powershell
cd mobile
copy .env.example .env
npm install --legacy-peer-deps
npm start          # Expo Go QR code (or: npm run web / npm run android / npm run ios)
```

> By default `mobile/.env.example` sets `EXPO_PUBLIC_USE_MOCK_API=false` to connect directly to the live FastAPI backend at `http://localhost:8000/api/v1` (changeable anytime in **Profile → Settings**).

### 3. Run Standalone Member 4 Intelligence Service (Optional)

```powershell
cd intelligence
python main.py --demo
uvicorn main:app --reload --port 8001
```

---

## Running All Automated Test Suites

```powershell
# 1. Backend + ML + Cross-Member Full-Stack E2E Tests (Members 2 + 3 + 4)
cd backend
python -m pytest

# 2. Standalone Intelligence Module Tests (Member 4)
cd ..\intelligence
python -m pytest

# 3. Mobile Frontend TypeScript Check & Jest Suite (Member 1)
cd ..\mobile
npm run typecheck
npm test
```

See [intelligence/reports/final_test_report.md](intelligence/reports/final_test_report.md) for the complete end-to-end verification metrics, API latencies, retrieval accuracy, and Member 3 CV/ML benchmarks.
