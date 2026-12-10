# FindMyThings AI — FastAPI Backend & Database (Member 2)

Production-style FastAPI + PostgreSQL + SQLAlchemy 2.0 + Alembic backend for **FindMyThings AI**, designed to integrate directly with the Member 1 React Native mobile app (`../mobile`) and Member 3 ML/CV modules (`app/ml/`).

## Features Implemented
- **Authentication & Authorization**: Supabase Auth integration + local JWT/bcrypt fallback (`AUTH_MODE=auto|supabase|local`), token revocation on logout, profile management, and strict 4-tier household RBAC (`owner`, `admin`, `member`, `viewer`).
- **Strict Household-Level Data Isolation**: Every household, location, inventory object, image, observation, search event, and recommendation query is enforced at both dependency and repository layers.
- **PostgreSQL Relational Schema (9 Core Entities + Migrations)**: `users`, `revoked_tokens`, `households`, `household_members`, `locations`, `objects`, `object_images`, `location_observations`, `search_events`, `object_associations` managed with Alembic (`alembic/versions/0001_initial_schema.py`).
- **Hierarchical Storage Locations**: Arbitrary nesting (`Home → Room → Furniture → Shelf/Drawer`), cycle prevention, computed `full_path`, `object_count`, and safe delete protection.
- **Object CRUD & Supabase Storage**: JSON and `multipart/form-data` image registration, Supabase Storage upload/signed-URL/delete adapter (with local `/uploads` dev adapter), never storing image binaries in PostgreSQL.
- **Temporal Intelligence & Recommendations**: Append-only `LocationObservation` history, honest freshness calculation with non-guarantee disclaimers, `SearchEvent` logging, evidence-based co-location/co-search `ObjectAssociation` engine, safe human-in-the-loop `confirm-changes`, and `/dashboard` aggregation.
- **Swagger / OpenAPI**: Interactive documentation at `/docs` and ReDoc at `/redoc`, plus coordinated contracts in `docs/api_contracts.md`.

---

## Quick Start

### 1. Create Virtual Environment & Install Dependencies
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment
```powershell
copy .env.example .env
```
- **Zero-config local dev**: Default `.env.example` works out of the box with local SQLite (`findmythings_dev.db`), local JWT auth, and local `./uploads` storage.
- **Production PostgreSQL + Supabase**:
  1. Run `scripts/init_db.sql` extensions on PostgreSQL.
  2. Set `DATABASE_URL=postgresql+psycopg://postgres:<password>@localhost:5432/findmythings`.
  3. Set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, and `SUPABASE_STORAGE_BUCKET`.

### 3. Run Alembic Migrations & Optional Sample Seed
```powershell
alembic upgrade head
python -m scripts.seed_sample_data
```

### 4. Start the FastAPI Server
```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- **Swagger UI**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/api/v1/health

### 5. Connect the Mobile Frontend
In `../mobile/.env`, set:
```env
EXPO_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
EXPO_PUBLIC_USE_MOCK_API=false
```
(Or toggle off **Mock Mode** inside the mobile app under **Profile → Settings** and tap **Test `/health`**.)

### 6. Run Automated Tests
```powershell
pytest
```

---

## Member 3 — Computer Vision & ML Modules

Install the ML stack (CPU PyTorch + YOLO + CLIP + Sentence Transformers + FAISS + EasyOCR):

```powershell
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-ml.txt
```

Set `ML_AUTO_LOAD=true` in `.env` before starting `uvicorn` to enable live `/ai/detect`, `/ai/ocr`, `/ai/search/image`, `/ai/search/text-to-image`, `/intelligence/compare`, and persistent FAISS indexing.

Run the household evaluation benchmark:
```powershell
python -m ml_eval.prepare_dataset
python -m ml_eval.evaluate_ml
```

See [docs/ml_modules.md](docs/ml_modules.md) for complete ML architecture, persistence design, and API usage documentation.
