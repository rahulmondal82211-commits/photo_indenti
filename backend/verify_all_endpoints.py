"""End-to-end verification of every API endpoint through the live Vite proxy -> FastAPI -> Supabase DB & Storage."""
import io
import json
import time
import uuid
import zipfile
from pathlib import Path

import httpx
from PIL import Image, ImageEnhance, ImageFilter

from app.db import delete_rows

BASE_URL = "http://127.0.0.1:5173"
FIXTURES = Path("tests/fixtures")


def _make_variant(path: Path, brightness: float = 1.0, crop_frac: float = 0.0, blur: float = 0.0, rotate: float = 0.0) -> bytes:
    with Image.open(path) as img:
        img = img.convert("RGB")
        w, h = img.size
        if crop_frac > 0:
            dx, dy = int(w * crop_frac), int(h * crop_frac)
            img = img.crop((dx, dy, w - dx, h - dy))
        if rotate != 0.0:
            img = img.rotate(rotate, expand=True, fillcolor=(128, 128, 128))
        if brightness != 1.0:
            img = ImageEnhance.Brightness(img).enhance(brightness)
        if blur > 0:
            img = img.filter(ImageFilter.GaussianBlur(radius=blur))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        return buf.getvalue()


def _make_group(left_path: Path, right_path: Path) -> bytes:
    with Image.open(left_path) as left, Image.open(right_path) as right:
        left = left.convert("RGB").resize((400, 480))
        right = right.convert("RGB").resize((400, 480))
        canvas = Image.new("RGB", (900, 560), (235, 238, 240))
        canvas.paste(left, (35, 40))
        canvas.paste(right, (465, 40))
        buf = io.BytesIO()
        canvas.save(buf, format="JPEG", quality=92)
        return buf.getvalue()


def main() -> None:
    suffix = uuid.uuid4().hex[:8]
    admin_email = f"e2e_admin_{suffix}@trippix.local"
    alice_email = f"e2e_alice_{suffix}@trippix.local"
    bob_email = f"e2e_bob_{suffix}@trippix.local"
    password = "TestPassword2026!"

    admin_id = None
    trip_id = None

    with httpx.Client(base_url=BASE_URL, timeout=30.0) as c:
        try:
            # 1. Health & Frontend Index
            idx = c.get("/")
            assert idx.status_code == 200
            health = c.get("/api/health").json()
            print("[OK] Health via Vite proxy:", health)
            assert health["database"] == "supabase"
            assert health["storage"] == "supabase"

            # 2. Admin Register, Login & Me
            r = c.post(
                "/api/auth/admin/register",
                json={"name": "E2E Photographer", "email": admin_email, "password": password},
            )
            assert r.status_code == 201, r.text
            admin_id = r.json()["user"]["id"]

            r = c.post("/api/auth/admin/login", json={"email": admin_email, "password": password})
            assert r.status_code == 200, r.text
            admin_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
            assert c.get("/api/auth/me", headers=admin_headers).status_code == 200
            print("[OK] Admin auth (register/login/me)")

            # 3. Create Trip, List Trips, Get Trip, Patch Trip, Regenerate Code, Public Lookup
            r = c.post(
                "/api/admin/trips",
                headers=admin_headers,
                json={"title": "Live Integration Trip", "destination": "Goa", "match_threshold": 0.38, "uncertain_threshold": 0.26},
            )
            assert r.status_code == 201, r.text
            trip = r.json()["trip"]
            trip_id = trip["id"]

            r = c.patch(f"/api/admin/trips/{trip_id}", headers=admin_headers, json={"description": "Sunset batch"})
            assert r.status_code == 200

            r = c.post(f"/api/admin/trips/{trip_id}/regenerate-code", headers=admin_headers)
            assert r.status_code == 200
            trip_code = r.json()["trip"]["trip_code"]

            r = c.get(f"/api/admin/trips/{trip_id}", headers=admin_headers)
            assert r.status_code == 200

            r = c.get(f"/api/trips/code/{trip_code}")
            assert r.status_code == 200
            print(f"[OK] Trip CRUD + code lookup ({trip_code})")

            # 4. Bulk Upload Photos -> Supabase Storage + Supabase photos table
            photo_a = _make_variant(FIXTURES / "person_a_1.jpg", brightness=1.08, crop_frac=0.05)
            photo_b = _make_variant(FIXTURES / "person_b_1.jpg", brightness=0.95, crop_frac=0.05)
            group_ab = _make_group(FIXTURES / "person_a_1.jpg", FIXTURES / "person_b_1.jpg")
            landscape = (FIXTURES / "landscape.jpg").read_bytes()

            up = c.post(
                f"/api/admin/trips/{trip_id}/photos",
                headers=admin_headers,
                files=[
                    ("files", ("solo_a.jpg", photo_a, "image/jpeg")),
                    ("files", ("solo_b.jpg", photo_b, "image/jpeg")),
                    ("files", ("group_ab.jpg", group_ab, "image/jpeg")),
                    ("files", ("landscape.jpg", landscape, "image/jpeg")),
                ],
            )
            assert up.status_code == 200, up.text
            assert up.json()["uploaded_count"] == 4
            by_name = {p["original_filename"]: p["id"] for p in up.json()["photos"]}

            list_p = c.get(f"/api/admin/trips/{trip_id}/photos", headers=admin_headers)
            assert list_p.status_code == 200 and len(list_p.json()["photos"]) == 4

            trips_list = c.get("/api/admin/trips", headers=admin_headers).json()["trips"]
            current_trip = next(t for t in trips_list if t["id"] == trip_id)
            assert len(current_trip["recent_photos"]) == 4
            assert httpx.get(current_trip["recent_photos"][0]["signed_url"]).status_code == 200
            print("[OK] Bulk upload, metadata in Supabase, and Admin Dashboard recent_photos signed URLs")

            # 5. AI Processing & Polling
            ai_start = c.post(f"/api/admin/trips/{trip_id}/ai/process", headers=admin_headers, json={"reprocess_all": True})
            assert ai_start.status_code == 200
            ai_status = None
            for _ in range(90):
                st = c.get(f"/api/admin/trips/{trip_id}/ai/status", headers=admin_headers).json()
                if st["ai_status"] in ("completed", "failed"):
                    ai_status = st
                    break
                time.sleep(1.0)
            assert ai_status is not None and ai_status["ai_status"] == "completed" and ai_status["faces_detected"] == 4, ai_status
            print(f"[OK] AI processing completed ({ai_status['faces_detected']} faces indexed)")

            # 6. Participant Registration, Login, Join Trip & Selfie Verification
            ra = c.post(
                "/api/auth/participant/register",
                json={"name": "Alice E2E", "email": alice_email, "password": password, "trip_code": trip_code, "consent_given": True},
            )
            assert ra.status_code == 201, ra.text
            alice_headers = {"Authorization": f"Bearer {ra.json()['access_token']}"}

            rb = c.post(
                "/api/auth/participant/register",
                json={"name": "Bob E2E", "email": bob_email, "password": password, "trip_code": trip_code, "consent_given": True},
            )
            assert rb.status_code == 201, rb.text

            rb_login = c.post("/api/auth/participant/login", json={"email": bob_email, "password": password, "trip_code": trip_code})
            assert rb_login.status_code == 200
            bob_headers = {"Authorization": f"Bearer {rb_login.json()['access_token']}"}

            assert c.post("/api/participant/join-trip", headers=alice_headers, json={"trip_code": trip_code, "consent_given": True}).status_code == 200
            assert len(c.get("/api/participant/trips", headers=alice_headers).json()["trips"]) == 1

            alice_selfie = _make_variant(FIXTURES / "person_a_1.jpg", brightness=0.92, crop_frac=0.02)
            sa = c.post(
                f"/api/participant/trips/{trip_id}/selfie",
                headers=alice_headers,
                data={"consent_given": "true"},
                files={"file": ("alice.jpg", alice_selfie, "image/jpeg")},
            )
            assert sa.status_code == 200 and sa.json()["matched_count"] == 2, sa.text

            bob_selfie = _make_variant(FIXTURES / "person_b_1.jpg", brightness=1.1, crop_frac=0.02)
            sb = c.post(
                f"/api/participant/trips/{trip_id}/selfie",
                headers=bob_headers,
                data={"consent_given": "true"},
                files={"file": ("bob.jpg", bob_selfie, "image/jpeg")},
            )
            assert sb.status_code == 200 and sb.json()["matched_count"] == 2, sb.text
            print("[OK] Participant registration, login, and selfie matching")

            # 7. Secure Galleries, Pagination, Photo Preview, RBAC & Signed/Authorized Downloads
            ga = c.get(f"/api/participant/trips/{trip_id}/gallery", headers=alice_headers)
            assert ga.status_code == 200
            assert {p["original_filename"] for p in ga.json()["photos"]} == {"solo_a.jpg", "group_ab.jpg"}
            assert "embedding" not in json.dumps(ga.json())

            ga_page1 = c.get(f"/api/participant/trips/{trip_id}/gallery?page=1&limit=1", headers=alice_headers)
            assert ga_page1.status_code == 200 and ga_page1.json()["total_count"] == 2 and len(ga_page1.json()["photos"]) == 1

            assert c.get(f"/api/participant/trips/{trip_id}/photos/{by_name['solo_a.jpg']}", headers=alice_headers).status_code == 200
            assert c.get(f"/api/participant/trips/{trip_id}/photos/{by_name['solo_b.jpg']}", headers=alice_headers).status_code == 403
            assert c.get(f"/api/participant/trips/{trip_id}/photos/{by_name['solo_b.jpg']}/download", headers=alice_headers).status_code == 403
            assert c.get(f"/api/participant/trips/{trip_id}/photos/{by_name['solo_a.jpg']}/download").status_code == 401

            single_dl = c.get(f"/api/participant/trips/{trip_id}/photos/{by_name['solo_a.jpg']}/download", headers=alice_headers)
            assert single_dl.status_code == 200 and single_dl.content == photo_a

            dl = c.get(f"/api/participant/trips/{trip_id}/downloads", headers=alice_headers)
            assert dl.status_code == 200 and len(dl.json()["photos"]) == 2

            assert c.post(f"/api/participant/trips/{trip_id}/downloads/zip", headers=alice_headers, json={"photo_ids": [by_name["solo_b.jpg"]]}).status_code == 403
            zr = c.post(f"/api/participant/trips/{trip_id}/downloads/zip", headers=alice_headers, json={})
            assert zr.status_code == 200 and int(zr.headers.get("content-length", 0)) == len(zr.content)
            with zipfile.ZipFile(io.BytesIO(zr.content), "r") as zf:
                assert set(zf.namelist()) == {"solo_a.jpg", "group_ab.jpg"}
            print("[OK] Personal galleries, pagination, authorized individual & ZIP downloads, and 401/403 RBAC isolation")

            # 8. Report Incorrect Match + Uncertain Match Manual Review + Participants List
            rep = c.post(f"/api/participant/trips/{trip_id}/photos/{by_name['group_ab.jpg']}/report", headers=alice_headers, json={"reason": "Test report"})
            assert rep.status_code == 200

            revs = c.get(f"/api/admin/trips/{trip_id}/ai/reviews?status=reported", headers=admin_headers).json()["reviews"]
            assert len(revs) == 1
            assert c.post(f"/api/admin/trips/{trip_id}/ai/reviews/{revs[0]['match_id']}", headers=admin_headers, json={"decision": "reject"}).status_code == 200

            # Test uncertain match queue: set match_threshold=0.80 & uncertain_threshold=0.30 and upload a tilted/blurred selfie of Bob (~0.76 similarity)
            assert c.patch(f"/api/admin/trips/{trip_id}", headers=admin_headers, json={"match_threshold": 0.80, "uncertain_threshold": 0.30}).status_code == 200
            bob_blur_selfie = _make_variant(FIXTURES / "person_b_1.jpg", brightness=0.60, blur=6.0, rotate=25.0)
            sb_unc = c.post(
                f"/api/participant/trips/{trip_id}/selfie",
                headers=bob_headers,
                data={"consent_given": "true"},
                files={"file": ("bob_uncertain.jpg", bob_blur_selfie, "image/jpeg")},
            )
            assert sb_unc.status_code == 200, sb_unc.text
            assert sb_unc.json()["matched_count"] == 0, sb_unc.json()
            assert sb_unc.json()["uncertain_count"] >= 1, sb_unc.json()
            # Uncertain matches must NOT appear in Bob's gallery
            gb_unc = c.get(f"/api/participant/trips/{trip_id}/gallery", headers=bob_headers).json()
            assert gb_unc["photos"] == []

            # Admin manually reviews and approves one uncertain match
            unc_revs = c.get(f"/api/admin/trips/{trip_id}/ai/reviews?status=uncertain", headers=admin_headers).json()["reviews"]
            assert len(unc_revs) >= 1
            assert c.post(f"/api/admin/trips/{trip_id}/ai/reviews/{unc_revs[0]['match_id']}", headers=admin_headers, json={"decision": "approve"}).status_code == 200
            gb_after_approve = c.get(f"/api/participant/trips/{trip_id}/gallery", headers=bob_headers).json()
            assert len(gb_after_approve["photos"]) == 1

            parts = c.get(f"/api/admin/trips/{trip_id}/participants", headers=admin_headers).json()["participants"]
            assert len(parts) == 2
            print("[OK] Report match, Uncertain match manual review (hidden until approved), and Trip Participants list")

            # 9. Deletions (Face Data, Photo, Participant, Account, Trip)
            assert c.delete(f"/api/participant/trips/{trip_id}/face-data", headers=alice_headers).status_code == 200
            assert c.delete(f"/api/admin/trips/{trip_id}/photos/{by_name['landscape.jpg']}", headers=admin_headers).status_code == 200
            bob_part_id = next(p["id"] for p in parts if p["email"] == bob_email)
            assert c.delete(f"/api/admin/trips/{trip_id}/participants/{bob_part_id}", headers=admin_headers).status_code == 200
            assert c.delete("/api/participant/account", headers=alice_headers).status_code == 200
            assert c.delete("/api/participant/account", headers=bob_headers).status_code == 200
            print("[OK] Face-data deletion, photo deletion, participant removal & account deletion")
        finally:
            if trip_id and admin_id:
                c.delete(f"/api/admin/trips/{trip_id}", headers={"Authorization": f"Bearer {c.post('/api/auth/admin/login', json={'email': admin_email, 'password': password}).json()['access_token']}"})
            if admin_id:
                delete_rows("users", where={"id": admin_id})
            delete_rows("privacy_requests", where={"user_id": admin_id})
            print("[OK] Cleanup completed")


if __name__ == "__main__":
    main()
