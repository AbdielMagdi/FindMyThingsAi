# FindMyThings AI — Final Integration & Intelligence Test Report (Member 4)

**Generated At**: `2026-12-10T10:52:41.185114Z`  
**Workflow Success Rate**: **8/8 (100.0%)**

## 1. End-to-End Workflow Results & API Latency

| # | Workflow Scenario | Status | Latency (ms) | Notes |
|---|---|---|---|---|
| 1 | Register multiple objects | PASS | 0.17 | Verified |
| 2 | Text search retrieval | PASS | 29.34 | Top-1 Accuracy: 100.0% |
| 3 | Reference image search (CLIP adapter) | PASS | 0.21 | Top-1 Accuracy: 100.0% |
| 4 | Voice search (STT + semantic query) | PASS | 5.36 | Top-1 Accuracy: 100.0% |
| 5 | Retrieve last recorded location & freshness | PASS | 10.99 | Verified |
| 6 | Compare old vs new storage scan | PASS | 9.78 | Verified |
| 7 | Confirm object movements & additions | PASS | 5.72 | Verified |
| 8 | Recommend evidence-backed related objects | PASS | 7.57 | Verified |

## 2. Member 4 Retrieval & Intelligence Accuracy

- **Text Search Top-1 Accuracy**: 100.0% (5/5)
- **Reference Image Search Top-1 Accuracy (CLIP Adapter)**: 100.0% (4/4)
- **Voice Search Top-1 Accuracy (STT + Query Normalization)**: 100.0% (5/5)
- **Auto-Deletion Safety Policy**: 100% enforced (`auto_applied=False`, human confirmation required)
- **Zero-Evidence Recommendation Guard**: 100% enforced (zero arbitrary suggestions)

## 3. Member 3 Pretrained CV/ML Benchmark Reference (`backend/ml_eval/evaluation_report.json`)

- **YOLO (`yolov8n.pt`) Expected-Object Hit Rate**: 100.0% (avg 104.88 ms/image)
- **CLIP Image-to-Image Recall@1**: 100.0%
- **CLIP Text-to-Image Recall@1**: 85.0%
- **Sentence Transformers Semantic Recall@1**: 95.0%
- **EasyOCR Keyword & PII Redaction Recall**: 100.0% / 100.0%
