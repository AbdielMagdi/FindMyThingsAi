# FindMyThings AI — Intelligence & Integration Module (Member 4)

Independent, modular Python intelligence layer for **FindMyThings AI**, built in its own `intelligence/` directory without modifying Member 1 (`mobile/`), Member 2 (`backend/`), or Member 3 (`backend/app/ml/`) folders.

---

## Folder Structure

```text
intelligence/
├── app/
│   ├── schemas.py                      # Shared Pydantic v2 models aligned with Members 1, 2 & 3
│   ├── freshness/
│   │   ├── config.py                   # Configurable thresholds & weights (FreshnessConfig)
│   │   └── engine.py                   # Task 1: LocationFreshnessEngine
│   ├── history/
│   │   └── service.py                  # Task 2: Append-only LocationHistoryService
│   ├── comparison/
│   │   └── engine.py                   # Task 3: InventoryComparisonEngine & human reconciliation
│   ├── recommendations/
│   │   └── engine.py                   # Task 4: Evidence-based RelatedObjectRecommendationEngine
│   ├── voice/
│   │   ├── providers.py                # Task 5: STT providers (FasterWhisper, Whisper, SR, Mock)
│   │   └── service.py                  # Task 5: Decoupled VoiceSearchService
│   ├── services/
│   │   ├── intelligence_hub.py         # Unified orchestrator for Tasks 1–5
│   │   └── integration_adapters.py     # Task 6: Adapters for Member 1, Member 2, Member 3
│   └── utils/
│       ├── text_utils.py               # Tokenization, synonyms, cosine similarity
│       └── time_utils.py               # UTC timestamp helpers
├── sample_data/
│   ├── mock_inventory.json             # External household inventory, history & search fixture
│   ├── mock_comparison_scan.json       # External YOLO detection & shelf scan fixture
│   ├── mock_voice_queries.json         # External voice query fixture
│   └── sample_loader.py                # Loader kept strictly outside business logic
├── scripts/
│   └── generate_test_report.py         # Runs all 8 E2E scenarios -> reports/final_test_report.*
├── tests/
│   ├── test_freshness.py
│   ├── test_history.py
│   ├── test_comparison.py
│   ├── test_recommendations.py
│   ├── test_voice.py
│   └── test_integration_e2e.py
├── main.py                             # Standalone FastAPI REST server (/docs) + CLI --demo
├── pytest.ini
├── requirements.txt
└── README.md
```

---

## Implemented Capabilities (Tasks 1–7)

1. **Location Freshness Intelligence (`app/freshness/`)**
   - Transparent, configurable rules (`FreshnessConfig`) producing a `0–100` score, `last_verified_date`, `score_breakdown`, and status (`Recently Verified`, `Needs Verification`, `Possibly Moved`, `Outdated`).
   - Always includes an honest disclaimer and never claims an item is definitely physically present.

2. **Append-Only Location History (`app/history/`)**
   - Records every observation with timestamp, `observation_type`, and `confirmation_status`.
   - Never deletes or overwrites previous locations when an item moves.
   - Tracks last confirmed location separately from unconfirmed move reports.

3. **Visual Inventory Change Detection & Human Reconciliation (`app/comparison/`)**
   - Optimal 1-to-1 matching (`linear_sum_assignment` with pure-Python fallback) combining label/synonym similarity, visual embeddings, and bounding-box overlap.
   - Identifies `unchanged`, `added`, `missing`, and cross-location `possibly_moved` items.
   - **Never** auto-deletes or auto-moves items; changes are applied only via `reconcile()` with explicit user decisions (`confirm_add`, `mark_possibly_moved`, `confirm_moved`, `keep_present`, `archive`, `ignore`).

4. **Evidence-Based Related Object Recommendations (`app/recommendations/`)**
   - Recommends related objects strictly from recorded household evidence:
     1. Current co-location
     2. Historical co-location (from past confirmed location observations)
     3. Co-search patterns within a configurable session window
   - Enforces strict household isolation and never fabricates recommendations when supporting data is absent.

5. **Decoupled Voice Search (`app/voice/`)**
   - Swappable `STTProvider` protocol (`FasterWhisperSTTProvider`, `OpenAIWhisperSTTProvider`, `SpeechRecognitionSTTProvider`, and opt-in `MockSTTProvider`).
   - Cleans conversational filler words (`"Um, hey, where is my USB-C charger?"` → `"usb-c charger"`), classifies document vs. object intent, and prepares a `SemanticSearchPayload` decoupled from Member 3's semantic search engine.
   - Includes `BackendSpeechToTextAdapter` matching Member 2's `app.ml.interfaces.SpeechToTextProtocol` so Member 2 can bind `ml_registry.stt` in one line.

6. **Cross-Member Integration Adapters (`app/services/integration_adapters.py`)**
   - `Member3MLAdapter`: ingests Member 3 YOLO detection JSON and CLIP/FAISS vector hits.
   - `Member2BackendAdapter`: serializes `FreshnessReport`, `LocationObservationOut`, `ConfirmChangesRequest`, and provides `ml_registry.stt`.
   - `Member1MobileAdapter`: serializes `SearchResponse`, `ComparisonReport`, and `ObjectAssociation[]` matching `mobile/src/types/api.ts`.

---

## Expected JSON Input / Output Contracts

### 1. Freshness Evaluation (`POST /api/v1/intelligence/freshness/evaluate`)
Input:
```json
{
  "object_id": "obj-laptop-001",
  "last_confirmed_at": "2026-12-09T10:00:00Z",
  "latest_observation_at": "2026-12-09T10:00:00Z",
  "newer_location_image_exists": false,
  "redetected_in_newer_photo": false,
  "user_reported_moved": false
}
```
Output:
```json
{
  "object_id": "obj-laptop-001",
  "score": 98,
  "status": "recently_verified",
  "label": "Recently Verified",
  "disclaimer": "Last recorded location was recently verified, though household items can be moved at any time; physical presence is not guaranteed.",
  "last_verified_at": "2026-12-09T10:00:00Z",
  "last_verified_date": "2026-12-09"
}
```

### 2. Storage Comparison (`POST /api/v1/intelligence/compare`)
Accepts either normalized `detections[]` or Member 3's raw `yolo_detection_response` JSON and returns `ComparisonReport` with `auto_applied: false` and explicit `recommended_actions` per item.

### 3. Voice Search (`POST /api/v1/voice/search`)
Accepts `multipart/form-data` (`household_id`, `audio` file and/or fallback `transcript`) and returns `transcription`, `search_payload` (ready for Member 3), ranked `results`, and evidence-based `recommendations`.

---

## Quick Start & Testing

```powershell
cd intelligence

# 1. Run standalone CLI demo
python main.py --demo

# 2. Run standalone FastAPI server (Swagger UI at http://localhost:8001/docs)
uvicorn main:app --reload --port 8001

# 3. Run unit & integration test suite
pytest

# 4. Generate end-to-end test report (JSON + Markdown)
python scripts/generate_test_report.py
```

---

## Wiring Member 4 STT into Member 2's FastAPI Backend (Integration Step)

When integrating all 4 members together, Member 2 can attach Member 4's Speech-to-Text provider into `backend/app/ml/registry.py` without rewriting any routes:

```python
from app.voice import create_best_available_stt_provider, BackendSpeechToTextAdapter

provider = create_best_available_stt_provider()
if provider is not None:
    ml_registry.stt = BackendSpeechToTextAdapter(provider)
```
