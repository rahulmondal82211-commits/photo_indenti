import io
import json
import threading
import urllib.request
import uuid
from typing import Optional

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.config import settings
from app.db import (
    db_bool,
    delete_rows,
    insert_row,
    now_iso,
    select_all,
    select_one,
    update_rows,
)
from app.storage import storage


YUNET_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
SFACE_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx"


class FaceAIService:
    """Real face detection (OpenCV YuNet) and facial embedding extraction/matching (OpenCV SFace)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._detector = None
        self._recognizer = None

    def _ensure_models(self) -> None:
        if self._detector is not None and self._recognizer is not None:
            return
        settings.MODELS_DIR.mkdir(parents=True, exist_ok=True)
        if not settings.YUNET_MODEL_PATH.exists():
            urllib.request.urlretrieve(YUNET_URL, str(settings.YUNET_MODEL_PATH))
        if not settings.SFACE_MODEL_PATH.exists():
            urllib.request.urlretrieve(SFACE_URL, str(settings.SFACE_MODEL_PATH))
        if not settings.YUNET_MODEL_PATH.exists():
            raise RuntimeError(f"Missing YuNet model at {settings.YUNET_MODEL_PATH}")
        if not settings.SFACE_MODEL_PATH.exists():
            raise RuntimeError(f"Missing SFace model at {settings.SFACE_MODEL_PATH}")

        self._detector = cv2.FaceDetectorYN.create(
            str(settings.YUNET_MODEL_PATH),
            "",
            (320, 320),
            settings.AI_DETECTION_SCORE_THRESHOLD,
            0.3,
            5000,
        )
        self._recognizer = cv2.FaceRecognizerSF.create(
            str(settings.SFACE_MODEL_PATH),
            "",
        )

    @staticmethod
    def decode_image_bytes(image_bytes: bytes, max_dim: int = 1600) -> tuple[np.ndarray, int, int]:
        """Decode image bytes with EXIF orientation fix, returning (bgr_resized, orig_w, orig_h)."""
        try:
            with Image.open(io.BytesIO(image_bytes)) as img:
                img = ImageOps.exif_transpose(img)
                if img.mode != "RGB":
                    img = img.convert("RGB")
                orig_w, orig_h = img.size
                rgb = np.array(img)
        except Exception as exc:
            raise ValueError("Invalid or corrupted image file.") from exc

        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        h, w = bgr.shape[:2]
        scale = min(1.0, max_dim / float(max(w, h)))
        if scale < 1.0:
            new_w = max(1, int(round(w * scale)))
            new_h = max(1, int(round(h * scale)))
            bgr = cv2.resize(bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)
        return bgr, orig_w, orig_h

    @staticmethod
    def _l2_normalize(vec: np.ndarray) -> np.ndarray:
        flat = vec.astype(np.float32).reshape(-1)
        norm = float(np.linalg.norm(flat))
        if norm > 1e-12:
            flat = flat / norm
        return flat

    def detect_and_embed(self, image_bytes: bytes) -> tuple[list[dict], int, int]:
        """Detect all faces in an image and return normalized 128-d SFace embeddings + normalized bboxes."""
        bgr, orig_w, orig_h = self.decode_image_bytes(image_bytes)
        img_h, img_w = bgr.shape[:2]

        results: list[dict] = []
        with self._lock:
            self._ensure_models()
            self._detector.setInputSize((img_w, img_h))
            _, faces = self._detector.detect(bgr)

            if faces is None or len(faces) == 0:
                return [], orig_w, orig_h

            # Sort faces left-to-right for deterministic indexing
            sorted_faces = sorted(faces, key=lambda f: (float(f[0]), float(f[1])))
            for idx, face in enumerate(sorted_faces):
                x, y, w, h = float(face[0]), float(face[1]), float(face[2]), float(face[3])
                score = float(face[14])
                if score < settings.AI_DETECTION_SCORE_THRESHOLD or w < 20 or h < 20:
                    continue

                aligned = self._recognizer.alignCrop(bgr, face)
                raw_feature = self._recognizer.feature(aligned)
                norm_embedding = self._l2_normalize(raw_feature)

                nx = max(0.0, min(1.0, x / img_w))
                ny = max(0.0, min(1.0, y / img_h))
                nw = max(0.0, min(1.0 - nx, w / img_w))
                nh = max(0.0, min(1.0 - ny, h / img_h))

                results.append(
                    {
                        "face_index": idx,
                        "bbox": [round(nx, 4), round(ny, 4), round(nw, 4), round(nh, 4)],
                        "detection_score": round(score, 4),
                        "embedding": [round(float(v), 6) for v in norm_embedding.tolist()],
                    }
                )

        return results, orig_w, orig_h

    def extract_selfie_embedding(self, image_bytes: bytes) -> list[float]:
        """Extract a single clear face embedding from a participant selfie."""
        faces, _, _ = self.detect_and_embed(image_bytes)
        if len(faces) == 0:
            raise ValueError(
                "No clear face detected in your selfie. Please upload a well-lit, front-facing photo."
            )
        if len(faces) > 1:
            raise ValueError(
                f"Detected {len(faces)} faces in your selfie. Please upload a selfie showing only yourself."
            )
        return faces[0]["embedding"]

    @staticmethod
    def cosine_similarity(emb_a: list[float], emb_b: list[float]) -> float:
        a = np.asarray(emb_a, dtype=np.float32)
        b = np.asarray(emb_b, dtype=np.float32)
        na = float(np.linalg.norm(a))
        nb = float(np.linalg.norm(b))
        if na <= 1e-12 or nb <= 1e-12:
            return 0.0
        sim = float(np.dot(a, b) / (na * nb))
        return max(-1.0, min(1.0, sim))

    def match_participant_against_trip(
        self,
        trip_id: str,
        participant_id: str,
        reset_existing_unreported: bool = False,
    ) -> dict:
        """Compare one verified participant's embedding against all indexed faces in a trip."""
        trip = select_one(
            "trips",
            {"id": trip_id},
            columns="id, match_threshold, uncertain_threshold",
        )
        participant = select_one(
            "trip_participants",
            {"id": participant_id, "trip_id": trip_id},
            columns="id, consent_given, selfie_verified, selfie_embedding_json",
        )
        if (
            not trip
            or not participant
            or not participant.get("consent_given")
            or not participant.get("selfie_verified")
            or not participant.get("selfie_embedding_json")
        ):
            return {"matched_count": 0, "uncertain_count": 0}

        if reset_existing_unreported:
            delete_rows(
                "face_matches",
                where={"trip_id": trip_id, "participant_id": participant_id},
                neq={"status": "reported"},
            )

        selfie_emb = json.loads(participant["selfie_embedding_json"])
        match_thr = float(trip["match_threshold"])
        uncertain_thr = float(trip["uncertain_threshold"])

        faces = select_all(
            "photo_faces",
            where={"trip_id": trip_id},
            columns="id, photo_id, embedding_json",
        )

        # Track existing manual decisions so we never overwrite reported/reviewed choices
        existing_rows = select_all(
            "face_matches",
            where={"trip_id": trip_id, "participant_id": participant_id},
            columns="id, photo_face_id, status, reviewed_by",
        )
        existing_by_face = {r["photo_face_id"]: r for r in existing_rows}

        matched_photos = set()
        uncertain_photos = set()

        for face in faces:
            face_emb = json.loads(face["embedding_json"])
            sim = self.cosine_similarity(selfie_emb, face_emb)
            existing = existing_by_face.get(face["id"])

            if existing and (
                existing["status"] in ("reported", "rejected") or existing.get("reviewed_by")
            ):
                if existing["status"] == "matched":
                    matched_photos.add(face["photo_id"])
                elif existing["status"] == "uncertain":
                    uncertain_photos.add(face["photo_id"])
                continue

            if sim >= match_thr:
                new_status = "matched"
            elif sim >= uncertain_thr:
                new_status = "uncertain"
            else:
                if existing:
                    delete_rows("face_matches", where={"id": existing["id"]})
                continue

            if existing:
                update_rows(
                    "face_matches",
                    {"similarity": round(sim, 4), "status": new_status},
                    where={"id": existing["id"]},
                )
            else:
                insert_row(
                    "face_matches",
                    {
                        "id": str(uuid.uuid4()),
                        "trip_id": trip_id,
                        "photo_id": face["photo_id"],
                        "photo_face_id": face["id"],
                        "participant_id": participant_id,
                        "similarity": round(sim, 4),
                        "status": new_status,
                        "created_at": now_iso(),
                    },
                )

            if new_status == "matched":
                matched_photos.add(face["photo_id"])
            else:
                uncertain_photos.add(face["photo_id"])

        return {
            "matched_count": len(matched_photos),
            "uncertain_count": len(uncertain_photos - matched_photos),
        }

    def run_trip_processing(self, trip_id: str, reprocess_all: bool = False) -> dict:
        """Process uploaded trip photos for face detection + match against all verified participants."""
        trip = select_one("trips", {"id": trip_id})
        if not trip:
            raise ValueError("Trip not found")

        photos = select_all("photos", where={"trip_id": trip_id}, order_by="uploaded_at ASC")
        total = len(photos)
        if total == 0:
            update_rows(
                "trips",
                {
                    "ai_status": "completed",
                    "ai_progress": 100,
                    "ai_message": "No photos to process yet.",
                },
                where={"id": trip_id},
            )
            return {"processed": 0, "faces_detected": 0}

        update_rows(
            "trips",
            {
                "ai_status": "processing",
                "ai_progress": 0,
                "ai_message": f"Scanning {total} trip photo(s)...",
            },
            where={"id": trip_id},
        )

        total_faces = 0
        try:
            for idx, photo in enumerate(photos, start=1):
                if photo["ai_processed"] and not reprocess_all:
                    total_faces += int(photo["faces_detected"] or 0)
                else:
                    try:
                        raw_bytes = storage.download_bytes(photo["storage_path"])
                        detected_faces, orig_w, orig_h = self.detect_and_embed(raw_bytes)

                        delete_rows("photo_faces", where={"photo_id": photo["id"]})
                        for f in detected_faces:
                            insert_row(
                                "photo_faces",
                                {
                                    "id": str(uuid.uuid4()),
                                    "photo_id": photo["id"],
                                    "trip_id": trip_id,
                                    "face_index": f["face_index"],
                                    "bbox_json": json.dumps(f["bbox"]),
                                    "detection_score": f["detection_score"],
                                    "embedding_json": json.dumps(f["embedding"]),
                                    "created_at": now_iso(),
                                },
                            )
                        update_rows(
                            "photos",
                            {
                                "width": orig_w,
                                "height": orig_h,
                                "ai_processed": db_bool(True),
                                "faces_detected": len(detected_faces),
                                "processing_error": "",
                            },
                            where={"id": photo["id"]},
                        )
                        total_faces += len(detected_faces)
                    except Exception as exc:
                        update_rows(
                            "photos",
                            {
                                "ai_processed": db_bool(True),
                                "processing_error": str(exc)[:300],
                            },
                            where={"id": photo["id"]},
                        )

                pct = int(round((idx / total) * 85))
                update_rows(
                    "trips",
                    {
                        "ai_progress": pct,
                        "ai_message": f"Detected faces in {idx}/{total} photo(s)...",
                    },
                    where={"id": trip_id},
                )

            # Match only consenting, selfie-verified participants in this trip
            participants = select_all(
                "trip_participants",
                where={
                    "trip_id": trip_id,
                    "consent_given": db_bool(True),
                    "selfie_verified": db_bool(True),
                },
                columns="id",
            )
            for p in participants:
                self.match_participant_against_trip(trip_id, p["id"])

            update_rows(
                "trips",
                {
                    "ai_status": "completed",
                    "ai_progress": 100,
                    "ai_message": f"Completed: {total} photo(s) scanned, {total_faces} face(s) indexed.",
                },
                where={"id": trip_id},
            )
            return {"processed": total, "faces_detected": total_faces}
        except Exception as exc:
            update_rows(
                "trips",
                {
                    "ai_status": "failed",
                    "ai_message": f"Processing failed: {exc}",
                },
                where={"id": trip_id},
            )
            raise


ai_service = FaceAIService()
