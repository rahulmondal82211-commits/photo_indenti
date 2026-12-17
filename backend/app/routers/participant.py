import io
import json
import uuid
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from app.ai_service import ai_service
from app.config import settings
from app.db import execute, fetch_all, fetch_one, now_iso
from app.routers.auth import CONSENT_POLICY_TEXT
from app.schemas import JoinTripRequest, ReportMatchRequest, ZipDownloadRequest
from app.security import require_participant
from app.storage import storage

router = APIRouter(prefix="/api/participant", tags=["participant"])

ALLOWED_MIME_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _bool_val(v: bool):
    return v if settings.use_postgres else (1 if v else 0)


def _get_membership_or_404(trip_id: str, user_id: str) -> tuple[dict, dict]:
    trip = fetch_one("SELECT * FROM trips WHERE id = ?", (trip_id,))
    if not trip or not trip["is_active"]:
        raise HTTPException(status_code=404, detail="Trip not found or inactive.")
    part = fetch_one(
        "SELECT * FROM trip_participants WHERE trip_id = ? AND user_id = ?",
        (trip_id, user_id),
    )
    if not part:
        raise HTTPException(status_code=403, detail="You are not a registered participant of this trip.")
    return trip, part


def _get_matched_photos_for_participant(trip_id: str, participant_id: str) -> list[dict]:
    rows = fetch_all(
        """
        SELECT
            p.id,
            p.trip_id,
            p.storage_path,
            p.original_filename,
            p.mime_type,
            p.size_bytes,
            p.width,
            p.height,
            p.faces_detected,
            p.uploaded_at,
            MAX(fm.similarity) AS similarity
        FROM face_matches fm
        JOIN photos p ON p.id = fm.photo_id
        WHERE fm.trip_id = ? AND fm.participant_id = ? AND fm.status = 'matched'
        GROUP BY
            p.id, p.trip_id, p.storage_path, p.original_filename, p.mime_type,
            p.size_bytes, p.width, p.height, p.faces_detected, p.uploaded_at
        ORDER BY p.uploaded_at DESC
        """,
        (trip_id, participant_id),
    )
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
    rows = fetch_all(
        """
        SELECT
            t.id,
            t.title,
            t.destination,
            t.start_date,
            t.end_date,
            t.description,
            t.trip_code,
            tp.id AS participant_id,
            tp.consent_given,
            tp.selfie_verified,
            tp.joined_at
        FROM trip_participants tp
        JOIN trips t ON t.id = tp.trip_id
        WHERE tp.user_id = ? AND t.is_active = ?
        ORDER BY tp.joined_at DESC
        """,
        (user["id"], _bool_val(True)),
    )
    return {
        "trips": [
            {
                "id": r["id"],
                "title": r["title"],
                "destination": r["destination"] or "",
                "start_date": r["start_date"] or "",
                "end_date": r["end_date"] or "",
                "description": r["description"] or "",
                "trip_code": r["trip_code"],
                "participant_id": r["participant_id"],
                "consent_given": bool(r["consent_given"]),
                "selfie_verified": bool(r["selfie_verified"]),
                "joined_at": r["joined_at"],
            }
            for r in rows
        ]
    }


@router.post("/join-trip")
def join_trip(body: JoinTripRequest, user: dict = Depends(require_participant)):
    if not body.consent_given:
        raise HTTPException(
            status_code=400,
            detail="Explicit biometric consent is required to join a trip.",
        )

    trip = fetch_one(
        "SELECT * FROM trips WHERE trip_code = ?",
        (body.trip_code.strip().upper(),),
    )
    if not trip or not trip["is_active"]:
        raise HTTPException(status_code=404, detail="Trip code not found or inactive.")

    existing = fetch_one(
        "SELECT * FROM trip_participants WHERE trip_id = ? AND user_id = ?",
        (trip["id"], user["id"]),
    )
    ts = now_iso()
    if existing:
        execute(
            "UPDATE trip_participants SET consent_given = ?, consent_timestamp = ?, consent_text = ? WHERE id = ?",
            (_bool_val(True), ts, CONSENT_POLICY_TEXT, existing["id"]),
        )
        part_id = existing["id"]
    else:
        part_id = str(uuid.uuid4())
        execute(
            """
            INSERT INTO trip_participants (
                id, trip_id, user_id, consent_given, consent_timestamp, consent_text, selfie_verified, joined_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                part_id,
                trip["id"],
                user["id"],
                _bool_val(True),
                ts,
                CONSENT_POLICY_TEXT,
                _bool_val(False),
                ts,
            ),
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
        # Processed purely in-memory; raw selfie image is NEVER written to storage!
        embedding = ai_service.extract_selfie_embedding(raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    ts = now_iso()
    # If updating selfie, reset non-reported/non-manually-rejected matches and re-evaluate
    execute(
        """
        UPDATE trip_participants
        SET consent_given = ?,
            consent_timestamp = COALESCE(consent_timestamp, ?),
            consent_text = CASE WHEN consent_text = '' THEN ? ELSE consent_text END,
            selfie_verified = ?,
            selfie_embedding_json = ?,
            selfie_updated_at = ?
        WHERE id = ?
        """,
        (
            _bool_val(True),
            ts,
            CONSENT_POLICY_TEXT,
            _bool_val(True),
            json.dumps(embedding),
            ts,
            part["id"],
        ),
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
def get_personal_gallery(trip_id: str, user: dict = Depends(require_participant)):
    trip, part = _get_membership_or_404(trip_id, user["id"])
    photos = _get_matched_photos_for_participant(trip_id, part["id"]) if part["selfie_verified"] else []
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
        "photos": photos,
    }


@router.get("/trips/{trip_id}/photos/{photo_id}")
def get_photo_detail(trip_id: str, photo_id: str, user: dict = Depends(require_participant)):
    trip, part = _get_membership_or_404(trip_id, user["id"])
    if not part["selfie_verified"]:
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


@router.post("/trips/{trip_id}/photos/{photo_id}/report")
def report_incorrect_match(
    trip_id: str,
    photo_id: str,
    body: ReportMatchRequest,
    user: dict = Depends(require_participant),
):
    _, part = _get_membership_or_404(trip_id, user["id"])
    updated = execute(
        """
        UPDATE face_matches
        SET status = 'reported', report_reason = ?
        WHERE trip_id = ? AND photo_id = ? AND participant_id = ? AND status = 'matched'
        """,
        (body.reason.strip()[:300], trip_id, photo_id, part["id"]),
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

    rows = fetch_all(
        "SELECT id, storage_path, original_filename FROM photos WHERE trip_id = ?",
        (trip_id,),
    )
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

    buf.seek(0)
    safe_title = "".join(c if c.isalnum() else "-" for c in trip["title"]).strip("-").lower() or "trippix"
    headers = {"Content-Disposition": f'attachment; filename="{safe_title}-photos.zip"'}
    return StreamingResponse(buf, media_type="application/zip", headers=headers)


@router.delete("/trips/{trip_id}/face-data")
def delete_face_data(trip_id: str, user: dict = Depends(require_participant)):
    _, part = _get_membership_or_404(trip_id, user["id"])
    execute(
        """
        UPDATE trip_participants
        SET selfie_verified = ?, selfie_embedding_json = NULL, selfie_updated_at = NULL
        WHERE id = ?
        """,
        (_bool_val(False), part["id"]),
    )
    execute("DELETE FROM face_matches WHERE participant_id = ?", (part["id"],))
    execute(
        "INSERT INTO privacy_requests (id, user_id, trip_id, request_type, status, created_at) VALUES (?, ?, ?, 'delete_face_data', 'completed', ?)",
        (str(uuid.uuid4()), user["id"], trip_id, now_iso()),
    )
    return {"deleted": True}


@router.delete("/account")
def delete_participant_account(user: dict = Depends(require_participant)):
    execute(
        "INSERT INTO privacy_requests (id, user_id, trip_id, request_type, status, created_at) VALUES (?, ?, NULL, 'delete_account', 'completed', ?)",
        (str(uuid.uuid4()), user["id"], now_iso()),
    )
    execute("DELETE FROM users WHERE id = ?", (user["id"],))
    return {"deleted": True}
