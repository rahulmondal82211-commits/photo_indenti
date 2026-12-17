import json
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from app.ai_service import ai_service
from app.db import (
    delete_rows,
    get_ai_reviews,
    get_ai_status_counts,
    get_trip_participants_with_counts,
    now_iso,
    select_one,
    update_rows,
)
from app.routers.trips import get_owned_trip_or_404
from app.schemas import ReviewDecisionRequest, StartAIRequest
from app.security import require_admin
from app.storage import storage

router = APIRouter(prefix="/api/admin/trips/{trip_id}", tags=["admin-ai"])


def _build_ai_status(trip: dict) -> dict:
    stats = get_ai_status_counts(trip["id"])
    by_status = stats["by_status"]
    return {
        "ai_status": trip["ai_status"],
        "ai_progress": int(trip["ai_progress"]),
        "ai_message": trip["ai_message"] or "",
        "match_threshold": float(trip["match_threshold"]),
        "uncertain_threshold": float(trip["uncertain_threshold"]),
        "total_photos": stats["total_photos"],
        "processed_photos": stats["processed_photos"],
        "faces_detected": stats["faces_detected"],
        "matched_count": by_status.get("matched", 0),
        "uncertain_count": by_status.get("uncertain", 0),
        "reported_count": by_status.get("reported", 0),
        "rejected_count": by_status.get("rejected", 0),
    }


@router.get("/ai/status")
def get_ai_status(trip_id: str, admin: dict = Depends(require_admin)):
    trip = get_owned_trip_or_404(trip_id, admin["id"])
    return _build_ai_status(trip)


@router.post("/ai/process")
def start_ai_processing(
    trip_id: str,
    body: StartAIRequest,
    background_tasks: BackgroundTasks,
    admin: dict = Depends(require_admin),
):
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

    update_rows(
        "trips",
        {
            "match_threshold": new_match,
            "uncertain_threshold": new_uncertain,
            "ai_status": "processing",
            "ai_progress": 0,
            "ai_message": "Starting face recognition pipeline...",
        },
        where={"id": trip_id},
    )

    background_tasks.add_task(ai_service.run_trip_processing, trip_id, body.reprocess_all)
    updated = select_one("trips", {"id": trip_id})
    return _build_ai_status(updated)


@router.get("/ai/reviews")
def list_ai_reviews(
    trip_id: str,
    status: str = Query(default="pending"),
    admin: dict = Depends(require_admin),
):
    get_owned_trip_or_404(trip_id, admin["id"])
    rows = get_ai_reviews(trip_id, status)

    reviews = []
    for r in rows:
        try:
            bbox = json.loads(r["bbox_json"])
        except Exception:
            bbox = [0, 0, 0, 0]
        sim = float(r["similarity"])
        reviews.append(
            {
                "match_id": r["match_id"],
                "photo_id": r["photo_id"],
                "participant_id": r["participant_id"],
                "participant_name": r["participant_name"],
                "participant_email": r["participant_email"],
                "original_filename": r["original_filename"],
                "similarity": sim,
                "confidence_percent": round(max(0.0, min(1.0, sim)) * 100, 1),
                "status": r["status"],
                "report_reason": r["report_reason"] or "",
                "bbox": bbox,
                "photo_url": storage.get_signed_url(
                    r["storage_path"],
                    r["original_filename"],
                    download=False,
                ),
            }
        )

    return {"reviews": reviews}


@router.post("/ai/reviews/{match_id}")
def review_match(
    trip_id: str,
    match_id: str,
    body: ReviewDecisionRequest,
    admin: dict = Depends(require_admin),
):
    get_owned_trip_or_404(trip_id, admin["id"])
    match = select_one("face_matches", {"id": match_id, "trip_id": trip_id})
    if not match:
        raise HTTPException(status_code=404, detail="Match record not found.")

    new_status = "matched" if body.decision == "approve" else "rejected"
    update_rows(
        "face_matches",
        {"status": new_status, "reviewed_by": admin["id"], "reviewed_at": now_iso()},
        where={"id": match_id},
    )
    return {"match_id": match_id, "status": new_status}


@router.get("/participants")
def list_trip_participants(trip_id: str, admin: dict = Depends(require_admin)):
    get_owned_trip_or_404(trip_id, admin["id"])
    rows = get_trip_participants_with_counts(trip_id)
    participants = [
        {
            "id": r["id"],
            "user_id": r["user_id"],
            "name": r["name"],
            "email": r["email"],
            "consent_given": bool(r["consent_given"]),
            "consent_timestamp": r["consent_timestamp"],
            "selfie_verified": bool(r["selfie_verified"]),
            "joined_at": r["joined_at"],
            "matched_count": int(r["matched_count"] or 0),
            "uncertain_count": int(r["uncertain_count"] or 0),
        }
        for r in rows
    ]
    return {"participants": participants}


@router.delete("/participants/{participant_id}")
def delete_trip_participant(
    trip_id: str,
    participant_id: str,
    admin: dict = Depends(require_admin),
):
    get_owned_trip_or_404(trip_id, admin["id"])
    part = select_one("trip_participants", {"id": participant_id, "trip_id": trip_id}, columns="id")
    if not part:
        raise HTTPException(status_code=404, detail="Participant not found in this trip.")
    delete_rows("trip_participants", where={"id": participant_id})
    return {"deleted": True}
