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
from app.db import execute, fetch_all, fetch_one, now_iso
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
        trip = fetch_one(
            "SELECT id, match_threshold, uncertain_threshold FROM trips WHERE id = ?",
            (trip_id,),
        )
        participant = fetch_one(
            "SELECT id, selfie_verified, selfie_embedding_json FROM trip_participants WHERE id = ? AND trip_id = ?",
            (participant_id, trip_id),
        )
        if not trip or not participant or not participant["selfie_embedding_json"]:
            return {"matched_count": 0, "uncertain_count": 0}

        if reset_existing_unreported:
            execute(
                "DELETE FROM face_matches WHERE trip_id = ? AND participant_id = ? AND status != 'reported'",
                (trip_id, participant_id),
            )

        selfie_emb = json.loads(participant["selfie_embedding_json"])
        match_thr = float(trip["match_threshold"])
        uncertain_thr = float(trip["uncertain_threshold"])

        faces = fetch_all(
            "SELECT id, photo_id, embedding_json FROM photo_faces WHERE trip_id = ?",
            (trip_id,),
        )

        # Track existing manual decisions so we never overwrite reported/reviewed choices
        existing_rows = fetch_all(
            "SELECT id, photo_face_id, status, reviewed_by FROM face_matches WHERE trip_id = ? AND participant_id = ?",
            (trip_id, participant_id),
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
                    execute("DELETE FROM face_matches WHERE id = ?", (existing["id"],))
                continue

            if existing:
                execute(
                    "UPDATE face_matches SET similarity = ?, status = ? WHERE id = ?",
                    (round(sim, 4), new_status, existing["id"]),
                )
            else:
                execute(
                    """
                    INSERT INTO face_matches (
                        id, trip_id, photo_id, photo_face_id, participant_id, similarity, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        trip_id,
                        face["photo_id"],
                        face["id"],
                        participant_id,
                        round(sim, 4),
                        new_status,
                        now_iso(),
                    ),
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
        trip = fetch_one("SELECT * FROM trips WHERE id = ?", (trip_id,))
        if not trip:
            raise ValueError("Trip not found")

        photos = fetch_all(
            "SELECT * FROM photos WHERE trip_id = ? ORDER BY uploaded_at ASC",
            (trip_id,),
        )
        total = len(photos)
        if total == 0:
            execute(
                "UPDATE trips SET ai_status = ?, ai_progress = ?, ai_message = ? WHERE id = ?",
                ("completed", 100, "No photos to process yet.", trip_id),
            )
            return {"processed": 0, "faces_detected": 0}

        execute(
            "UPDATE trips SET ai_status = ?, ai_progress = ?, ai_message = ? WHERE id = ?",
            ("processing", 0, f"Scanning {total} trip photo(s)...", trip_id),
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

                        # Clear previous faces for this photo if reprocessing
                        execute("DELETE FROM photo_faces WHERE photo_id = ?", (photo["id"],))
                        for f in detected_faces:
                            execute(
                                """
                                INSERT INTO photo_faces (
                                    id, photo_id, trip_id, face_index, bbox_json, detection_score, embedding_json, created_at
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    str(uuid.uuid4()),
                                    photo["id"],
                                    trip_id,
                                    f["face_index"],
                                    json.dumps(f["bbox"]),
                                    f["detection_score"],
                                    json.dumps(f["embedding"]),
                                    now_iso(),
                                ),
                            )
                        execute(
                            """
                            UPDATE photos
                            SET width = ?, height = ?, ai_processed = ?, faces_detected = ?, processing_error = ''
                            WHERE id = ?
                            """,
                            (orig_w, orig_h, 1 if not _is_pg() else True, len(detected_faces), photo["id"]),
                        )
                        total_faces += len(detected_faces)
                    except Exception as exc:
                        execute(
                            "UPDATE photos SET ai_processed = ?, processing_error = ? WHERE id = ?",
                            (1 if not _is_pg() else True, str(exc)[:300], photo["id"]),
                        )

                pct = int(round((idx / total) * 85))
                execute(
                    "UPDATE trips SET ai_progress = ?, ai_message = ? WHERE id = ?",
                    (pct, f"Detected faces in {idx}/{total} photo(s)...", trip_id),
                )

            # Match all verified participants in this trip
            participants = fetch_all(
                "SELECT id FROM trip_participants WHERE trip_id = ? AND selfie_verified = ?",
                (trip_id, True if _is_pg() else 1),
            )
            for p in participants:
                self.match_participant_against_trip(trip_id, p["id"])

            execute(
                "UPDATE trips SET ai_status = ?, ai_progress = ?, ai_message = ? WHERE id = ?",
                (
                    "completed",
                    100,
                    f"Completed: {total} photo(s) scanned, {total_faces} face(s) indexed.",
                    trip_id,
                ),
            )
            return {"processed": total, "faces_detected": total_faces}
        except Exception as exc:
            execute(
                "UPDATE trips SET ai_status = ?, ai_message = ? WHERE id = ?",
                ("failed", f"Processing failed: {exc}", trip_id),
            )
            raise


def _is_pg() -> bool:
    from app.config import settings as cfg

    return cfg.use_postgres


ai_service = FaceAIService()
