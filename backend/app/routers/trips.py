import secrets
import string
import uuid
from fastapi import APIRouter, Depends, HTTPException, status

from app.config import settings
from app.db import execute, fetch_all, fetch_one, now_iso
from app.schemas import CreateTripRequest, UpdateTripRequest
from app.security import require_admin
from app.storage import storage

router = APIRouter(tags=["trips"])


def _generate_trip_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(10):
        suffix = "".join(secrets.choice(alphabet) for _ in range(5))
        code = f"TRIP-{suffix}"
        if not fetch_one("SELECT id FROM trips WHERE trip_code = ?", (code,)):
            return code
    return f"TRIP-{uuid.uuid4().hex[:6].upper()}"


def _enrich_trip(trip: dict) -> dict:
    trip_id = trip["id"]
    photo_row = fetch_one(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(faces_detected), 0) AS faces FROM photos WHERE trip_id = ?",
        (trip_id,),
    )
    part_row = fetch_one(
        "SELECT COUNT(*) AS cnt FROM trip_participants WHERE trip_id = ?",
        (trip_id,),
    )
    uncertain_row = fetch_one(
        "SELECT COUNT(*) AS cnt FROM face_matches WHERE trip_id = ? AND status IN ('uncertain', 'reported')",
        (trip_id,),
    )
    return {
        "id": trip["id"],
        "admin_id": trip["admin_id"],
        "title": trip["title"],
        "destination": trip["destination"] or "",
        "start_date": trip["start_date"] or "",
        "end_date": trip["end_date"] or "",
        "description": trip["description"] or "",
        "trip_code": trip["trip_code"],
        "is_active": bool(trip["is_active"]),
        "match_threshold": float(trip["match_threshold"]),
        "uncertain_threshold": float(trip["uncertain_threshold"]),
        "ai_status": trip["ai_status"],
        "ai_progress": int(trip["ai_progress"]),
        "ai_message": trip["ai_message"] or "",
        "created_at": trip["created_at"],
        "photo_count": int(photo_row["cnt"]) if photo_row else 0,
        "faces_count": int(photo_row["faces"]) if photo_row else 0,
        "participant_count": int(part_row["cnt"]) if part_row else 0,
        "uncertain_count": int(uncertain_row["cnt"]) if uncertain_row else 0,
    }


def get_owned_trip_or_404(trip_id: str, admin_id: str) -> dict:
    trip = fetch_one("SELECT * FROM trips WHERE id = ? AND admin_id = ?", (trip_id, admin_id))
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found.")
    return trip


@router.get("/api/trips/code/{trip_code}")
def lookup_trip_by_code(trip_code: str):
    trip = fetch_one(
        "SELECT * FROM trips WHERE trip_code = ?",
        (trip_code.strip().upper(),),
    )
    if not trip or not trip["is_active"]:
        raise HTTPException(status_code=404, detail="No active trip found for that invite code.")
    photo_row = fetch_one("SELECT COUNT(*) AS cnt FROM photos WHERE trip_id = ?", (trip["id"],))
    return {
        "trip": {
            "id": trip["id"],
            "title": trip["title"],
            "destination": trip["destination"] or "",
            "start_date": trip["start_date"] or "",
            "end_date": trip["end_date"] or "",
            "description": trip["description"] or "",
            "trip_code": trip["trip_code"],
            "photo_count": int(photo_row["cnt"]) if photo_row else 0,
        }
    }


@router.get("/api/admin/trips")
def list_admin_trips(admin: dict = Depends(require_admin)):
    rows = fetch_all(
        "SELECT * FROM trips WHERE admin_id = ? ORDER BY created_at DESC",
        (admin["id"],),
    )
    return {"trips": [_enrich_trip(r) for r in rows]}


@router.post("/api/admin/trips", status_code=status.HTTP_201_CREATED)
def create_trip(body: CreateTripRequest, admin: dict = Depends(require_admin)):
    if body.uncertain_threshold >= body.match_threshold:
        raise HTTPException(
            status_code=400,
            detail="Uncertain threshold must be lower than the auto-match threshold.",
        )

    trip_id = str(uuid.uuid4())
    trip_code = _generate_trip_code()
    active_val = True if settings.use_postgres else 1

    execute(
        """
        INSERT INTO trips (
            id, admin_id, title, destination, start_date, end_date, description,
            trip_code, is_active, match_threshold, uncertain_threshold,
            ai_status, ai_progress, ai_message, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'idle', 0, '', ?)
        """,
        (
            trip_id,
            admin["id"],
            body.title.strip(),
            body.destination.strip(),
            body.start_date.strip(),
            body.end_date.strip(),
            body.description.strip(),
            trip_code,
            active_val,
            float(body.match_threshold),
            float(body.uncertain_threshold),
            now_iso(),
        ),
    )
    trip = fetch_one("SELECT * FROM trips WHERE id = ?", (trip_id,))
    return {"trip": _enrich_trip(trip)}


@router.get("/api/admin/trips/{trip_id}")
def get_admin_trip(trip_id: str, admin: dict = Depends(require_admin)):
    trip = get_owned_trip_or_404(trip_id, admin["id"])
    return {"trip": _enrich_trip(trip)}


@router.patch("/api/admin/trips/{trip_id}")
def update_trip(trip_id: str, body: UpdateTripRequest, admin: dict = Depends(require_admin)):
    trip = get_owned_trip_or_404(trip_id, admin["id"])
    new_match = body.match_threshold if body.match_threshold is not None else float(trip["match_threshold"])
    new_uncertain = (
        body.uncertain_threshold
        if body.uncertain_threshold is not None
        else float(trip["uncertain_threshold"])
    )
    if new_uncertain >= new_match:
        raise HTTPException(
            status_code=400,
            detail="Uncertain threshold must be lower than the auto-match threshold.",
        )

    is_active = trip["is_active"]
    if body.is_active is not None:
        is_active = body.is_active if settings.use_postgres else (1 if body.is_active else 0)

    execute(
        """
        UPDATE trips
        SET title = ?, destination = ?, start_date = ?, end_date = ?, description = ?,
            is_active = ?, match_threshold = ?, uncertain_threshold = ?
        WHERE id = ?
        """,
        (
            body.title.strip() if body.title is not None else trip["title"],
            body.destination.strip() if body.destination is not None else trip["destination"],
            body.start_date.strip() if body.start_date is not None else trip["start_date"],
            body.end_date.strip() if body.end_date is not None else trip["end_date"],
            body.description.strip() if body.description is not None else trip["description"],
            is_active,
            new_match,
            new_uncertain,
            trip_id,
        ),
    )
    updated = fetch_one("SELECT * FROM trips WHERE id = ?", (trip_id,))
    return {"trip": _enrich_trip(updated)}


@router.post("/api/admin/trips/{trip_id}/regenerate-code")
def regenerate_code(trip_id: str, admin: dict = Depends(require_admin)):
    get_owned_trip_or_404(trip_id, admin["id"])
    new_code = _generate_trip_code()
    execute("UPDATE trips SET trip_code = ? WHERE id = ?", (new_code, trip_id))
    updated = fetch_one("SELECT * FROM trips WHERE id = ?", (trip_id,))
    return {"trip": _enrich_trip(updated)}


@router.delete("/api/admin/trips/{trip_id}")
def delete_trip(trip_id: str, admin: dict = Depends(require_admin)):
    get_owned_trip_or_404(trip_id, admin["id"])
    photos = fetch_all("SELECT storage_path FROM photos WHERE trip_id = ?", (trip_id,))
    for p in photos:
        storage.delete_file(p["storage_path"])
    execute("DELETE FROM trips WHERE id = ?", (trip_id,))
    return {"deleted": True}
