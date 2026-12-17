"""Live integration test for Supabase Storage ('trippix-photos') upload, DB metadata, signed URL retrieval, and cleanup."""
import uuid
from pathlib import Path
import httpx
from fastapi.testclient import TestClient

from app.config import settings
from app.db import delete_rows, init_db, select_one
from app.main import app


def main() -> None:
    init_db()
    sample_path = Path("tests/fixtures/person_a_1.jpg")
    sample_bytes = sample_path.read_bytes()
    temp_email = f"storage_probe_{uuid.uuid4().hex[:8]}@trippix.local"

    with TestClient(app) as client:
        health = client.get("/api/health").json()
        print("Health:", health)
        assert health["storage"] == "supabase", f"Expected supabase storage, got {health['storage']}"
        assert health["database"] in ("supabase", "postgresql"), f"Expected supabase DB, got {health['database']}"

        reg = client.post(
            "/api/auth/admin/register",
            json={
                "name": "Storage Probe Admin",
                "email": temp_email,
                "password": "ProbePassword123!",
            },
        )
        assert reg.status_code == 201, f"Admin register failed: {reg.text}"
        admin_id = reg.json()["user"]["id"]
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        trip_res = client.post(
            "/api/admin/trips",
            headers=headers,
            json={"title": "Supabase Storage Verification Trip"},
        )
        assert trip_res.status_code == 201, f"Create trip failed: {trip_res.text}"
        trip_id = trip_res.json()["trip"]["id"]

        try:
            up = client.post(
                f"/api/admin/trips/{trip_id}/photos",
                headers=headers,
                files=[("files", ("sample_trip_photo.jpg", sample_bytes, "image/jpeg"))],
            )
            assert up.status_code == 200, f"Upload failed: {up.text}"
            photo = up.json()["photos"][0]
            print(
                f"Uploaded photo id={photo['id']} size={photo['size_bytes']}B dims={photo['width']}x{photo['height']}"
            )
            print("Signed URL prefix:", photo["signed_url"].split("?")[0])

            # Confirm metadata saved in photos table
            db_row = select_one(
                "photos",
                {"id": photo["id"]},
                columns="id, trip_id, storage_path, original_filename, mime_type, size_bytes, width, height",
            )
            assert db_row is not None, "Photo metadata row missing in photos table"
            print("Photos table row:", db_row)

            # Confirm signed URL retrieves the exact uploaded bytes
            fetched = httpx.get(photo["signed_url"], timeout=20)
            assert fetched.status_code == 200, f"Signed URL fetch failed: {fetched.status_code}"
            assert fetched.content == sample_bytes, "Downloaded bytes do not match uploaded bytes"
            print(f"Signed URL retrieval OK: HTTP 200, {len(fetched.content)} bytes verified")

            # Confirm unsigned public URL is rejected because trippix-photos is private
            public_url = (
                f"{settings.SUPABASE_URL}/storage/v1/object/public/"
                f"{settings.SUPABASE_STORAGE_BUCKET}/{db_row['storage_path']}"
            )
            pub_resp = httpx.get(public_url, timeout=15)
            print("Unsigned public URL status (private bucket check):", pub_resp.status_code)
            assert pub_resp.status_code in (400, 403, 404)
        finally:
            del_res = client.delete(f"/api/admin/trips/{trip_id}", headers=headers)
            delete_rows("users", where={"id": admin_id})
            print("Cleanup delete trip status:", del_res.status_code)


if __name__ == "__main__":
    main()
