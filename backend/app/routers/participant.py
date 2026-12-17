import io
import json
import uuid
import zipfile
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse

from app.ai_service import ai_service
from app.config import settings
from app.db import (
    db_bool,
    delete_rows,
    get_participant_matched_photos,
    get_participant_trips,
    insert_row,
    now_iso,
    select_all,
    select_one,
    update_rows,
)
from app.routers.auth import CONSENT_POLICY_TEXT
from app.schemas import JoinTripRequest, ReportMatchRequest, ZipDownloadRequest
from app.security import require_participant
from app.storage import storage

router = APIRouter(prefix="/api/participant", tags=["participant"])

ALLOWED_MIME_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _get_membership_or_404(trip_id: str, user_id: str) -> tuple[dict, dict]:
    trip = select_one("trips", {"id": trip_id})
    if not trip or not trip["is_active"]:
        raise HTTPException(status_code=404, detail="Trip not found or inactive.")
    part = select_one("trip_participants", {"trip_id": trip_id, "user_id": user_id})
    if not part:
        raise HTTPException(status_code=403, detail="You are not a registered participant of this trip.")
    return trip, part


def _get_matched_photos_for_participant(trip_id: str, participant_id: str) -> list[dict]:
    rows = get_participant_matched_photos(trip_id, participant_id)
    return [
        {
            "id": r["id"],
            "trip_id": r["trip_id"],
            "original_filename": r["original_filename"],
            "mime_type": r["mime_type"],
            "size_bytes": int(r["size_bytes"]),
            "width": int(r["width"] or 0),
            "height": int(r["height"] or 0),
            "faces_detected": int(r["faces_detected"] or 0),
            "uploaded_at": r["uploaded_at"],
            "similarity": float(r["similarity"] or 0.0),
            "confidence_percent": round(max(0.0, min(1.0, float(r["similarity"] or 0.0))) * 100, 1),
            "signed_url": storage.get_signed_url(
                r["storage_path"],
                r["original_filename"],
                download=False,
            ),
            "download_url": storage.get_signed_url(
                r["storage_path"],
                r["original_filename"],
                download=True,
            ),
        }
        for r in rows
    ]


@router.get("/trips")
def list_my_trips(user: dict = Depends(require_participant)):
    return {"trips": get_participant_trips(user["id"])}


@router.post("/join-trip")
def join_trip(body: JoinTripRequest, user: dict = Depends(require_participant)):
    if not body.consent_given:
        raise HTTPException(
            status_code=400,
            detail="Explicit biometric consent is required to join a trip.",
        )

    trip = select_one("trips", {"trip_code": body.trip_code.strip().upper()})
    if not trip or not trip["is_active"]:
        raise HTTPException(status_code=404, detail="Trip code not found or inactive.")

    existing = select_one("trip_participants", {"trip_id": trip["id"], "user_id": user["id"]})
    ts = now_iso()
    if existing:
        update_rows(
            "trip_participants",
            {
                "consent_given": db_bool(True),
                "consent_timestamp": ts,
                "consent_text": CONSENT_POLICY_TEXT,
            },
            where={"id": existing["id"]},
        )
        part_id = existing["id"]
    else:
        part_id = str(uuid.uuid4())
        insert_row(
            "trip_participants",
            {
                "id": part_id,
                "trip_id": trip["id"],
                "user_id": user["id"],
                "consent_given": db_bool(True),
                "consent_timestamp": ts,
                "consent_text": CONSENT_POLICY_TEXT,
                "selfie_verified": db_bool(False),
                "joined_at": ts,
            },
        )

    return {
        "trip": {
            "id": trip["id"],
            "title": trip["title"],
            "trip_code": trip["trip_code"],
        },
        "participant_id": part_id,
    }


@router.post("/trips/{trip_id}/selfie")
async def upload_selfie(
    trip_id: str,
    file: UploadFile = File(...),
    consent_given: str = Form("false"),
    user: dict = Depends(require_participant),
):
    trip, part = _get_membership_or_404(trip_id, user["id"])
    consent_ok = consent_given.lower() in ("true", "1", "yes", "on") or bool(part["consent_given"])
    if not consent_ok:
        raise HTTPException(
            status_code=400,
            detail="Explicit biometric consent is required before processing your selfie.",
        )

    filename = Path(file.filename or "selfie.jpg").name
    ext = Path(filename).suffix.lower()
    content_type = (file.content_type or "").lower()
    if ext not in ALLOWED_EXTENSIONS and content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported selfie image format. Use JPG, PNG, or WebP.")

    raw_bytes = await file.read()
    if not raw_bytes or len(raw_bytes) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"Selfie file must be non-empty and under {settings.MAX_UPLOAD_MB} MB.",
        )

    try:
        embedding = ai_service.extract_selfie_embedding(raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    ts = now_iso()
    update_rows(
        "trip_participants",
        {
            "consent_given": db_bool(True),
            "consent_timestamp": part.get("consent_timestamp") or ts,
            "consent_text": part.get("consent_text") or CONSENT_POLICY_TEXT,
            "selfie_verified": db_bool(True),
            "selfie_embedding_json": json.dumps(embedding),
            "selfie_updated_at": ts,
        },
        where={"id": part["id"]},
    )

    stats = ai_service.match_participant_against_trip(
        trip_id,
        part["id"],
        reset_existing_unreported=True,
    )
    return {
        "verified": True,
        "matched_count": stats["matched_count"],
        "uncertain_count": stats["uncertain_count"],
        "message": (
            f"Found {stats['matched_count']} matching photo(s) in {trip['title']}."
            if stats["matched_count"] > 0
            else "Selfie verified! No confident matches found yet — check back after the photographer finishes processing."
        ),
    }


@router.get("/trips/{trip_id}/gallery")
def get_personal_gallery(
    trip_id: str,
    page: int = Query(default=1, ge=1),
    limit: Optional[int] = Query(default=None, ge=1, le=200),
    user: dict = Depends(require_participant),
):
    trip, part = _get_membership_or_404(trip_id, user["id"])
    all_photos = (
        _get_matched_photos_for_participant(trip_id, part["id"])
        if (part["selfie_verified"] and part["consent_given"])
        else []
    )
    total_count = len(all_photos)
    if limit is not None:
        start = (page - 1) * limit
        paged_photos = all_photos[start : start + limit]
    else:
        paged_photos = all_photos

    return {
        "trip": {
            "id": trip["id"],
            "title": trip["title"],
            "destination": trip["destination"] or "",
            "trip_code": trip["trip_code"],
        },
        "participant": {
            "id": part["id"],
            "consent_given": bool(part["consent_given"]),
            "selfie_verified": bool(part["selfie_verified"]),
        },
        "total_count": total_count,
        "page": page,
        "limit": limit or total_count,
        "photos": paged_photos,
    }


@router.get("/trips/{trip_id}/photos/{photo_id}")
def get_photo_detail(trip_id: str, photo_id: str, user: dict = Depends(require_participant)):
    trip, part = _get_membership_or_404(trip_id, user["id"])
    if not part["selfie_verified"] or not part["consent_given"]:
        raise HTTPException(status_code=403, detail="Please verify your selfie first.")

    photos = _get_matched_photos_for_participant(trip_id, part["id"])
    match = next((p for p in photos if p["id"] == photo_id), None)
    if not match:
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this photo, or it has not been matched to your gallery.",
        )

    return {
        "trip": {
            "id": trip["id"],
            "title": trip["title"],
            "destination": trip["destination"] or "",
            "trip_code": trip["trip_code"],
        },
        "photo": match,
    }


@router.get("/trips/{trip_id}/photos/{photo_id}/download")
def download_authorized_photo(trip_id: str, photo_id: str, user: dict = Depends(require_participant)):
    """Verify participant authorization before streaming a single matched photograph."""
    _, part = _get_membership_or_404(trip_id, user["id"])
    if not part["selfie_verified"] or not part["consent_given"]:
        raise HTTPException(status_code=403, detail="Please verify your selfie with consent first.")

    matched = _get_matched_photos_for_participant(trip_id, part["id"])
    if not any(p["id"] == photo_id for p in matched):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to download this photograph.",
        )

    photo_row = select_one("photos", {"id": photo_id, "trip_id": trip_id})
    if not photo_row:
        raise HTTPException(status_code=404, detail="Photograph not found.")

    try:
        content = storage.download_bytes(photo_row["storage_path"])
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Photograph missing from storage.")

    filename = Path(photo_row["original_filename"]).name
    ascii_name = filename.encode("ascii", "ignore").decode("ascii").replace('"', "_") or "photo.jpg"
    headers = {
        "Content-Length": str(len(content)),
        "Content-Disposition": f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(filename)}',
        "Cache-Control": "private, no-store",
    }
    return Response(content=content, media_type=photo_row["mime_type"] or "application/octet-stream", headers=headers)


@router.post("/trips/{trip_id}/photos/{photo_id}/report")
def report_incorrect_match(
    trip_id: str,
    photo_id: str,
    body: ReportMatchRequest,
    user: dict = Depends(require_participant),
):
    _, part = _get_membership_or_404(trip_id, user["id"])
    updated = update_rows(
        "face_matches",
        {"status": "reported", "report_reason": body.reason.strip()[:300]},
        where={
            "trip_id": trip_id,
            "photo_id": photo_id,
            "participant_id": part["id"],
            "status": "matched",
        },
    )
    if updated == 0:
        raise HTTPException(status_code=404, detail="Matched photo not found in your gallery.")
    return {"reported": True}


@router.get("/trips/{trip_id}/downloads")
def get_download_center(trip_id: str, user: dict = Depends(require_participant)):
    trip, part = _get_membership_or_404(trip_id, user["id"])
    photos = _get_matched_photos_for_participant(trip_id, part["id"]) if part["selfie_verified"] else []
    return {
        "trip": {
            "id": trip["id"],
            "title": trip["title"],
            "trip_code": trip["trip_code"],
        },
        "photos": photos,
    }


@router.post("/trips/{trip_id}/downloads/zip")
def download_zip(
    trip_id: str,
    body: ZipDownloadRequest,
    user: dict = Depends(require_participant),
):
    trip, part = _get_membership_or_404(trip_id, user["id"])
    if not part["selfie_verified"]:
        raise HTTPException(status_code=403, detail="Please verify your selfie first.")

    matched = _get_matched_photos_for_participant(trip_id, part["id"])
    if not matched:
        raise HTTPException(status_code=404, detail="No matched photos available to download.")

    allowed_ids = {p["id"] for p in matched}
    if body.photo_ids:
        target_ids = [pid for pid in body.photo_ids if pid in allowed_ids]
        if not target_ids:
            raise HTTPException(status_code=403, detail="None of the requested photos belong to your gallery.")
    else:
        target_ids = [p["id"] for p in matched]

    rows = select_all("photos", where={"trip_id": trip_id}, columns="id, storage_path, original_filename")
    by_id = {r["id"]: r for r in rows}

    buf = io.BytesIO()
    used_names: dict[str, int] = {}
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for pid in target_ids:
            row = by_id.get(pid)
            if not row:
                continue
            try:
                content = storage.download_bytes(row["storage_path"])
            except FileNotFoundError:
                continue

            name = Path(row["original_filename"]).name
            if name in used_names:
                used_names[name] += 1
                stem = Path(name).stem
                suffix = Path(name).suffix
                arcname = f"{stem}_{used_names[name]}{suffix}"
            else:
                used_names[name] = 0
                arcname = name
            zf.writestr(arcname, content)

    zip_bytes = buf.getvalue()
    safe_title = "".join(c if c.isalnum() else "-" for c in trip["title"]).strip("-").lower() or "trippix"
    headers = {
        "Content-Disposition": f'attachment; filename="{safe_title}-photos.zip"',
        "Content-Length": str(len(zip_bytes)),
        "Cache-Control": "private, no-store",
    }
    return Response(content=zip_bytes, media_type="application/zip", headers=headers)


@router.delete("/trips/{trip_id}/face-data")
def delete_face_data(trip_id: str, user: dict = Depends(require_participant)):
    _, part = _get_membership_or_404(trip_id, user["id"])
    update_rows(
        "trip_participants",
        {
            "consent_given": db_bool(False),
            "consent_timestamp": None,
            "selfie_verified": db_bool(False),
            "selfie_embedding_json": None,
            "selfie_updated_at": None,
        },
        where={"id": part["id"]},
    )
    delete_rows("face_matches", where={"participant_id": part["id"]})
    insert_row(
        "privacy_requests",
        {
            "id": str(uuid.uuid4()),
            "user_id": user["id"],
            "trip_id": trip_id,
            "request_type": "delete_face_data",
            "status": "completed",
            "created_at": now_iso(),
        },
    )
    return {"deleted": True}


@router.delete("/account")
def delete_participant_account(user: dict = Depends(require_participant)):
    insert_row(
        "privacy_requests",
        {
            "id": str(uuid.uuid4()),
            "user_id": user["id"],
            "trip_id": None,
            "request_type": "delete_account",
            "status": "completed",
            "created_at": now_iso(),
        },
    )
    delete_rows("users", where={"id": user["id"]})
    return {"deleted": True}
