from pathlib import Path
from typing import Optional
from urllib.parse import quote

from app.config import settings
from app.security import create_signed_file_token


class StorageService:
    def __init__(self):
        self._supabase = None

    def _get_supabase(self):
        if not settings.use_supabase_storage:
            return None
        if self._supabase is None:
            from supabase import create_client

            self._supabase = create_client(
                settings.SUPABASE_URL,
                settings.SUPABASE_SERVICE_ROLE_KEY,
            )
            try:
                buckets = self._supabase.storage.list_buckets()
                if not any(b.name == settings.SUPABASE_STORAGE_BUCKET for b in buckets):
                    self._supabase.storage.create_bucket(
                        settings.SUPABASE_STORAGE_BUCKET,
                        options={"public": False},
                    )
            except Exception:
                pass
        return self._supabase

    def _safe_local_path(self, storage_path: str) -> Path:
        base = settings.LOCAL_STORAGE_DIR.resolve()
        target = (base / storage_path).resolve()
        if base not in target.parents and target != base:
            raise ValueError("Invalid storage path traversal attempt")
        return target

    def upload_bytes(self, storage_path: str, content: bytes, content_type: str) -> str:
        sb = self._get_supabase()
        if sb is not None:
            sb.storage.from_(settings.SUPABASE_STORAGE_BUCKET).upload(
                path=storage_path,
                file=content,
                file_options={"content-type": content_type, "upsert": "true"},
            )
            return storage_path

        target = self._safe_local_path(storage_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return storage_path

    def download_bytes(self, storage_path: str) -> bytes:
        sb = self._get_supabase()
        if sb is not None:
            return sb.storage.from_(settings.SUPABASE_STORAGE_BUCKET).download(storage_path)

        target = self._safe_local_path(storage_path)
        if not target.exists():
            raise FileNotFoundError(f"Missing photo in storage: {storage_path}")
        return target.read_bytes()

    def delete_file(self, storage_path: str) -> None:
        sb = self._get_supabase()
        if sb is not None:
            try:
                sb.storage.from_(settings.SUPABASE_STORAGE_BUCKET).remove([storage_path])
            except Exception:
                pass
            return

        target = self._safe_local_path(storage_path)
        if target.exists():
            target.unlink()

    def get_signed_url(
        self,
        storage_path: str,
        filename: str,
        download: bool = False,
        expires_in: Optional[int] = None,
    ) -> str:
        ttl = expires_in or settings.SIGNED_URL_EXPIRE_SECONDS
        sb = self._get_supabase()
        if sb is not None:
            options = {"download": filename} if download else {}
            res = sb.storage.from_(settings.SUPABASE_STORAGE_BUCKET).create_signed_url(
                storage_path,
                ttl,
                options=options,
            )
            signed = res.get("signedURL") or res.get("signedUrl") or ""
            if signed:
                return signed

        token = create_signed_file_token(
            storage_path=storage_path,
            filename=filename,
            download=download,
            expires_in=ttl,
        )
        return f"/api/media/signed?token={quote(token)}"

    def resolve_local_file(self, storage_path: str) -> Path:
        target = self._safe_local_path(storage_path)
        if not target.exists():
            raise FileNotFoundError("Media file not found")
        return target


storage = StorageService()
