"""Image storage service backed by Supabase Storage (with local dev filesystem adapter)."""
from dataclasses import dataclass
from pathlib import Path
import uuid

import httpx

from app.core.config import get_settings
from app.core.exceptions import BadRequestError, ServiceUnavailableError

ALLOWED_IMAGE_CONTENT_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}


@dataclass
class StoredFile:
    storage_path: str
    image_url: str
    thumbnail_url: str | None = None


class StorageService:
    """Stores object and storage-area photographs outside PostgreSQL.

    - In `supabase` mode (or `auto` with Supabase credentials configured), uploads directly
      to Supabase Storage via its REST API and returns public or signed URLs.
    - In `local` mode (for offline local dev & pytest), writes to LOCAL_STORAGE_DIR
      and returns URLs served under `/uploads/...`.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    def validate_image(self, data: bytes, content_type: str | None, filename: str | None) -> tuple[str, str]:
        max_bytes = self.settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if not data:
            raise BadRequestError("Uploaded image file is empty.")
        if len(data) > max_bytes:
            raise BadRequestError(
                f"Image exceeds maximum upload size of {self.settings.MAX_UPLOAD_SIZE_MB} MB."
            )

        normalized_ct = (content_type or "").split(";")[0].strip().lower()
        if normalized_ct in ALLOWED_IMAGE_CONTENT_TYPES:
            return normalized_ct, ALLOWED_IMAGE_CONTENT_TYPES[normalized_ct]

        ext = Path(filename or "").suffix.lower()
        if ext in (".jpg", ".jpeg"):
            return "image/jpeg", ".jpg"
        if ext == ".png":
            return "image/png", ".png"
        if ext == ".webp":
            return "image/webp", ".webp"

        raise BadRequestError(
            "Unsupported image format. Allowed types: JPEG, PNG, WEBP, HEIC."
        )

    def build_object_image_path(
        self,
        *,
        household_id: str,
        object_id: str,
        ext: str,
    ) -> str:
        return f"households/{household_id}/objects/{object_id}/{uuid.uuid4().hex}{ext}"

    def build_scan_image_path(self, *, household_id: str, folder: str, ext: str) -> str:
        return f"households/{household_id}/{folder}/{uuid.uuid4().hex}{ext}"

    def upload_image(
        self,
        *,
        data: bytes,
        storage_path: str,
        content_type: str,
    ) -> StoredFile:
        mode = self.settings.resolved_storage_mode
        if mode == "supabase":
            return self._upload_supabase(data=data, storage_path=storage_path, content_type=content_type)
        return self._upload_local(data=data, storage_path=storage_path)

    def delete_image(self, storage_path: str) -> None:
        if not storage_path or storage_path.startswith("external://"):
            return
        mode = self.settings.resolved_storage_mode
        if mode == "supabase":
            self._delete_supabase(storage_path)
        else:
            self._delete_local(storage_path)

    # --- Supabase Storage REST API ---
    def _supabase_auth_key(self) -> str:
        key = self.settings.SUPABASE_SERVICE_ROLE_KEY.strip() or self.settings.SUPABASE_ANON_KEY.strip()
        if not self.settings.SUPABASE_URL.strip() or not key:
            raise ServiceUnavailableError(
                "Supabase Storage is enabled but SUPABASE_URL and API key are not configured."
            )
        return key

    def _upload_supabase(self, *, data: bytes, storage_path: str, content_type: str) -> StoredFile:
        key = self._supabase_auth_key()
        base = self.settings.SUPABASE_URL.rstrip("/")
        bucket = self.settings.SUPABASE_STORAGE_BUCKET
        upload_url = f"{base}/storage/v1/object/{bucket}/{storage_path}"

        try:
            resp = httpx.post(
                upload_url,
                headers={
                    "apikey": key,
                    "Authorization": f"Bearer {key}",
                    "Content-Type": content_type,
                    "x-upsert": "true",
                },
                content=data,
                timeout=30.0,
            )
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError(f"Supabase Storage upload failed: {exc}") from exc

        if resp.status_code >= 400:
            raise ServiceUnavailableError(
                f"Supabase Storage rejected upload ({resp.status_code}): {resp.text}"
            )

        if self.settings.SUPABASE_STORAGE_PUBLIC:
            public_url = f"{base}/storage/v1/object/public/{bucket}/{storage_path}"
            return StoredFile(storage_path=storage_path, image_url=public_url, thumbnail_url=public_url)

        signed_url = self._create_supabase_signed_url(storage_path)
        return StoredFile(storage_path=storage_path, image_url=signed_url, thumbnail_url=signed_url)

    def _create_supabase_signed_url(self, storage_path: str, expires_in: int = 3600) -> str:
        key = self._supabase_auth_key()
        base = self.settings.SUPABASE_URL.rstrip("/")
        bucket = self.settings.SUPABASE_STORAGE_BUCKET
        sign_url = f"{base}/storage/v1/object/sign/{bucket}/{storage_path}"
        resp = httpx.post(
            sign_url,
            headers={
                "apikey": key,
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json={"expiresIn": expires_in},
            timeout=15.0,
        )
        if resp.status_code >= 400:
            raise ServiceUnavailableError("Failed to generate Supabase signed URL.")
        signed_path = resp.json().get("signedURL", "")
        return f"{base}/storage/v1{signed_path}"

    def _delete_supabase(self, storage_path: str) -> None:
        if not self.settings.supabase_storage_configured:
            return
        key = self._supabase_auth_key()
        base = self.settings.SUPABASE_URL.rstrip("/")
        bucket = self.settings.SUPABASE_STORAGE_BUCKET
        delete_url = f"{base}/storage/v1/object/{bucket}/{storage_path}"
        try:
            httpx.delete(
                delete_url,
                headers={"apikey": key, "Authorization": f"Bearer {key}"},
                timeout=15.0,
            )
        except httpx.HTTPError:
            pass

    # --- Local Dev Filesystem Adapter ---
    def _upload_local(self, *, data: bytes, storage_path: str) -> StoredFile:
        root = Path(self.settings.LOCAL_STORAGE_DIR).resolve()
        target = (root / storage_path).resolve()
        if not str(target).startswith(str(root)):
            raise BadRequestError("Invalid storage path.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

        public_base = self.settings.PUBLIC_BASE_URL.rstrip("/")
        url = f"{public_base}/uploads/{storage_path}"
        return StoredFile(storage_path=storage_path, image_url=url, thumbnail_url=url)

    def _delete_local(self, storage_path: str) -> None:
        root = Path(self.settings.LOCAL_STORAGE_DIR).resolve()
        target = (root / storage_path).resolve()
        if str(target).startswith(str(root)) and target.exists():
            target.unlink(missing_ok=True)
