import io
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from PIL import Image, ImageOps

from app.config import settings
from app.db import execute, fetch_all, fetch_one, now_iso
from app.routers.trips import get_owned_trip_or_404
from app.security import require_admin
from app.storage import storage

router = APIRouter(prefix="/api/admin/trips/{trip_id}/photos", tags=["photos"])

ALLOWED_MIME_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _serialize_photo(photo: dict) -> dict:
    return {
        "id": photo["id"],
        "trip_id": photo["trip_id"],
        "original_filename": photo["original_filename"],
        "mime_type": photo["mime_type"],
        "size_bytes": int(photo["size_bytes"]),
        "width": int(photo["width"] or 0),
        "height": int(photo["height"] or 0),
        "ai_processed": bool(photo["ai_processed"]),
        "faces_detected": int(photo["faces_detected"] or 0),
        "processing_error": photo["processing_error"] or "",
        "uploaded_at": photo["uploaded_at"],
        "signed_url": storage.get_signed_url(
            photo["storage_path"],
            photo["original_filename"],
            download=False,
        ),
    }


@router.get("")
def list_trip_photos(trip_id: str, admin: dict = Depends(require_admin)):
    get_owned_trip_or_404(trip_id, admin["id"])
    rows = fetch_all(
        "SELECT * FROM photos WHERE trip_id = ? ORDER BY uploaded_at DESC",
        (trip_id,),
    )
    return {"photos": [_serialize_photo(r) for r in rows]}


@router.post("")
async def upload_trip_photos(
    trip_id: str,
    files: list[UploadFile] = File(...),
    admin: dict = Depends(require_admin),
):
    get_owned_trip_or_404(trip_id, admin["id"])
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    uploaded_records = []
    skipped = []

    for upload in files:
        filename = Path(upload.filename or "photo.jpg").name
        ext = Path(filename).suffix.lower()
        content_type = (upload.content_type or "").lower()

        if ext not in ALLOWED_EXTENSIONS and content_type not in ALLOWED_MIME_TYPES:
            skipped.append({"filename": filename, "reason": "Unsupported file type"})
            continue

        raw_bytes = await upload.read()
        if not raw_bytes:
            skipped.append({"filename": filename, "reason": "Empty file"})
            continue
        if len(raw_bytes) > settings.MAX_UPLOAD_BYTES:
            skipped.append(
                {
                    "filename": filename,
                    "reason": f"Exceeds {settings.MAX_UPLOAD_MB} MB limit",
                }
            )
            continue

        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img = ImageOps.exif_transpose(img)
                width, height = img.size
                fmt = (img.format or "JPEG").upper()
                mime_map = {
                    "JPEG": "image/jpeg",
                    "PNG": "image/png",
                    "WEBP": "image/webp",
                }
                if fmt not in mime_map:
                    skipped.append({"filename": filename, "reason": "Unsupported image format"})
                    continue
                mime_type = mime_map[fmt]
        except Exception:
            skipped.append({"filename": filename, "reason": "Invalid or corrupt image"})
            continue

        photo_id = str(uuid.uuid4())
        safe_ext = ext if ext in ALLOWED_EXTENSIONS else ".jpg"
        storage_path = f"trips/{trip_id}/{photo_id}{safe_ext}"
        storage.upload_bytes(storage_path, raw_bytes, mime_type)

        ai_proc_val = False if settings.use_postgres else 0
        execute(
            """
            INSERT INTO photos (
                id, trip_id, storage_path, original_filename, mime_type,
                size_bytes, width, height, ai_processed, faces_detected,
                processing_error, uploaded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?)
            """,
            (
                photo_id,
                trip_id,
                storage_path,
                filename,
                mime_type,
                len(raw_bytes),
                width,
                height,
                ai_proc_val,
                now_iso(),
            ),
        )
        row = fetch_one("SELECT * FROM photos WHERE id = ?", (photo_id,))
        uploaded_records.append(_serialize_photo(row))

    if not uploaded_records and skipped:
        raise HTTPException(
            status_code=400,
            detail=f"All uploaded files were rejected: {skipped[0]['reason']}",
        )

    return {
        "uploaded_count": len(uploaded_records),
        "skipped": skipped,
        "photos": uploaded_records,
    }


@router.delete("/{photo_id}")
def delete_trip_photo(trip_id: str, photo_id: str, admin: dict = Depends(require_admin)):
    get_owned_trip_or_404(trip_id, admin["id"])
    photo = fetch_one("SELECT * FROM photos WHERE id = ? AND trip_id = ?", (photo_id, trip_id))
    if not photo:
        raise HTTPException(status_code=404, detail="Photo not found.")
    storage.delete_file(photo["storage_path"])
    execute("DELETE FROM photos WHERE id = ?", (photo_id,))
    return {"deleted": True}
