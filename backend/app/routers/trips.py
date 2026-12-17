import secrets
import string
import uuid
from fastapi import APIRouter, Depends, HTTPException, status

from app.db import (
    db_bool,
    delete_rows,
    get_trip_counts,
    insert_row,
    now_iso,
    select_all,
    select_one,
    update_rows,
)
from app.schemas import CreateTripRequest, UpdateTripRequest
from app.security import require_admin
from app.storage import storage

router = APIRouter(tags=["trips"])


def _generate_trip_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(10):
        suffix = "".join(secrets.choice(alphabet) for _ in range(5))
        code = f"TRIP-{suffix}"
        if not select_one("trips", {"trip_code": code}, columns="id"):
            return code
    return f"TRIP-{uuid.uuid4().hex[:6].upper()}"


def _enrich_trip(trip: dict) -> dict:
    counts = get_trip_counts(trip["id"])
    recent_rows = select_all(
        "photos",
        where={"trip_id": trip["id"]},
        columns="id, storage_path, original_filename, faces_detected",
        order_by="uploaded_at DESC",
        limit=4,
    )
    recent_photos = [
        {
            "id": p["id"],
            "original_filename": p["original_filename"],
            "faces_detected": int(p["faces_detected"] or 0),
            "signed_url": storage.get_signed_url(
                p["storage_path"],
                p["original_filename"],
                download=False,
            ),
        }
        for p in recent_rows
    ]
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
        "recent_photos": recent_photos,
        **counts,
    }


def get_owned_trip_or_404(trip_id: str, admin_id: str) -> dict:
    trip = select_one("trips", {"id": trip_id, "admin_id": admin_id})
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found.")
    return trip


@router.get("/api/trips/code/{trip_code}")
def lookup_trip_by_code(trip_code: str):
    trip = select_one("trips", {"trip_code": trip_code.strip().upper()})
    if not trip or not trip["is_active"]:
        raise HTTPException(status_code=404, detail="No active trip found for that invite code.")
    counts = get_trip_counts(trip["id"])
    return {
        "trip": {
            "id": trip["id"],
            "title": trip["title"],
            "destination": trip["destination"] or "",
            "start_date": trip["start_date"] or "",
            "end_date": trip["end_date"] or "",
            "description": trip["description"] or "",
            "trip_code": trip["trip_code"],
            "photo_count": counts["photo_count"],
        }
    }


@router.get("/api/admin/trips")
def list_admin_trips(admin: dict = Depends(require_admin)):
    rows = select_all("trips", where={"admin_id": admin["id"]}, order_by="created_at DESC")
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
    trip = insert_row(
        "trips",
        {
            "id": trip_id,
            "admin_id": admin["id"],
            "title": body.title.strip(),
            "destination": body.destination.strip(),
            "start_date": body.start_date.strip(),
            "end_date": body.end_date.strip(),
            "description": body.description.strip(),
            "trip_code": trip_code,
            "is_active": db_bool(True),
            "match_threshold": float(body.match_threshold),
            "uncertain_threshold": float(body.uncertain_threshold),
            "ai_status": "idle",
            "ai_progress": 0,
            "ai_message": "",
            "created_at": now_iso(),
        },
    )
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
        is_active = db_bool(body.is_active)

    update_rows(
        "trips",
        {
            "title": body.title.strip() if body.title is not None else trip["title"],
            "destination": body.destination.strip() if body.destination is not None else trip["destination"],
            "start_date": body.start_date.strip() if body.start_date is not None else trip["start_date"],
            "end_date": body.end_date.strip() if body.end_date is not None else trip["end_date"],
            "description": body.description.strip() if body.description is not None else trip["description"],
            "is_active": is_active,
            "match_threshold": new_match,
            "uncertain_threshold": new_uncertain,
        },
        where={"id": trip_id},
    )
    updated = select_one("trips", {"id": trip_id})
    return {"trip": _enrich_trip(updated)}


@router.post("/api/admin/trips/{trip_id}/regenerate-code")
def regenerate_code(trip_id: str, admin: dict = Depends(require_admin)):
    get_owned_trip_or_404(trip_id, admin["id"])
    new_code = _generate_trip_code()
    update_rows("trips", {"trip_code": new_code}, where={"id": trip_id})
    updated = select_one("trips", {"id": trip_id})
    return {"trip": _enrich_trip(updated)}


@router.delete("/api/admin/trips/{trip_id}")
def delete_trip(trip_id: str, admin: dict = Depends(require_admin)):
    get_owned_trip_or_404(trip_id, admin["id"])
    photos = select_all("photos", where={"trip_id": trip_id}, columns="storage_path")
    for p in photos:
        storage.delete_file(p["storage_path"])
    delete_rows("trips", where={"id": trip_id})
    return {"deleted": True}
