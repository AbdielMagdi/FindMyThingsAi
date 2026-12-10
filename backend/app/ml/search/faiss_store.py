"""Persistent FAISS vector index store with strict object_id & household_id mapping (Member 3)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import threading
from typing import Any

import numpy as np

from app.ml.config import get_ml_settings


def _normalize_vector(vector: list[float] | np.ndarray) -> np.ndarray:
    arr = np.asarray(vector, dtype=np.float32).reshape(-1)
    if arr.size == 0:
        raise ValueError("Vector cannot be empty.")
    norm = float(np.linalg.norm(arr))
    if norm == 0.0:
        raise ValueError("Zero-norm vector cannot be indexed or searched.")
    return (arr / norm).astype(np.float32)


@dataclass
class VectorRecord:
    """Metadata linking an internal FAISS int64 ID back to a household inventory object."""

    vector_id: int
    record_key: str
    object_id: str
    household_id: str
    extra: dict[str, Any] = field(default_factory=dict)
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "vector_id": self.vector_id,
            "record_key": self.record_key,
            "object_id": self.object_id,
            "household_id": self.household_id,
            "extra": self.extra,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VectorRecord":
        return cls(
            vector_id=int(data["vector_id"]),
            record_key=str(data["record_key"]),
            object_id=str(data["object_id"]),
            household_id=str(data["household_id"]),
            extra=dict(data.get("extra") or {}),
            updated_at=str(data.get("updated_at") or datetime.now(timezone.utc).isoformat()),
        )


class PersistentFAISSIndex:
    """Single named FAISS IndexIDMap2(IndexFlatIP) with atomic persistence & object ID ledger."""

    def __init__(
        self,
        name: str,
        index_dir: str | Path,
        dimension: int | None = None,
        *,
        auto_persist: bool = True,
    ) -> None:
        self.name = name
        self.index_dir = Path(index_dir)
        self.auto_persist = auto_persist
        self._dimension: int | None = dimension
        self._index: Any = None
        self._next_vector_id: int = 1
        self._records_by_vid: dict[int, VectorRecord] = {}
        self._vid_by_key: dict[str, int] = {}
        self._vids_by_object: dict[str, set[int]] = {}
        self._lock = threading.RLock()

        self.index_dir.mkdir(parents=True, exist_ok=True)
        if self.faiss_file.exists() and self.meta_file.exists():
            self.load()
        elif dimension is not None:
            self._init_empty_index(dimension)

    @property
    def faiss_file(self) -> Path:
        return self.index_dir / f"{self.name}.faiss"

    @property
    def meta_file(self) -> Path:
        return self.index_dir / f"{self.name}_meta.json"

    @property
    def dimension(self) -> int | None:
        return self._dimension

    @property
    def total_vectors(self) -> int:
        with self._lock:
            return int(self._index.ntotal) if self._index is not None else 0

    @property
    def total_objects(self) -> int:
        with self._lock:
            return len(self._vids_by_object)

    def _require_faiss(self) -> Any:
        try:
            import faiss
        except ImportError as exc:
            raise RuntimeError(
                "faiss-cpu is not installed. Run: pip install -r requirements-ml.txt"
            ) from exc
        return faiss

    def _init_empty_index(self, dimension: int) -> None:
        faiss = self._require_faiss()
        base = faiss.IndexFlatIP(dimension)
        self._index = faiss.IndexIDMap2(base)
        self._dimension = dimension
        self._next_vector_id = 1
        self._records_by_vid.clear()
        self._vid_by_key.clear()
        self._vids_by_object.clear()

    def upsert(
        self,
        *,
        object_id: str,
        household_id: str,
        vector: list[float] | np.ndarray,
        record_key: str | None = None,
        extra: dict[str, Any] | None = None,
        persist: bool | None = None,
    ) -> int:
        """Insert or replace a vector while keeping object_id association exact."""
        vec = _normalize_vector(vector)
        dim = int(vec.shape[0])
        key = (record_key or object_id).strip()
        if not key:
            raise ValueError("record_key/object_id cannot be empty.")

        with self._lock:
            if self._index is None:
                self._init_empty_index(dim)
            elif self._dimension != dim:
                raise ValueError(
                    f"Vector dimension mismatch for index '{self.name}': "
                    f"expected {self._dimension}, got {dim}."
                )

            # Remove previous vector if updating the same record_key
            old_vid = self._vid_by_key.get(key)
            if old_vid is not None:
                self._remove_vector_ids_unlocked([old_vid])

            vid = self._next_vector_id
            self._next_vector_id += 1

            vec_2d = np.ascontiguousarray(vec.reshape(1, dim), dtype=np.float32)
            ids_arr = np.asarray([vid], dtype=np.int64)
            self._index.add_with_ids(vec_2d, ids_arr)

            rec = VectorRecord(
                vector_id=vid,
                record_key=key,
                object_id=object_id,
                household_id=household_id,
                extra=dict(extra or {}),
            )
            self._records_by_vid[vid] = rec
            self._vid_by_key[key] = vid
            self._vids_by_object.setdefault(object_id, set()).add(vid)

            should_persist = self.auto_persist if persist is None else persist
            if should_persist:
                self.save()
            return vid

    def remove_object(self, object_id: str, *, persist: bool | None = None) -> int:
        """Remove every vector associated with `object_id`. Returns removed count."""
        with self._lock:
            vids = list(self._vids_by_object.get(object_id, ()))
            if not vids:
                return 0
            removed = self._remove_vector_ids_unlocked(vids)
            should_persist = self.auto_persist if persist is None else persist
            if should_persist:
                self.save()
            return removed

    def remove_key(self, record_key: str, *, persist: bool | None = None) -> bool:
        """Remove a single vector by its unique record_key."""
        with self._lock:
            vid = self._vid_by_key.get(record_key)
            if vid is None:
                return False
            self._remove_vector_ids_unlocked([vid])
            should_persist = self.auto_persist if persist is None else persist
            if should_persist:
                self.save()
            return True

    def _remove_vector_ids_unlocked(self, vids: list[int]) -> int:
        if not vids or self._index is None:
            return 0
        arr = np.asarray(vids, dtype=np.int64)
        self._index.remove_ids(arr)
        removed = 0
        for vid in vids:
            rec = self._records_by_vid.pop(vid, None)
            if rec is None:
                continue
            removed += 1
            if self._vid_by_key.get(rec.record_key) == vid:
                del self._vid_by_key[rec.record_key]
            obj_set = self._vids_by_object.get(rec.object_id)
            if obj_set is not None:
                obj_set.discard(vid)
                if not obj_set:
                    del self._vids_by_object[rec.object_id]
        return removed

    def get_object_vector(self, object_id: str) -> list[float] | None:
        """Reconstruct the stored normalized vector for `object_id` (mean if multi-image)."""
        with self._lock:
            if self._index is None:
                return None
            vids = sorted(self._vids_by_object.get(object_id, ()))
            if not vids:
                return None
            vectors: list[np.ndarray] = []
            for vid in vids:
                try:
                    vec = self._index.reconstruct(int(vid))
                    vectors.append(np.asarray(vec, dtype=np.float32))
                except Exception:
                    continue
            if not vectors:
                return None
            mean_vec = np.mean(np.stack(vectors, axis=0), axis=0)
            return _normalize_vector(mean_vec).tolist()

    def search(
        self,
        *,
        household_id: str | None,
        query_vector: list[float] | np.ndarray,
        top_k: int = 10,
        min_score: float = 0.0,
        exclude_object_ids: set[str] | None = None,
    ) -> list[tuple[str, float]]:
        """Return ranked `(object_id, similarity_score)` pairs strictly scoped to `household_id`."""
        if top_k <= 0:
            return []
        qvec = _normalize_vector(query_vector)

        with self._lock:
            if self._index is None or self._index.ntotal == 0:
                return []
            if self._dimension is not None and qvec.shape[0] != self._dimension:
                raise ValueError(
                    f"Query dimension mismatch for index '{self.name}': "
                    f"expected {self._dimension}, got {qvec.shape[0]}."
                )

            ntotal = int(self._index.ntotal)
            q2d = np.ascontiguousarray(qvec.reshape(1, qvec.shape[0]), dtype=np.float32)

            # Expand search window when filtering by household_id so we never truncate valid matches
            search_k = min(ntotal, max(top_k * 8, 64))
            best_by_object = self._collect_filtered_hits(
                q2d,
                search_k=search_k,
                household_id=household_id,
                min_score=min_score,
                exclude_object_ids=exclude_object_ids,
            )

            if len(best_by_object) < top_k and search_k < ntotal:
                best_by_object = self._collect_filtered_hits(
                    q2d,
                    search_k=ntotal,
                    household_id=household_id,
                    min_score=min_score,
                    exclude_object_ids=exclude_object_ids,
                )

        ranked = sorted(best_by_object.items(), key=lambda pair: pair[1], reverse=True)
        return ranked[:top_k]

    def _collect_filtered_hits(
        self,
        q2d: np.ndarray,
        *,
        search_k: int,
        household_id: str | None,
        min_score: float,
        exclude_object_ids: set[str] | None,
    ) -> dict[str, float]:
        scores, ids = self._index.search(q2d, search_k)
        best_by_object: dict[str, float] = {}
        for raw_score, raw_vid in zip(scores[0].tolist(), ids[0].tolist()):
            if raw_vid < 0:
                continue
            rec = self._records_by_vid.get(int(raw_vid))
            if rec is None:
                continue
            if household_id is not None and rec.household_id != household_id:
                continue
            if exclude_object_ids and rec.object_id in exclude_object_ids:
                continue
            sim = max(0.0, min(1.0, float(raw_score)))
            if sim < min_score:
                continue
            prev = best_by_object.get(rec.object_id)
            if prev is None or sim > prev:
                best_by_object[rec.object_id] = round(sim, 4)
        return best_by_object

    def save(self) -> None:
        """Atomically persist FAISS binary index and JSON object-ID ledger to disk."""
        faiss = self._require_faiss()
        with self._lock:
            self.index_dir.mkdir(parents=True, exist_ok=True)
            if self._index is None:
                return

            tmp_faiss = self.faiss_file.with_suffix(".faiss.tmp")
            tmp_meta = self.meta_file.with_suffix(".json.tmp")

            faiss.write_index(self._index, str(tmp_faiss))
            payload = {
                "version": 1,
                "index_name": self.name,
                "dimension": self._dimension,
                "next_vector_id": self._next_vector_id,
                "records": [rec.to_dict() for rec in self._records_by_vid.values()],
            }
            tmp_meta.write_text(json.dumps(payload, indent=2), encoding="utf-8")

            os.replace(tmp_faiss, self.faiss_file)
            os.replace(tmp_meta, self.meta_file)

    def load(self) -> None:
        """Restore FAISS binary index and object-ID metadata ledger from disk."""
        faiss = self._require_faiss()
        with self._lock:
            if not self.faiss_file.exists() or not self.meta_file.exists():
                return
            loaded_index = faiss.read_index(str(self.faiss_file))
            meta = json.loads(self.meta_file.read_text(encoding="utf-8"))

            records_by_vid: dict[int, VectorRecord] = {}
            vid_by_key: dict[str, int] = {}
            vids_by_object: dict[str, set[int]] = {}
            for raw in meta.get("records", []):
                rec = VectorRecord.from_dict(raw)
                records_by_vid[rec.vector_id] = rec
                vid_by_key[rec.record_key] = rec.vector_id
                vids_by_object.setdefault(rec.object_id, set()).add(rec.vector_id)

            if int(loaded_index.ntotal) != len(records_by_vid):
                raise RuntimeError(
                    f"Corrupted FAISS persistence for '{self.name}': "
                    f"index has {loaded_index.ntotal} vectors but ledger has {len(records_by_vid)} records."
                )

            self._index = loaded_index
            self._dimension = int(meta.get("dimension") or loaded_index.d)
            self._next_vector_id = max(
                int(meta.get("next_vector_id", 1)),
                max(records_by_vid.keys(), default=0) + 1,
            )
            self._records_by_vid = records_by_vid
            self._vid_by_key = vid_by_key
            self._vids_by_object = vids_by_object

    def clear(self, *, persist: bool = True) -> None:
        """Remove all vectors and reset the ledger."""
        with self._lock:
            if self._dimension is not None:
                self._init_empty_index(self._dimension)
            else:
                self._index = None
                self._next_vector_id = 1
                self._records_by_vid.clear()
                self._vid_by_key.clear()
                self._vids_by_object.clear()
            if persist:
                if self._index is not None:
                    self.save()
                else:
                    self.faiss_file.unlink(missing_ok=True)
                    self.meta_file.unlink(missing_ok=True)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            households = {rec.household_id for rec in self._records_by_vid.values()}
            return {
                "name": self.name,
                "dimension": self._dimension,
                "total_vectors": self.total_vectors,
                "total_objects": self.total_objects,
                "households_indexed": len(households),
                "persisted": self.faiss_file.exists() and self.meta_file.exists(),
            }


class FAISSVectorStore:
    """Dual-index persistent FAISS store for CLIP image vectors and Sentence-Transformer text vectors.

    Implements `app.ml.interfaces.VectorSearchProtocol` directly.
    """

    def __init__(
        self,
        index_dir: str | Path | None = None,
        *,
        image_dim: int | None = None,
        text_dim: int | None = None,
        auto_persist: bool = True,
    ) -> None:
        settings = get_ml_settings()
        self.index_dir = Path(index_dir) if index_dir is not None else settings.faiss_dir_path
        self.default_min_similarity = settings.ML_FAISS_MIN_SIMILARITY
        self.image_index = PersistentFAISSIndex(
            name="clip_image",
            index_dir=self.index_dir,
            dimension=image_dim,
            auto_persist=auto_persist,
        )
        self.text_index = PersistentFAISSIndex(
            name="st_text",
            index_dir=self.index_dir,
            dimension=text_dim,
            auto_persist=auto_persist,
        )

    def upsert_image_vector(
        self,
        *,
        object_id: str,
        household_id: str,
        vector: list[float],
        image_id: str | None = None,
        extra: dict[str, Any] | None = None,
        persist: bool | None = None,
    ) -> int:
        key = f"{object_id}::{image_id}" if image_id else object_id
        return self.image_index.upsert(
            object_id=object_id,
            household_id=household_id,
            vector=vector,
            record_key=key,
            extra=extra,
            persist=persist,
        )

    def upsert_text_vector(
        self,
        *,
        object_id: str,
        household_id: str,
        vector: list[float],
        extra: dict[str, Any] | None = None,
        persist: bool | None = None,
    ) -> int:
        return self.text_index.upsert(
            object_id=object_id,
            household_id=household_id,
            vector=vector,
            record_key=object_id,
            extra=extra,
            persist=persist,
        )

    def remove_object(self, object_id: str, *, persist: bool | None = None) -> dict[str, int]:
        return {
            "image_vectors_removed": self.image_index.remove_object(object_id, persist=persist),
            "text_vectors_removed": self.text_index.remove_object(object_id, persist=persist),
        }

    def get_image_vector(self, object_id: str) -> list[float] | None:
        return self.image_index.get_object_vector(object_id)

    def get_text_vector(self, object_id: str) -> list[float] | None:
        return self.text_index.get_object_vector(object_id)

    # --- VectorSearchProtocol methods ---
    def search_by_image_vector(
        self,
        household_id: str,
        vector: list[float],
        top_k: int = 10,
        min_score: float | None = None,
    ) -> list[tuple[str, float]]:
        threshold = self.default_min_similarity if min_score is None else min_score
        return self.image_index.search(
            household_id=household_id,
            query_vector=vector,
            top_k=top_k,
            min_score=threshold,
        )

    def search_by_text_vector(
        self,
        household_id: str,
        vector: list[float],
        top_k: int = 10,
        min_score: float | None = None,
    ) -> list[tuple[str, float]]:
        threshold = self.default_min_similarity if min_score is None else min_score
        return self.text_index.search(
            household_id=household_id,
            query_vector=vector,
            top_k=top_k,
            min_score=threshold,
        )

    def save_all(self) -> None:
        self.image_index.save()
        self.text_index.save()

    def reload_all(self) -> None:
        self.image_index.load()
        self.text_index.load()

    def stats(self) -> dict[str, Any]:
        return {
            "index_dir": str(self.index_dir),
            "image_index": self.image_index.stats(),
            "text_index": self.text_index.stats(),
        }
