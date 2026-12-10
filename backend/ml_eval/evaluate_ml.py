"""End-to-end evaluation benchmark for FindMyThings AI Member 3 ML modules.

Evaluates REAL pretrained models (zero mocked outputs):
1. YOLO object detection + bounding boxes + crop extraction
2. CLIP image embeddings + FAISS persistence + Image-to-Image retrieval (Recall@1, Recall@3, MRR)
3. CLIP Text-to-Image semantic retrieval + Sentence Transformers text retrieval (Recall@1, Recall@3, MRR)
4. EasyOCR document text extraction + document type classification + sensitive PII redaction
5. Visual inventory change detection (before/after shelf scene matching)
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import time
from typing import Any

from PIL import Image, ImageEnhance

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.comparison.change_detector import VisualChangeDetector
from app.ml.detection.crop_utils import encode_pil_image, extract_crop_bytes, load_pil_image
from app.ml.detection.yolo_detector import YOLOObjectDetector
from app.ml.embeddings.clip_embedder import CLIPEmbedder
from app.ml.embeddings.text_embedder import (
    SentenceTransformerEmbedder,
    build_object_semantic_text,
)
from app.ml.ocr.easyocr_extractor import EasyOCRExtractor
from app.ml.search.faiss_store import FAISSVectorStore
from app.ml.search.retrieval import MultimodalRetriever
from ml_eval.prepare_dataset import DATASET_DIR, EVAL_DIR, prepare_dataset


def _make_augmented_query_variant(image_path: Path) -> bytes:
    """Create a realistic query photo variant (slight crop + brightness shift) for image-to-image eval."""
    img = load_pil_image(image_path.read_bytes())
    w, h = img.size
    cropped = img.crop((int(w * 0.06), int(h * 0.06), int(w * 0.94), int(h * 0.94)))
    adjusted = ImageEnhance.Brightness(cropped).enhance(1.12)
    return encode_pil_image(adjusted, image_format="JPEG", quality=85)


def evaluate_all() -> dict[str, Any]:
    manifest_path = DATASET_DIR / "manifest.json"
    if not manifest_path.is_file():
        manifest = prepare_dataset()
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    household_images = manifest.get("household_images", [])
    documents = manifest.get("documents", [])
    scene = manifest.get("comparison_scene")

    if not household_images:
        raise RuntimeError("No household images available in dataset/manifest.json.")

    print("=== Initializing Pretrained Member 3 Models ===")
    detector = YOLOObjectDetector(eager_load=True)
    clip_embedder = CLIPEmbedder(eager_load=True)
    text_embedder = SentenceTransformerEmbedder(eager_load=True)
    ocr_extractor = EasyOCRExtractor(eager_load=True)

    # ------------------------------------------------------------------
    # 1. YOLO Detection & Crop Extraction Evaluation
    # ------------------------------------------------------------------
    print("\n[1/5] Evaluating YOLO Multi-Object Detection & Crop Extraction...")
    det_records: list[dict[str, Any]] = []
    total_detections = 0
    total_crops_valid = 0
    images_with_expected_hit = 0
    latencies_ms: list[float] = []

    for item in household_images:
        img_path = DATASET_DIR / item["relative_path"]
        res = detector.detect(img_path, conf_threshold=0.25)
        latencies_ms.append(res["inference_time_ms"])
        detected_raw = [d["raw_label"] for d in res["detections"]]
        expected_set = {lbl.lower() for lbl in item.get("expected_labels", [])}
        matched_expected = sorted(expected_set & set(detected_raw))
        if matched_expected:
            images_with_expected_hit += 1

        # Verify crop extraction for every detected object
        crops = detector.extract_crops(img_path, res["detections"])
        for cbytes in crops.values():
            if len(cbytes) > 100:
                total_crops_valid += 1
        total_detections += len(res["detections"])

        det_records.append(
            {
                "id": item["id"],
                "filename": item["filename"],
                "detected_count": len(res["detections"]),
                "detected_labels": detected_raw[:8],
                "matched_expected_labels": matched_expected,
                "inference_time_ms": res["inference_time_ms"],
            }
        )

    detection_summary = {
        "model_name": detector.model_name,
        "images_evaluated": len(household_images),
        "total_objects_detected": total_detections,
        "valid_crops_extracted": total_crops_valid,
        "expected_object_hit_rate": round(images_with_expected_hit / len(household_images), 4),
        "avg_inference_ms": round(sum(latencies_ms) / max(1, len(latencies_ms)), 2),
        "per_image": det_records,
    }

    # ------------------------------------------------------------------
    # 2 & 3. CLIP + Sentence Transformers + Persistent FAISS Retrieval
    # ------------------------------------------------------------------
    print("[2/5] Building Persistent FAISS Index (CLIP Image + Sentence-Transformer Text)...")
    with tempfile.TemporaryDirectory(prefix="fmt_eval_faiss_") as tmp_dir:
        store = FAISSVectorStore(
            index_dir=tmp_dir,
            image_dim=clip_embedder.dimension,
            text_dim=text_embedder.dimension,
        )
        retriever = MultimodalRetriever(
            vector_store=store,
            clip_embedder=clip_embedder,
            text_embedder=text_embedder,
        )

        household_id = "eval-household-001"
        for item in household_images:
            img_path = DATASET_DIR / item["relative_path"]
            retriever.index_object_image(
                object_id=item["id"],
                household_id=household_id,
                image_input=img_path,
                extra={"name": item["name"]},
            )
            doc_text = build_object_semantic_text(
                name=item["name"],
                category=item["category"],
                tags=item.get("expected_labels", []),
                location_path=item.get("location"),
            )
            retriever.index_object_text(
                object_id=item["id"],
                household_id=household_id,
                text=doc_text,
            )

        store.save_all()

        # Reload fresh FAISSVectorStore from disk to verify persistence & ID integrity
        reloaded_store = FAISSVectorStore(index_dir=tmp_dir)
        persistence_ok = (
            reloaded_store.image_index.total_objects == len(household_images)
            and reloaded_store.text_index.total_objects == len(household_images)
        )
        eval_retriever = MultimodalRetriever(
            vector_store=reloaded_store,
            clip_embedder=clip_embedder,
            text_embedder=text_embedder,
        )

        print("[3/5] Evaluating Image-to-Image, Text-to-Image (CLIP), and Semantic Text Retrieval...")
        # Image-to-Image evaluation (query = augmented/cropped variant of each household image)
        i2i_r1, i2i_r3, i2i_mrr = 0, 0, 0.0
        for item in household_images:
            query_bytes = _make_augmented_query_variant(DATASET_DIR / item["relative_path"])
            out = eval_retriever.search_image_to_image(
                household_id=household_id, image_input=query_bytes, top_k=5, min_score=0.0
            )
            ranked_ids = [r["object_id"] for r in out["results"]]
            if item["id"] in ranked_ids:
                rank = ranked_ids.index(item["id"]) + 1
                if rank == 1:
                    i2i_r1 += 1
                if rank <= 3:
                    i2i_r3 += 1
                i2i_mrr += 1.0 / rank

        n_i2i = len(household_images)
        i2i_metrics = {
            "queries": n_i2i,
            "recall_at_1": round(i2i_r1 / n_i2i, 4),
            "recall_at_3": round(i2i_r3 / n_i2i, 4),
            "mrr": round(i2i_mrr / n_i2i, 4),
        }

        # Text-to-Image (CLIP cross-modal) & Text-to-Text (Sentence Transformers)
        t2i_r1, t2i_r3, t2i_mrr = 0, 0, 0.0
        t2t_r1, t2t_r3, t2t_mrr = 0, 0, 0.0
        n_text_queries = 0

        for item in household_images:
            for query in item.get("text_queries", []):
                n_text_queries += 1

                # CLIP Text-to-Image
                out_t2i = eval_retriever.search_text_to_image(
                    household_id=household_id, query=query, top_k=5, min_score=0.0
                )
                ids_t2i = [r["object_id"] for r in out_t2i["results"]]
                if item["id"] in ids_t2i:
                    rank = ids_t2i.index(item["id"]) + 1
                    if rank == 1:
                        t2i_r1 += 1
                    if rank <= 3:
                        t2i_r3 += 1
                    t2i_mrr += 1.0 / rank

                # Sentence Transformers Text-to-Text
                out_t2t = eval_retriever.search_text_semantic(
                    household_id=household_id,
                    query=query,
                    top_k=5,
                    min_score=0.0,
                    include_clip_text_to_image=False,
                )
                ids_t2t = [r["object_id"] for r in out_t2t["results"]]
                if item["id"] in ids_t2t:
                    rank = ids_t2t.index(item["id"]) + 1
                    if rank == 1:
                        t2t_r1 += 1
                    if rank <= 3:
                        t2t_r3 += 1
                    t2t_mrr += 1.0 / rank

        t2i_metrics = {
            "model_name": clip_embedder.model_name,
            "queries": n_text_queries,
            "recall_at_1": round(t2i_r1 / max(1, n_text_queries), 4),
            "recall_at_3": round(t2i_r3 / max(1, n_text_queries), 4),
            "mrr": round(t2i_mrr / max(1, n_text_queries), 4),
        }
        t2t_metrics = {
            "model_name": text_embedder.model_name,
            "queries": n_text_queries,
            "recall_at_1": round(t2t_r1 / max(1, n_text_queries), 4),
            "recall_at_3": round(t2t_r3 / max(1, n_text_queries), 4),
            "mrr": round(t2t_mrr / max(1, n_text_queries), 4),
        }

    # ------------------------------------------------------------------
    # 4. EasyOCR Document Extraction & Redaction Evaluation
    # ------------------------------------------------------------------
    print("[4/5] Evaluating EasyOCR Extraction, Document Classification & PII Redaction...")
    ocr_records: list[dict[str, Any]] = []
    kw_hits = 0
    kw_total = 0
    doc_type_correct = 0
    pii_hits = 0
    pii_total = 0

    for doc in documents:
        doc_path = DATASET_DIR / doc["relative_path"]
        out = ocr_extractor.extract_text(doc_path, redact_sensitive=True)
        extracted_lower = out["extracted_text"].lower()

        expected_kws = doc.get("expected_keywords", [])
        matched_kws = [kw for kw in expected_kws if kw.lower() in extracted_lower]
        kw_hits += len(matched_kws)
        kw_total += len(expected_kws)

        type_ok = out["document_type"] == doc["expected_type"]
        if type_ok:
            doc_type_correct += 1

        exp_pii = set(doc.get("expected_redacted_fields", []))
        got_pii = set(out["redacted_sensitive_fields"])
        pii_hits += len(exp_pii & got_pii)
        pii_total += len(exp_pii)

        ocr_records.append(
            {
                "id": doc["id"],
                "expected_type": doc["expected_type"],
                "predicted_type": out["document_type"],
                "confidence": out["confidence"],
                "matched_keywords": matched_kws,
                "redacted_fields": out["redacted_sensitive_fields"],
                "inference_time_ms": out["inference_time_ms"],
            }
        )

    ocr_summary = {
        "documents_evaluated": len(documents),
        "keyword_recall": round(kw_hits / max(1, kw_total), 4),
        "doc_type_accuracy": round(doc_type_correct / max(1, len(documents)), 4),
        "pii_redaction_recall": round(pii_hits / max(1, pii_total), 4),
        "per_document": ocr_records,
    }

    # ------------------------------------------------------------------
    # 5. Visual Change Detection Evaluation (Before vs After Scene)
    # ------------------------------------------------------------------
    print("[5/5] Evaluating Visual Inventory Change Detection (Before vs After Scene)...")
    change_summary: dict[str, Any] = {}
    if scene:
        comparator = VisualChangeDetector(
            detector=detector,
            clip_embedder=clip_embedder,
            text_embedder=text_embedder,
        )
        t0 = time.perf_counter()
        cmp_report = comparator.compare_two_images(
            before_image=DATASET_DIR / scene["before_image"],
            after_image=DATASET_DIR / scene["after_image"],
            location_id="eval-shelf",
            location_path="Home > Evaluation Shelf",
        )
        change_summary = {
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "summary": cmp_report["summary"],
            "items_count": len(cmp_report["items"]),
        }

    report = {
        "evaluated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "faiss_persistence_verified": persistence_ok,
        "yolo_detection": detection_summary,
        "image_to_image_retrieval": i2i_metrics,
        "text_to_image_retrieval": t2i_metrics,
        "text_to_text_retrieval": t2t_metrics,
        "easyocr": ocr_summary,
        "visual_change_detection": change_summary,
    }

    report_path = EVAL_DIR / "evaluation_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n================ MEMBER 3 ML EVALUATION SUMMARY ================")
    print(f"YOLO Expected-Object Hit Rate : {detection_summary['expected_object_hit_rate']:.2%} (avg {detection_summary['avg_inference_ms']} ms/img, {total_detections} detections, {total_crops_valid} crops)")
    print(f"FAISS Persistence Verified    : {persistence_ok}")
    print(f"CLIP Image-to-Image Retrieval : R@1={i2i_metrics['recall_at_1']:.2%}, R@3={i2i_metrics['recall_at_3']:.2%}, MRR={i2i_metrics['mrr']:.4f}")
    print(f"CLIP Text-to-Image Retrieval  : R@1={t2i_metrics['recall_at_1']:.2%}, R@3={t2i_metrics['recall_at_3']:.2%}, MRR={t2i_metrics['mrr']:.4f}")
    print(f"ST Semantic Text Retrieval    : R@1={t2t_metrics['recall_at_1']:.2%}, R@3={t2t_metrics['recall_at_3']:.2%}, MRR={t2t_metrics['mrr']:.4f}")
    print(f"EasyOCR Keyword Recall        : {ocr_summary['keyword_recall']:.2%} | DocType Acc: {ocr_summary['doc_type_accuracy']:.2%} | PII Redaction: {ocr_summary['pii_redaction_recall']:.2%}")
    if change_summary:
        print(f"Visual Change Detection       : {change_summary['summary']} ({change_summary['latency_ms']} ms)")
    print(f"Full JSON report written to   : {report_path}")
    return report


if __name__ == "__main__":
    evaluate_all()
