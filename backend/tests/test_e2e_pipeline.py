import io
import json
import os
import tempfile
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageEnhance

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _make_variant_bytes(src_path: Path, brightness: float = 1.0, crop_frac: float = 0.0) -> bytes:
    """Create a realistic resized/cropped/brightness-adjusted JPEG variant of a portrait."""
    with Image.open(src_path) as img:
        img = img.convert("RGB")
        w, h = img.size
        if crop_frac > 0:
            dx = int(w * crop_frac)
            dy = int(h * crop_frac)
            img = img.crop((dx, dy, w - dx, h - dy))
        if brightness != 1.0:
            img = ImageEnhance.Brightness(img).enhance(brightness)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        return buf.getvalue()


def _make_group_photo_bytes(path_left: Path, path_right: Path) -> bytes:
    """Combine two portraits side-by-side onto a scenic background to simulate a multi-person group photo."""
    with Image.open(path_left) as left, Image.open(path_right) as right:
        left = left.convert("RGB").resize((400, 480))
        right = right.convert("RGB").resize((400, 480))
        canvas = Image.new("RGB", (900, 560), (235, 238, 240))
        canvas.paste(left, (35, 40))
        canvas.paste(right, (465, 40))
        buf = io.BytesIO()
        canvas.save(buf, format="JPEG", quality=92)
        return buf.getvalue()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "")

    # Reload config & db paths for isolated test run
    from app import config, db, storage

    config.settings.DATA_DIR = tmp_path
    config.settings.SQLITE_PATH = tmp_path / "trippix.db"
    config.settings.LOCAL_STORAGE_DIR = tmp_path / "storage"
    config.settings.LOCAL_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    config.settings.DATABASE_URL = ""
    config.settings.SUPABASE_URL = ""
    config.settings.SUPABASE_SERVICE_ROLE_KEY = ""
    config.settings.DEFAULT_ADMIN_EMAIL = "photographer@trippix.app"
    config.settings.DEFAULT_ADMIN_PASSWORD = "TripPixAdmin2026!"
    storage.storage._supabase = None

    from app.main import app

    db.init_db()
    with TestClient(app) as test_client:
        yield test_client


def test_full_multi_participant_ai_workflow(client, tmp_path):
    # 1. Health check confirms real ONNX models loaded
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["yunet_ready"] is True
    assert health.json()["sface_ready"] is True

    # 2. Admin login with seeded photographer account
    login_res = client.post(
        "/api/auth/admin/login",
        json={"email": "photographer@trippix.app", "password": "TripPixAdmin2026!"},
    )
    assert login_res.status_code == 200
    admin_token = login_res.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 3. Create Trip
    trip_res = client.post(
        "/api/admin/trips",
        headers=admin_headers,
        json={
            "title": "Amalfi Group Expedition",
            "destination": "Positano, Italy",
            "start_date": "2026-07-01",
            "end_date": "2026-07-08",
            "match_threshold": 0.38,
            "uncertain_threshold": 0.26,
        },
    )
    assert trip_res.status_code == 201
    trip = trip_res.json()["trip"]
    trip_id = trip["id"]
    trip_code = trip["trip_code"]

    # 4. Bulk Upload Photos (solo A, solo B, solo C, group A+B, and landscape with 0 faces)
    photo_a_bytes = _make_variant_bytes(FIXTURES / "person_a_1.jpg", brightness=1.08, crop_frac=0.05)
    photo_b_bytes = _make_variant_bytes(FIXTURES / "person_b_1.jpg", brightness=0.95, crop_frac=0.05)
    photo_c_bytes = _make_variant_bytes(FIXTURES / "person_c_1.jpg", brightness=1.05, crop_frac=0.04)
    group_ab_bytes = _make_group_photo_bytes(FIXTURES / "person_a_1.jpg", FIXTURES / "person_b_1.jpg")
    landscape_bytes = (FIXTURES / "landscape.jpg").read_bytes()

    upload_res = client.post(
        f"/api/admin/trips/{trip_id}/photos",
        headers=admin_headers,
        files=[
            ("files", ("solo_a.jpg", photo_a_bytes, "image/jpeg")),
            ("files", ("solo_b.jpg", photo_b_bytes, "image/jpeg")),
            ("files", ("solo_c.jpg", photo_c_bytes, "image/jpeg")),
            ("files", ("group_ab.jpg", group_ab_bytes, "image/jpeg")),
            ("files", ("landscape.jpg", landscape_bytes, "image/jpeg")),
        ],
    )
    assert upload_res.status_code == 200
    assert upload_res.json()["uploaded_count"] == 5

    photos_by_name = {p["original_filename"]: p["id"] for p in upload_res.json()["photos"]}

    # 5. Run AI Processing Pipeline (runs synchronously inside TestClient BackgroundTasks)
    ai_res = client.post(
        f"/api/admin/trips/{trip_id}/ai/process",
        headers=admin_headers,
        json={"reprocess_all": True},
    )
    assert ai_res.status_code == 200

    status_res = client.get(f"/api/admin/trips/{trip_id}/ai/status", headers=admin_headers)
    assert status_res.status_code == 200
    ai_status = status_res.json()
    assert ai_status["ai_status"] == "completed"
    assert ai_status["total_photos"] == 5
    assert ai_status["processed_photos"] == 5
    # 1 (A) + 1 (B) + 1 (C) + 2 (Group A+B) + 0 (Landscape) = 5 faces
    assert ai_status["faces_detected"] == 5

    # 6. Participant A registers without consent -> rejected
    bad_reg = client.post(
        "/api/auth/participant/register",
        json={
            "name": "Alice",
            "email": "alice@example.com",
            "password": "password123",
            "trip_code": trip_code,
            "consent_given": False,
        },
    )
    assert bad_reg.status_code == 400

    # 7. Participant A registers with explicit consent & verifies selfie
    reg_a = client.post(
        "/api/auth/participant/register",
        json={
            "name": "Alice",
            "email": "alice@example.com",
            "password": "password123",
            "trip_code": trip_code,
            "consent_given": True,
        },
    )
    assert reg_a.status_code == 201
    alice_token = reg_a.json()["access_token"]
    alice_headers = {"Authorization": f"Bearer {alice_token}"}

    # Landscape (0 faces) as selfie should fail cleanly with 422
    bad_selfie = client.post(
        f"/api/participant/trips/{trip_id}/selfie",
        headers=alice_headers,
        data={"consent_given": "true"},
        files={"file": ("no_face.jpg", landscape_bytes, "image/jpeg")},
    )
    assert bad_selfie.status_code == 422

    # Group photo (2 faces) as selfie should fail cleanly with 422
    multi_selfie = client.post(
        f"/api/participant/trips/{trip_id}/selfie",
        headers=alice_headers,
        data={"consent_given": "true"},
        files={"file": ("two_faces.jpg", group_ab_bytes, "image/jpeg")},
    )
    assert multi_selfie.status_code == 422

    # Valid selfie for Alice (slightly different lighting/crop)
    alice_selfie = _make_variant_bytes(FIXTURES / "person_a_1.jpg", brightness=0.92, crop_frac=0.02)
    selfie_a = client.post(
        f"/api/participant/trips/{trip_id}/selfie",
        headers=alice_headers,
        data={"consent_given": "true"},
        files={"file": ("alice_selfie.jpg", alice_selfie, "image/jpeg")},
    )
    assert selfie_a.status_code == 200
    assert selfie_a.json()["verified"] is True
    assert selfie_a.json()["matched_count"] == 2

    # Confirm raw selfie was NEVER stored on disk
    stored_files = list((tmp_path / "storage").rglob("*"))
    assert all("selfie" not in p.name for p in stored_files)

    # Check Alice's personal gallery contains ONLY solo_a.jpg and group_ab.jpg
    gal_a = client.get(f"/api/participant/trips/{trip_id}/gallery", headers=alice_headers)
    assert gal_a.status_code == 200
    alice_filenames = {p["original_filename"] for p in gal_a.json()["photos"]}
    assert alice_filenames == {"solo_a.jpg", "group_ab.jpg"}
    # Ensure no embedding leaked in JSON
    assert "embedding" not in json.dumps(gal_a.json())

    # 8. Participant B registers & verifies selfie
    reg_b = client.post(
        "/api/auth/participant/register",
        json={
            "name": "Bob",
            "email": "bob@example.com",
            "password": "password123",
            "trip_code": trip_code,
            "consent_given": True,
        },
    )
    assert reg_b.status_code == 201
    bob_headers = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}
    bob_selfie = _make_variant_bytes(FIXTURES / "person_b_1.jpg", brightness=1.1, crop_frac=0.02)
    selfie_b = client.post(
        f"/api/participant/trips/{trip_id}/selfie",
        headers=bob_headers,
        data={"consent_given": "true"},
        files={"file": ("bob_selfie.jpg", bob_selfie, "image/jpeg")},
    )
    assert selfie_b.status_code == 200
    assert selfie_b.json()["matched_count"] == 2

    gal_b = client.get(f"/api/participant/trips/{trip_id}/gallery", headers=bob_headers)
    bob_filenames = {p["original_filename"] for p in gal_b.json()["photos"]}
    assert bob_filenames == {"solo_b.jpg", "group_ab.jpg"}

    # 9. RBAC & Pagination: Alice cannot preview or download Bob's solo photo; pagination works
    p1 = client.get(f"/api/participant/trips/{trip_id}/gallery?page=1&limit=1", headers=alice_headers)
    assert p1.status_code == 200
    assert p1.json()["total_count"] == 2
    assert len(p1.json()["photos"]) == 1

    forbidden = client.get(
        f"/api/participant/trips/{trip_id}/photos/{photos_by_name['solo_b.jpg']}",
        headers=alice_headers,
    )
    assert forbidden.status_code == 403

    forbidden_dl = client.get(
        f"/api/participant/trips/{trip_id}/photos/{photos_by_name['solo_b.jpg']}/download",
        headers=alice_headers,
    )
    assert forbidden_dl.status_code == 403

    unauth_dl = client.get(
        f"/api/participant/trips/{trip_id}/photos/{photos_by_name['solo_a.jpg']}/download"
    )
    assert unauth_dl.status_code == 401

    ok_dl = client.get(
        f"/api/participant/trips/{trip_id}/photos/{photos_by_name['solo_a.jpg']}/download",
        headers=alice_headers,
    )
    assert ok_dl.status_code == 200
    assert ok_dl.content == photo_a_bytes
    assert int(ok_dl.headers.get("content-length", 0)) == len(photo_a_bytes)

    # 10. Signed URL works and tampered token fails
    signed_url = gal_a.json()["photos"][0]["signed_url"]
    media_ok = client.get(signed_url)
    assert media_ok.status_code == 200
    assert len(media_ok.content) > 1000
    media_bad = client.get(signed_url + "tamper")
    assert media_bad.status_code == 403

    # 11. ZIP download contains Alice's 2 matched photos & rejects unauthorized photo_ids
    bad_zip = client.post(
        f"/api/participant/trips/{trip_id}/downloads/zip",
        headers=alice_headers,
        json={"photo_ids": [photos_by_name["solo_b.jpg"]]},
    )
    assert bad_zip.status_code == 403

    zip_res = client.post(
        f"/api/participant/trips/{trip_id}/downloads/zip",
        headers=alice_headers,
        json={},
    )
    assert zip_res.status_code == 200
    assert int(zip_res.headers.get("content-length", 0)) == len(zip_res.content)
    with zipfile.ZipFile(io.BytesIO(zip_res.content), "r") as zf:
        assert set(zf.namelist()) == {"solo_a.jpg", "group_ab.jpg"}

    # 12. Alice reports an incorrect match -> removed from gallery & visible in Admin Review Queue
    rep_res = client.post(
        f"/api/participant/trips/{trip_id}/photos/{photos_by_name['group_ab.jpg']}/report",
        headers=alice_headers,
        json={"reason": "Not me"},
    )
    assert rep_res.status_code == 200
    gal_a_after = client.get(f"/api/participant/trips/{trip_id}/gallery", headers=alice_headers)
    assert {p["original_filename"] for p in gal_a_after.json()["photos"]} == {"solo_a.jpg"}

    rev_res = client.get(f"/api/admin/trips/{trip_id}/ai/reviews?status=reported", headers=admin_headers)
    assert rev_res.status_code == 200
    assert len(rev_res.json()["reviews"]) == 1
    match_id = rev_res.json()["reviews"][0]["match_id"]

    # Admin rejects reported match
    dec_res = client.post(
        f"/api/admin/trips/{trip_id}/ai/reviews/{match_id}",
        headers=admin_headers,
        json={"decision": "reject"},
    )
    assert dec_res.status_code == 200
    assert dec_res.json()["status"] == "rejected"

    # 13. Alice withdraws consent & deletes her face data -> gallery cleared & consent/selfie reset
    del_face = client.delete(f"/api/participant/trips/{trip_id}/face-data", headers=alice_headers)
    assert del_face.status_code == 200
    gal_a_cleared = client.get(f"/api/participant/trips/{trip_id}/gallery", headers=alice_headers)
    assert gal_a_cleared.json()["participant"]["consent_given"] is False
    assert gal_a_cleared.json()["participant"]["selfie_verified"] is False
    assert gal_a_cleared.json()["photos"] == []

    # 14. Uncertain match threshold routing: raise match_threshold above Bob's group similarity to test uncertain review queue
    # First lower threshold on a fresh check: verify uncertain matches are NOT auto-published to Bob's gallery
    from app.ai_service import ai_service as _svc
    # Verify confidence_percent is returned on Bob's gallery
    gal_b_check = client.get(f"/api/participant/trips/{trip_id}/gallery", headers=bob_headers)
    assert all(0.0 < p["confidence_percent"] <= 100.0 for p in gal_b_check.json()["photos"])
