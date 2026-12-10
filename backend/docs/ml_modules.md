# FindMyThings AI — Computer Vision & Machine Learning Modules (Member 3)

This document covers the architecture, model dependencies, installation, standalone inference APIs, FastAPI integration, FAISS persistence guarantees, and empirical evaluation of the **Member 3** computer vision and machine learning stack.

---

## 1. Module Architecture (`backend/app/ml/`)

All ML components are implemented as independent, reusable Python modules under `backend/app/ml/`, plugged cleanly into the FastAPI backend through `app.ml.registry.ml_registry` and `app.ml.service.MLApplicationService`:

```
backend/app/ml/
├── config.py                     # MLSettings (.env configuration & auto CPU/CUDA/MPS device selection)
├── interfaces.py                 # Structural Protocols shared with Member 2 backend routes
├── registry.py                   # Runtime MLRegistry singleton + /health model status reporting
├── loader.py                     # Safe pretrained model bootstrapper (no fake fallbacks if missing)
├── service.py                    # FastAPI-compatible service facade & auto-indexing hooks
├── detection/
│   ├── categories.py             # COCO class -> household category taxonomy & synonym table
│   ├── crop_utils.py             # Normalized/pixel bbox helpers, IoU, padded crop extraction
│   └── yolo_detector.py          # Ultralytics YOLO multi-object detector
├── embeddings/
│   ├── clip_embedder.py          # Pretrained CLIP image + cross-modal text encoder (512-dim L2)
│   └── text_embedder.py          # Pretrained Sentence Transformers text encoder (384-dim L2)
├── search/
│   ├── faiss_store.py            # Persistent FAISS IndexIDMap2(IndexFlatIP) + atomic JSON ID ledger
│   └── retrieval.py              # Image-to-Image, Text-to-Image (CLIP), and Hybrid Semantic retrieval
├── ocr/
│   ├── redaction.py              # Sensitive PII/financial text redaction + document type classifier
│   └── easyocr_extractor.py      # Pretrained EasyOCR text extraction wrapper
└── comparison/
    └── change_detector.py        # Visual inventory comparison & Hungarian bipartite detection matching
```

---

## 2. Pretrained Models & Dependencies

| Capability | Library | Default Pretrained Model | Vector Dim / Output |
|---|---|---|---|
| Multi-Object Detection | `ultralytics` | `yolov8n.pt` (COCO 80 classes) | Normalized bboxes, labels, confidences, crops |
| Image & Text-to-Image Embeddings | `transformers` (`CLIPModel`) | `openai/clip-vit-base-patch32` | 512-dim L2-normalized float32 |
| Semantic Text Embeddings | `sentence-transformers` | `sentence-transformers/all-MiniLM-L6-v2` | 384-dim L2-normalized float32 |
| Vector Similarity Search | `faiss-cpu` | `IndexIDMap2(IndexFlatIP)` | Exact cosine similarity + atomic disk persistence |
| Document OCR | `easyocr` | English CRAFT + CRNN (`['en']`) | Text lines, confidences, document type, PII redaction |
| Visual Change Matching | `scipy` + YOLO + CLIP + ST | Hungarian (`linear_sum_assignment`) | `unchanged`, `added`, `missing`, `possibly_moved` |

### Installation (CPU-Only — Recommended for Standard Laptops)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 1. Core FastAPI backend dependencies
pip install -r requirements.txt

# 2. CPU PyTorch wheels (lightweight, avoids ~2.5 GB CUDA runtime)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu

# 3. Member 3 CV & ML dependencies
pip install -r requirements-ml.txt
```

### Installation (NVIDIA CUDA GPU)

Install the matching CUDA PyTorch build from https://pytorch.org/get-started/locally/, then run:
```powershell
pip install -r requirements.txt
pip install -r requirements-ml.txt
```

---

## 3. Running with FastAPI

Enable Member 3 ML auto-loading in `backend/.env`:
```env
ML_AUTO_LOAD=true
ML_DEVICE=auto
ML_FAISS_INDEX_DIR=./data/faiss_index
ML_MODELS_CACHE_DIR=./ml_cache
```

Start the FastAPI server:
```powershell
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify loaded models via `GET /api/v1/health`:
```json
{
  "status": "ok",
  "models_loaded": {
    "yolo": true,
    "clip": true,
    "sentence_transformers": true,
    "faiss": true,
    "easyocr": true,
    "stt": false
  }
}
```

### Exposed FastAPI ML Endpoints
- `POST /api/v1/ai/detect` — Multi-object YOLO detection, normalized bounding boxes, uploaded object crops (`cropped_image_url`), and optional `run_ocr=true` preview.
- `POST /api/v1/ai/ocr` — EasyOCR document text extraction with automatic sensitive field redaction (`credit_card`, `ssn`, `email`, `phone`, `bank_account`, `pin_or_cvv`, `national_id`) and document type classification (`warranty`, `receipt`, `bill`, `label`, `other`).
- `POST /api/v1/ai/embeddings/image` — Generate 512-dim CLIP image embedding.
- `POST /api/v1/ai/embeddings/text` — Generate 384-dim Sentence Transformer embedding.
- `POST /api/v1/ai/search/image` — Image-to-Image visual similarity search (CLIP + FAISS).
- `POST /api/v1/ai/search/text` — Hybrid keyword + Sentence Transformers semantic + CLIP text-to-image search.
- `POST /api/v1/ai/search/text-to-image` — Dedicated cross-modal CLIP text-to-image retrieval.
- `POST /api/v1/intelligence/compare` — Visual inventory change detection comparing a new storage-area scan against prior location objects (and cross-location household matches) without auto-deleting missing items.
- `POST /api/v1/ai/index/sync` — Synchronize/rebuild FAISS vectors for all active objects in a household.
- `GET /api/v1/ai/index/stats` — Inspect persisted FAISS vector counts, object counts, and dimensions.

---

## 4. Persistent FAISS Index & Object ID Integrity

`FAISSVectorStore` (`app/ml/search/faiss_store.py`) manages two independent persisted indexes:
- `clip_image.faiss` + `clip_image_meta.json` (512-dim CLIP image vectors)
- `st_text.faiss` + `st_text_meta.json` (384-dim Sentence Transformer metadata/OCR vectors)

Key integrity guarantees:
1. **Stable ID Mapping**: Each index wraps `faiss.IndexFlatIP` inside `faiss.IndexIDMap2`, assigning monotonic `int64` vector IDs linked in the JSON ledger to `(record_key, object_id, household_id)`.
2. **Clean Upserts & Removals**: Updating an object or image removes the previous `vector_id` via `remove_ids()` before inserting the replacement, preventing stale or ghost vectors.
3. **Strict Household Isolation**: All searches filter by `household_id` with automatic search-window expansion so objects from Household A can never appear in Household B's search results.
4. **Atomic Persistence**: Both `.faiss` binaries and `_meta.json` ledgers are written to `.tmp` files and atomically swapped via `os.replace()`. On startup, `load()` validates `index.ntotal == len(records)`.
5. **Automatic Inventory Sync**: `ObjectService` automatically upserts/removes FAISS vectors whenever objects are registered, updated, archived, deleted, or receive new photos.

---

## 5. Standalone Python Usage Examples

```python
from app.ml.detection import YOLOObjectDetector
from app.ml.embeddings import CLIPEmbedder, SentenceTransformerEmbedder
from app.ml.search import FAISSVectorStore, MultimodalRetriever
from app.ml.ocr import EasyOCRExtractor
from app.ml.comparison import VisualChangeDetector

# 1. YOLO Detection & Crop Extraction
detector = YOLOObjectDetector()
det_result = detector.detect("desk.jpg", include_crop_base64=False)
crops = detector.extract_crops("desk.jpg", det_result["detections"])

# 2. CLIP + Sentence Transformers + Persistent FAISS
clip = CLIPEmbedder()
text_emb = SentenceTransformerEmbedder()
store = FAISSVectorStore(index_dir="./data/faiss_index")
retriever = MultimodalRetriever(vector_store=store, clip_embedder=clip, text_embedder=text_emb)

retriever.index_object_image(object_id="obj-1", household_id="hh-1", image_input="mug.jpg")
retriever.index_object_text(object_id="obj-1", household_id="hh-1", text="Red ceramic coffee mug on kitchen shelf")

img_hits = retriever.search_image_to_image(household_id="hh-1", image_input="query_mug.jpg")
t2i_hits = retriever.search_text_to_image(household_id="hh-1", query="red coffee mug")
sem_hits = retriever.search_text_semantic(household_id="hh-1", query="where is my coffee cup?")

# 3. EasyOCR Document Extraction with PII Redaction
ocr = EasyOCRExtractor()
ocr_result = ocr.extract_text("warranty_card.png", redact_sensitive=True)

# 4. Visual Change Detection (Before vs After Photo)
comparator = VisualChangeDetector(detector=detector, clip_embedder=clip, text_embedder=text_emb)
diff = comparator.compare_two_images(before_image="shelf_before.jpg", after_image="shelf_after.jpg")
```

---

## 6. Evaluation Benchmark & Empirical Results

To download the small household dataset and run the full pretrained evaluation suite:

```powershell
cd backend
.\.venv\Scripts\python.exe -m ml_eval.prepare_dataset
.\.venv\Scripts\python.exe -m ml_eval.evaluate_ml
```

Results are written to `backend/ml_eval/evaluation_report.json`.

### Verified CPU Benchmark Summary (10 Household Photos, 4 Document Scans, Before/After Shelf Scene)

| Module / Task | Pretrained Model | Key Metrics |
|---|---|---|
| Multi-Object Detection & Crops | `yolov8n.pt` | **100.0%** expected-object hit rate (55 detections, 55 valid crops, avg **104.88 ms/img**) |
| Persistent FAISS Index | `faiss-cpu` (`IndexIDMap2` + `IndexFlatIP`) | Disk save & reload integrity **verified (`true`)**, strict household isolation |
| Image-to-Image Retrieval | `openai/clip-vit-base-patch32` + FAISS | **Recall@1 = 100.0%**, **Recall@3 = 100.0%**, **MRR = 1.0000** (10 queries) |
| Text-to-Image Semantic Retrieval | `openai/clip-vit-base-patch32` + FAISS | **Recall@1 = 85.0%**, **Recall@3 = 95.0%**, **MRR = 0.8958** (20 queries) |
| Semantic Text Retrieval | `sentence-transformers/all-MiniLM-L6-v2` + FAISS | **Recall@1 = 95.0%**, **Recall@3 = 100.0%**, **MRR = 0.9750** (20 queries) |
| Document OCR & Privacy Redaction | `easyocr` (`['en']`) | **100.0%** keyword recall, **100.0%** doc-type accuracy, **100.0%** PII redaction recall |
| Visual Change Detection | YOLO + CLIP + ST + Hungarian Matching | Before/After shelf diff: **5 unchanged, 5 added, 7 missing** (zero auto-deletions) |
