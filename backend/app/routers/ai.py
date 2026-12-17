import json
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from app.ai_service import ai_service
from app.config import settings
from app.db import execute, fetch_all, fetch_one, now_iso
from app.routers.trips import get_owned_trip_or_404
from app.schemas import ReviewDecisionRequest, StartAIRequest
from app.security import require_admin
from app.storage import storage

router = APIRouter(prefix="/api/admin/trips/{trip_id}", tags=["admin-ai"])


def _build_ai_status(trip: dict) -> dict:
    trip_id = trip["id"]
    photo_stats = fetch_one(
        """
        SELECT
            COUNT(*) AS total_photos,
            COALESCE(SUM(CASE WHEN ai_processed THEN 1 ELSE 0 END), 0) AS processed_photos,
            COALESCE(SUM(faces_detected), 0) AS faces_detected
        FROM photos
        WHERE trip_id = ?
        """,
        (trip_id,),
    )
    if not settings.use_postgres:
        photo_stats = fetch_one(
            """
            SELECT
                COUNT(*) AS total_photos,
                COALESCE(SUM(CASE WHEN ai_processed = 1 THEN 1 ELSE 0 END), 0) AS processed_photos,
                COALESCE(SUM(faces_detected), 0) AS faces_detected
            FROM photos
            WHERE trip_id = ?
            """,
            (trip_id,),
        )

    match_counts = fetch_all(
        "SELECT status, COUNT(*) AS cnt FROM face_matches WHERE trip_id = ? GROUP BY status",
        (trip_id,),
    )
    by_status = {r["status"]: int(r["cnt"]) for r in match_counts}

    return {
        "ai_status": trip["ai_status"],
        "ai_progress": int(trip["ai_progress"]),
        "ai_message": trip["ai_message"] or "",
        "match_threshold": float(trip["match_threshold"]),
        "uncertain_threshold": float(trip["uncertain_threshold"]),
        "total_photos": int(photo_stats["total_photos"]) if photo_stats else 0,
        "processed_photos": int(photo_stats["processed_photos"]) if photo_stats else 0,
        "faces_detected": int(photo_stats["faces_detected"]) if photo_stats else 0,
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

    execute(
        """
        UPDATE trips
        SET match_threshold = ?, uncertain_threshold = ?, ai_status = 'processing', ai_progress = 0, ai_message = 'Starting face recognition pipeline...'
        WHERE id = ?
        """,
        (new_match, new_uncertain, trip_id),
    )

    background_tasks.add_task(ai_service.run_trip_processing, trip_id, body.reprocess_all)
    updated = fetch_one("SELECT * FROM trips WHERE id = ?", (trip_id,))
    return _build_ai_status(updated)


@router.get("/ai/reviews")
def list_ai_reviews(
    trip_id: str,
    status: str = Query(default="pending"),
    admin: dict = Depends(require_admin),
):
    get_owned_trip_or_404(trip_id, admin["id"])

    where_extra = ""
    params: list = [trip_id]
    if status == "pending":
        where_extra = "AND fm.status IN ('uncertain', 'reported')"
    elif status in ("uncertain", "reported", "matched", "rejected"):
        where_extra = "AND fm.status = ?"
        params.append(status)

    rows = fetch_all(
        f"""
        SELECT
            fm.id AS match_id,
            fm.photo_id,
            fm.photo_face_id,
            fm.participant_id,
            fm.similarity,
            fm.status,
            fm.report_reason,
            fm.created_at,
            p.storage_path,
            p.original_filename,
            pf.bbox_json,
            u.name AS participant_name,
            u.email AS participant_email
        FROM face_matches fm
        JOIN photos p ON p.id = fm.photo_id
        JOIN photo_faces pf ON pf.id = fm.photo_face_id
        JOIN trip_participants tp ON tp.id = fm.participant_id
        JOIN users u ON u.id = tp.user_id
        WHERE fm.trip_id = ? {where_extra}
        ORDER BY
            CASE WHEN fm.status = 'reported' THEN 0 WHEN fm.status = 'uncertain' THEN 1 ELSE 2 END,
            fm.similarity DESC
        """,
        tuple(params),
    )

    reviews = []
    for r in rows:
        try:
            bbox = json.loads(r["bbox_json"])
        except Exception:
            bbox = [0, 0, 0, 0]
        reviews.append(
            {
                "match_id": r["match_id"],
                "photo_id": r["photo_id"],
                "participant_id": r["participant_id"],
                "participant_name": r["participant_name"],
                "participant_email": r["participant_email"],
                "original_filename": r["original_filename"],
                "similarity": float(r["similarity"]),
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
    match = fetch_one(
        "SELECT * FROM face_matches WHERE id = ? AND trip_id = ?",
        (match_id, trip_id),
    )
    if not match:
        raise HTTPException(status_code=404, detail="Match record not found.")

    new_status = "matched" if body.decision == "approve" else "rejected"
    execute(
        "UPDATE face_matches SET status = ?, reviewed_by = ?, reviewed_at = ? WHERE id = ?",
        (new_status, admin["id"], now_iso(), match_id),
    )
    return {"match_id": match_id, "status": new_status}


@router.get("/participants")
def list_trip_participants(trip_id: str, admin: dict = Depends(require_admin)):
    get_owned_trip_or_404(trip_id, admin["id"])
    rows = fetch_all(
        """
        SELECT
            tp.id,
            tp.user_id,
            tp.consent_given,
            tp.consent_timestamp,
            tp.selfie_verified,
            tp.joined_at,
            u.name,
            u.email,
            (
                SELECT COUNT(DISTINCT fm.photo_id)
                FROM face_matches fm
                WHERE fm.participant_id = tp.id AND fm.status = 'matched'
            ) AS matched_count,
            (
                SELECT COUNT(DISTINCT fm.photo_id)
                FROM face_matches fm
                WHERE fm.participant_id = tp.id AND fm.status = 'uncertain'
            ) AS uncertain_count
        FROM trip_participants tp
        JOIN users u ON u.id = tp.user_id
        WHERE tp.trip_id = ?
        ORDER BY tp.joined_at DESC
        """,
        (trip_id,),
    )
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
    part = fetch_one(
        "SELECT id FROM trip_participants WHERE id = ? AND trip_id = ?",
        (participant_id, trip_id),
    )
    if not part:
        raise HTTPException(status_code=404, detail="Participant not found in this trip.")
    execute("DELETE FROM trip_participants WHERE id = ?", (participant_id,))
    return {"deleted": True}
