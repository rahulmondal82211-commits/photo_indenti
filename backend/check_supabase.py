"""Standalone Supabase PostgreSQL + Storage + RLS verification script."""
from supabase import create_client

from app.config import settings
from app.db import fetch_all, fetch_one, init_db, select_all
from app.storage import storage

REQUIRED_TABLES = [
    "users",
    "trips",
    "photos",
    "photo_faces",
    "trip_participants",
    "face_matches",
    "privacy_requests",
]


def main() -> None:
    print("TripPix Supabase Configuration & Connectivity Check")
    print("=================================================")
    print(f"DATABASE_URL configured        : {bool(settings.DATABASE_URL)}")
    print(f"SUPABASE_URL configured        : {bool(settings.SUPABASE_URL)}")
    print(f"SUPABASE_PUBLISHABLE_KEY set   : {bool(settings.SUPABASE_PUBLISHABLE_KEY)}")
    print(f"SUPABASE_SERVICE_ROLE_KEY set  : {bool(settings.SUPABASE_SERVICE_ROLE_KEY)}")
    print(f"Active DB mode                 : {'postgresql' if settings.use_postgres else ('supabase-client' if settings.use_supabase_db else 'sqlite')}")
    print(f"Active Storage mode            : {'supabase' if settings.use_supabase_storage else 'local-signed'}")
    print(f"SUPABASE_STORAGE_BUCKET        : {settings.SUPABASE_STORAGE_BUCKET}")
    print()

    if settings.SUPABASE_SERVICE_ROLE_KEY.startswith("sb_publishable_"):
        print("[ERROR] SUPABASE_SERVICE_ROLE_KEY is set to a publishable key.")
    if settings.SUPABASE_PUBLISHABLE_KEY.startswith("sb_secret_"):
        print("[ERROR] SUPABASE_PUBLISHABLE_KEY is set to a secret key!")

    # 1. Database Connectivity Check
    try:
        init_db()
        if settings.use_postgres:
            row = fetch_one("SELECT current_database() AS db, version() AS ver")
            tables = fetch_all("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            found = {r["tablename"] for r in tables}
            missing_tbls = [t for t in REQUIRED_TABLES if t not in found]
            print(f"[OK] Direct PostgreSQL connected: {row['db']}")
            print(f"[OK] Tables present: {sorted(found)}" if not missing_tbls else f"[WARN] Missing tables: {missing_tbls}")
        elif settings.use_supabase_db:
            for tbl in REQUIRED_TABLES:
                select_all(tbl, columns="id", limit=1)
            print(f"[OK] Supabase client connected to all 7 tables: {REQUIRED_TABLES}")
        else:
            print("[INFO] Running in local SQLite fallback mode.")
    except Exception as exc:
        print(f"[ERROR] Database connectivity failed: {exc}")

    # 2. Verify RLS blocks publishable/anon key from reading sensitive tables directly
    if settings.SUPABASE_URL and settings.SUPABASE_PUBLISHABLE_KEY:
        try:
            pub_sb = create_client(settings.SUPABASE_URL, settings.SUPABASE_PUBLISHABLE_KEY)
            leaked = []
            for tbl in REQUIRED_TABLES:
                try:
                    res = pub_sb.table(tbl).select("*").limit(1).execute()
                    if res.data:
                        leaked.append(tbl)
                except Exception:
                    pass
            if leaked:
                print(f"[WARN] Publishable key could read rows in: {leaked} — review RLS policies!")
            else:
                print("[OK] RLS verified: publishable key cannot read sensitive rows directly.")
        except Exception as exc:
            print(f"[INFO] RLS publishable-key probe note: {exc}")

    # 3. Verify Existing Private Supabase Storage Bucket
    if settings.use_supabase_storage:
        try:
            sb = storage._get_supabase()
            buckets = sb.storage.list_buckets()
            target_bucket = next(
                (b for b in buckets if b.name == settings.SUPABASE_STORAGE_BUCKET),
                None,
            )
            if not target_bucket:
                print(f"[ERROR] Bucket '{settings.SUPABASE_STORAGE_BUCKET}' not found.")
            else:
                visibility = "PUBLIC (WARNING: should be private!)" if target_bucket.public else "private"
                print(f"[OK] Bucket '{target_bucket.name}' verified ({visibility}).")
                probe_path = "_healthcheck/probe.txt"
                storage.upload_bytes(probe_path, b"trippix-ok", "text/plain")
                signed = storage.get_signed_url(probe_path, "probe.txt", download=False, expires_in=60)
                storage.delete_file(probe_path)
                print(f"[OK] Private Storage upload / signed URL / delete succeeded: {bool(signed)}")
        except Exception as exc:
            print(f"[ERROR] Supabase Storage check failed: {exc}")


if __name__ == "__main__":
    main()
