import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Optional

import psycopg2
from psycopg2.extras import RealDictCursor

from app.config import settings
from app.supabase_client import get_supabase_client

_sqlite_lock = threading.RLock()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def db_bool(value: bool) -> Any:
    return bool(value) if settings.use_postgres_types else (1 if value else 0)


def _adapt_sql(sql: str) -> str:
    if settings.use_postgres:
        return sql.replace("?", "%s")
    return sql


@contextmanager
def get_conn():
    if settings.use_postgres:
        connect_kwargs: dict[str, Any] = {
            "cursor_factory": RealDictCursor,
            "connect_timeout": 10,
        }
        if "supabase" in settings.DATABASE_URL.lower() and "sslmode=" not in settings.DATABASE_URL.lower():
            connect_kwargs["sslmode"] = "require"
        conn = psycopg2.connect(settings.DATABASE_URL, **connect_kwargs)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    else:
        with _sqlite_lock:
            conn = sqlite3.connect(str(settings.SQLITE_PATH), check_same_thread=False, timeout=30.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()


def _row_to_dict(row: Any) -> Optional[dict]:
    if row is None:
        return None
    d = dict(row)
    for k, v in d.items():
        if isinstance(v, datetime):
            d[k] = v.isoformat()
    return d


def fetch_one(sql: str, params: tuple = ()) -> Optional[dict]:
    adapted = _adapt_sql(sql)
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(adapted, params)
        row = cur.fetchone()
        return _row_to_dict(row)


def fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    adapted = _adapt_sql(sql)
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(adapted, params)
        rows = cur.fetchall()
        return [_row_to_dict(r) for r in rows]


def execute(sql: str, params: tuple = ()) -> int:
    adapted = _adapt_sql(sql)
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(adapted, params)
        return cur.rowcount


# ============================================================================
# Unified Multi-Backend Repository Helpers (Postgres / Supabase Client / SQLite)
# ============================================================================


def _apply_sb_filters(query: Any, where: Optional[dict] = None, neq: Optional[dict] = None, in_filters: Optional[dict] = None) -> Any:
    if where:
        for col, val in where.items():
            if val is None:
                query = query.is_(col, "null")
            else:
                query = query.eq(col, val)
    if neq:
        for col, val in neq.items():
            query = query.neq(col, val)
    if in_filters:
        for col, vals in in_filters.items():
            query = query.in_(col, list(vals))
    return query


def _build_sql_where(
    where: Optional[dict] = None,
    neq: Optional[dict] = None,
    in_filters: Optional[dict] = None,
) -> tuple[str, list]:
    clauses = []
    params: list = []
    if where:
        for col, val in where.items():
            if val is None:
                clauses.append(f"{col} IS NULL")
            else:
                clauses.append(f"{col} = ?")
                params.append(val)
    if neq:
        for col, val in neq.items():
            clauses.append(f"{col} != ?")
            params.append(val)
    if in_filters:
        for col, vals in in_filters.items():
            val_list = list(vals)
            if not val_list:
                clauses.append("1 = 0")
            else:
                placeholders = ", ".join("?" for _ in val_list)
                clauses.append(f"{col} IN ({placeholders})")
                params.extend(val_list)
    if not clauses:
        return "", params
    return " WHERE " + " AND ".join(clauses), params


def select_all(
    table: str,
    where: Optional[dict] = None,
    neq: Optional[dict] = None,
    in_filters: Optional[dict] = None,
    columns: str = "*",
    order_by: Optional[str] = None,
    limit: Optional[int] = None,
) -> list[dict]:
    if settings.use_supabase_db:
        sb = get_supabase_client()

        def _build_query():
            q = sb.table(table).select(columns)
            q = _apply_sb_filters(q, where=where, neq=neq, in_filters=in_filters)
            if order_by:
                parts = order_by.strip().split()
                col = parts[0]
                desc = len(parts) > 1 and parts[1].upper() == "DESC"
                q = q.order(col, desc=desc)
            return q

        if limit is not None:
            res = _build_query().limit(limit).execute()
            return list(res.data or [])

        # Paginate through PostgREST's 1,000-row default cap so large albums never truncate
        all_rows: list[dict] = []
        page_size = 1000
        offset = 0
        while True:
            res = _build_query().range(offset, offset + page_size - 1).execute()
            batch = list(res.data or [])
            all_rows.extend(batch)
            if len(batch) < page_size:
                break
            offset += page_size
        return all_rows

    where_sql, params = _build_sql_where(where=where, neq=neq, in_filters=in_filters)
    order_sql = f" ORDER BY {order_by}" if order_by else ""
    limit_sql = f" LIMIT {int(limit)}" if limit is not None else ""
    return fetch_all(f"SELECT {columns} FROM {table}{where_sql}{order_sql}{limit_sql}", tuple(params))


def select_one(
    table: str,
    where: Optional[dict] = None,
    columns: str = "*",
) -> Optional[dict]:
    rows = select_all(table, where=where, columns=columns, limit=1)
    return rows[0] if rows else None


def insert_row(table: str, data: dict) -> dict:
    if settings.use_supabase_db:
        sb = get_supabase_client()
        res = sb.table(table).insert(data).execute()
        return res.data[0] if res.data else data

    cols = ", ".join(data.keys())
    placeholders = ", ".join("?" for _ in data)
    execute(f"INSERT INTO {table} ({cols}) VALUES ({placeholders})", tuple(data.values()))
    return data


def update_rows(
    table: str,
    values: dict,
    where: Optional[dict] = None,
    neq: Optional[dict] = None,
) -> int:
    if settings.use_supabase_db:
        sb = get_supabase_client()
        q = sb.table(table).update(values)
        q = _apply_sb_filters(q, where=where, neq=neq)
        res = q.execute()
        return len(res.data or [])

    set_sql = ", ".join(f"{k} = ?" for k in values.keys())
    where_sql, where_params = _build_sql_where(where=where, neq=neq)
    params = list(values.values()) + where_params
    return execute(f"UPDATE {table} SET {set_sql}{where_sql}", tuple(params))


def delete_rows(
    table: str,
    where: Optional[dict] = None,
    neq: Optional[dict] = None,
) -> int:
    if settings.use_supabase_db:
        sb = get_supabase_client()
        q = sb.table(table).delete()
        q = _apply_sb_filters(q, where=where, neq=neq)
        res = q.execute()
        return len(res.data or [])

    where_sql, params = _build_sql_where(where=where, neq=neq)
    return execute(f"DELETE FROM {table}{where_sql}", tuple(params))


# ============================================================================
# Domain Queries (Consistent Across Postgres, Supabase Client & SQLite)
# ============================================================================


def get_trip_counts(trip_id: str) -> dict:
    if settings.use_supabase_db:
        photos = select_all(
            "photos",
            where={"trip_id": trip_id},
            columns="id, ai_processed, faces_detected, processing_error",
        )
        parts = select_all("trip_participants", where={"trip_id": trip_id}, columns="id")
        uncertain = select_all(
            "face_matches",
            where={"trip_id": trip_id},
            in_filters={"status": ["uncertain", "reported"]},
            columns="id",
        )
        return {
            "photo_count": len(photos),
            "processed_photos": sum(1 for p in photos if p.get("ai_processed")),
            "failed_photos": sum(1 for p in photos if (p.get("processing_error") or "").strip()),
            "faces_count": sum(int(p.get("faces_detected") or 0) for p in photos),
            "participant_count": len(parts),
            "uncertain_count": len(uncertain),
        }

    if settings.use_postgres:
        photo_row = fetch_one(
            """
            SELECT
                COUNT(*) AS cnt,
                COALESCE(SUM(CASE WHEN ai_processed THEN 1 ELSE 0 END), 0) AS processed,
                COALESCE(SUM(CASE WHEN COALESCE(processing_error, '') != '' THEN 1 ELSE 0 END), 0) AS failed,
                COALESCE(SUM(faces_detected), 0) AS faces
            FROM photos WHERE trip_id = ?
            """,
            (trip_id,),
        )
    else:
        photo_row = fetch_one(
            """
            SELECT
                COUNT(*) AS cnt,
                COALESCE(SUM(CASE WHEN ai_processed = 1 THEN 1 ELSE 0 END), 0) AS processed,
                COALESCE(SUM(CASE WHEN COALESCE(processing_error, '') != '' THEN 1 ELSE 0 END), 0) AS failed,
                COALESCE(SUM(faces_detected), 0) AS faces
            FROM photos WHERE trip_id = ?
            """,
            (trip_id,),
        )
    part_row = fetch_one("SELECT COUNT(*) AS cnt FROM trip_participants WHERE trip_id = ?", (trip_id,))
    uncertain_row = fetch_one(
        "SELECT COUNT(*) AS cnt FROM face_matches WHERE trip_id = ? AND status IN ('uncertain', 'reported')",
        (trip_id,),
    )
    return {
        "photo_count": int(photo_row["cnt"]) if photo_row else 0,
        "processed_photos": int(photo_row["processed"]) if photo_row else 0,
        "failed_photos": int(photo_row["failed"]) if photo_row else 0,
        "faces_count": int(photo_row["faces"]) if photo_row else 0,
        "participant_count": int(part_row["cnt"]) if part_row else 0,
        "uncertain_count": int(uncertain_row["cnt"]) if uncertain_row else 0,
    }


def get_ai_status_counts(trip_id: str) -> dict:
    if settings.use_supabase_db:
        photos = select_all(
            "photos",
            where={"trip_id": trip_id},
            columns="id, ai_processed, faces_detected",
        )
        matches = select_all("face_matches", where={"trip_id": trip_id}, columns="status")
        by_status: dict[str, int] = {}
        for m in matches:
            st = m["status"]
            by_status[st] = by_status.get(st, 0) + 1
        return {
            "total_photos": len(photos),
            "processed_photos": sum(1 for p in photos if p.get("ai_processed")),
            "faces_detected": sum(int(p.get("faces_detected") or 0) for p in photos),
            "by_status": by_status,
        }

    if settings.use_postgres:
        photo_stats = fetch_one(
            """
            SELECT
                COUNT(*) AS total_photos,
                COALESCE(SUM(CASE WHEN ai_processed THEN 1 ELSE 0 END), 0) AS processed_photos,
                COALESCE(SUM(faces_detected), 0) AS faces_detected
            FROM photos WHERE trip_id = ?
            """,
            (trip_id,),
        )
    else:
        photo_stats = fetch_one(
            """
            SELECT
                COUNT(*) AS total_photos,
                COALESCE(SUM(CASE WHEN ai_processed = 1 THEN 1 ELSE 0 END), 0) AS processed_photos,
                COALESCE(SUM(faces_detected), 0) AS faces_detected
            FROM photos WHERE trip_id = ?
            """,
            (trip_id,),
        )
    match_counts = fetch_all(
        "SELECT status, COUNT(*) AS cnt FROM face_matches WHERE trip_id = ? GROUP BY status",
        (trip_id,),
    )
    return {
        "total_photos": int(photo_stats["total_photos"]) if photo_stats else 0,
        "processed_photos": int(photo_stats["processed_photos"]) if photo_stats else 0,
        "faces_detected": int(photo_stats["faces_detected"]) if photo_stats else 0,
        "by_status": {r["status"]: int(r["cnt"]) for r in match_counts},
    }


def get_ai_reviews(trip_id: str, status_filter: str) -> list[dict]:
    if settings.use_supabase_db:
        in_filters = None
        where = {"trip_id": trip_id}
        if status_filter == "pending":
            in_filters = {"status": ["uncertain", "reported"]}
        elif status_filter in ("uncertain", "reported", "matched", "rejected"):
            where["status"] = status_filter

        matches = select_all("face_matches", where=where, in_filters=in_filters)
        if not matches:
            return []

        photos_by_id = {
            p["id"]: p
            for p in select_all("photos", where={"trip_id": trip_id}, columns="id, storage_path, original_filename")
        }
        faces_by_id = {
            f["id"]: f
            for f in select_all("photo_faces", where={"trip_id": trip_id}, columns="id, bbox_json")
        }
        parts = select_all("trip_participants", where={"trip_id": trip_id}, columns="id, user_id")
        user_ids = list({p["user_id"] for p in parts})
        users_by_id = (
            {
                u["id"]: u
                for u in select_all("users", in_filters={"id": user_ids}, columns="id, name, email")
            }
            if user_ids
            else {}
        )
        part_by_id = {p["id"]: p for p in parts}

        rows = []
        for m in matches:
            photo = photos_by_id.get(m["photo_id"])
            face = faces_by_id.get(m["photo_face_id"])
            part = part_by_id.get(m["participant_id"])
            user = users_by_id.get(part["user_id"]) if part else None
            if not (photo and face and part and user):
                continue
            rows.append(
                {
                    "match_id": m["id"],
                    "photo_id": m["photo_id"],
                    "photo_face_id": m["photo_face_id"],
                    "participant_id": m["participant_id"],
                    "similarity": float(m["similarity"]),
                    "status": m["status"],
                    "report_reason": m.get("report_reason") or "",
                    "created_at": m["created_at"],
                    "storage_path": photo["storage_path"],
                    "original_filename": photo["original_filename"],
                    "bbox_json": face["bbox_json"],
                    "participant_name": user["name"],
                    "participant_email": user["email"],
                }
            )
        priority = {"reported": 0, "uncertain": 1}
        rows.sort(key=lambda r: (priority.get(r["status"], 2), -r["similarity"]))
        return rows

    where_extra = ""
    params: list = [trip_id]
    if status_filter == "pending":
        where_extra = "AND fm.status IN ('uncertain', 'reported')"
    elif status_filter in ("uncertain", "reported", "matched", "rejected"):
        where_extra = "AND fm.status = ?"
        params.append(status_filter)

    return fetch_all(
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


def get_trip_participants_with_counts(trip_id: str) -> list[dict]:
    if settings.use_supabase_db:
        parts = select_all(
            "trip_participants",
            where={"trip_id": trip_id},
            columns="id, user_id, consent_given, consent_timestamp, selfie_verified, joined_at",
            order_by="joined_at DESC",
        )
        if not parts:
            return []
        user_ids = list({p["user_id"] for p in parts})
        users_by_id = {
            u["id"]: u
            for u in select_all("users", in_filters={"id": user_ids}, columns="id, name, email")
        }
        matches = select_all(
            "face_matches",
            where={"trip_id": trip_id},
            in_filters={"status": ["matched", "uncertain"]},
            columns="participant_id, photo_id, status",
        )
        matched_photos: dict[str, set[str]] = {}
        uncertain_photos: dict[str, set[str]] = {}
        for m in matches:
            pid = m["participant_id"]
            if m["status"] == "matched":
                matched_photos.setdefault(pid, set()).add(m["photo_id"])
            else:
                uncertain_photos.setdefault(pid, set()).add(m["photo_id"])

        out = []
        for p in parts:
            u = users_by_id.get(p["user_id"])
            if not u:
                continue
            out.append(
                {
                    "id": p["id"],
                    "user_id": p["user_id"],
                    "consent_given": bool(p["consent_given"]),
                    "consent_timestamp": p["consent_timestamp"],
                    "selfie_verified": bool(p["selfie_verified"]),
                    "joined_at": p["joined_at"],
                    "name": u["name"],
                    "email": u["email"],
                    "matched_count": len(matched_photos.get(p["id"], set())),
                    "uncertain_count": len(uncertain_photos.get(p["id"], set())),
                }
            )
        return out

    return fetch_all(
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


def get_participant_matched_photos(trip_id: str, participant_id: str) -> list[dict]:
    if settings.use_supabase_db:
        matches = select_all(
            "face_matches",
            where={"trip_id": trip_id, "participant_id": participant_id, "status": "matched"},
            columns="photo_id, similarity",
        )
        if not matches:
            return []
        max_sim: dict[str, float] = {}
        for m in matches:
            pid = m["photo_id"]
            sim = float(m["similarity"] or 0.0)
            if pid not in max_sim or sim > max_sim[pid]:
                max_sim[pid] = sim

        photos = select_all(
            "photos",
            where={"trip_id": trip_id},
            in_filters={"id": list(max_sim.keys())},
            columns="id, trip_id, storage_path, original_filename, mime_type, size_bytes, width, height, faces_detected, uploaded_at",
            order_by="uploaded_at DESC",
        )
        for p in photos:
            p["similarity"] = max_sim.get(p["id"], 0.0)
        return photos

    return fetch_all(
        """
        SELECT
            p.id,
            p.trip_id,
            p.storage_path,
            p.original_filename,
            p.mime_type,
            p.size_bytes,
            p.width,
            p.height,
            p.faces_detected,
            p.uploaded_at,
            MAX(fm.similarity) AS similarity
        FROM face_matches fm
        JOIN photos p ON p.id = fm.photo_id
        WHERE fm.trip_id = ? AND fm.participant_id = ? AND fm.status = 'matched'
        GROUP BY
            p.id, p.trip_id, p.storage_path, p.original_filename, p.mime_type,
            p.size_bytes, p.width, p.height, p.faces_detected, p.uploaded_at
        ORDER BY p.uploaded_at DESC
        """,
        (trip_id, participant_id),
    )


def get_participant_trips(user_id: str) -> list[dict]:
    if settings.use_supabase_db:
        parts = select_all(
            "trip_participants",
            where={"user_id": user_id},
            columns="id, trip_id, consent_given, selfie_verified, joined_at",
            order_by="joined_at DESC",
        )
        if not parts:
            return []
        trip_ids = list({p["trip_id"] for p in parts})
        trips_by_id = {
            t["id"]: t
            for t in select_all(
                "trips",
                where={"is_active": True},
                in_filters={"id": trip_ids},
                columns="id, title, destination, start_date, end_date, description, trip_code",
            )
        }
        out = []
        for p in parts:
            t = trips_by_id.get(p["trip_id"])
            if not t:
                continue
            out.append(
                {
                    "id": t["id"],
                    "title": t["title"],
                    "destination": t["destination"] or "",
                    "start_date": t["start_date"] or "",
                    "end_date": t["end_date"] or "",
                    "description": t["description"] or "",
                    "trip_code": t["trip_code"],
                    "participant_id": p["id"],
                    "consent_given": bool(p["consent_given"]),
                    "selfie_verified": bool(p["selfie_verified"]),
                    "joined_at": p["joined_at"],
                }
            )
        return out

    return fetch_all(
        """
        SELECT
            t.id,
            t.title,
            t.destination,
            t.start_date,
            t.end_date,
            t.description,
            t.trip_code,
            tp.id AS participant_id,
            tp.consent_given,
            tp.selfie_verified,
            tp.joined_at
        FROM trip_participants tp
        JOIN trips t ON t.id = tp.trip_id
        WHERE tp.user_id = ? AND t.is_active = ?
        ORDER BY tp.joined_at DESC
        """,
        (user_id, db_bool(True)),
    )


def init_db() -> None:
    """Initialize schema for Postgres/SQLite when needed, or verify existing Supabase schema without recreating tables."""
    from app.security import hash_password

    if settings.use_supabase_db:
        # Tables already exist in Supabase; never recreate tables or overwrite existing data.
        existing = select_one("users", {"email": settings.DEFAULT_ADMIN_EMAIL.lower()}, columns="id")
        if not existing:
            insert_row(
                "users",
                {
                    "id": str(uuid.uuid4()),
                    "email": settings.DEFAULT_ADMIN_EMAIL.lower(),
                    "name": settings.DEFAULT_ADMIN_NAME,
                    "password_hash": hash_password(settings.DEFAULT_ADMIN_PASSWORD),
                    "role": "admin",
                    "created_at": now_iso(),
                },
            )
        return

    if settings.use_postgres:
        statements = [
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin', 'participant')),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS trips (
                id TEXT PRIMARY KEY,
                admin_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                destination TEXT DEFAULT '',
                start_date TEXT DEFAULT '',
                end_date TEXT DEFAULT '',
                description TEXT DEFAULT '',
                trip_code TEXT UNIQUE NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                match_threshold DOUBLE PRECISION NOT NULL DEFAULT 0.38,
                uncertain_threshold DOUBLE PRECISION NOT NULL DEFAULT 0.28,
                ai_status TEXT NOT NULL DEFAULT 'idle',
                ai_progress INTEGER NOT NULL DEFAULT 0,
                ai_message TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS photos (
                id TEXT PRIMARY KEY,
                trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                storage_path TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes BIGINT NOT NULL,
                width INTEGER DEFAULT 0,
                height INTEGER DEFAULT 0,
                ai_processed BOOLEAN NOT NULL DEFAULT FALSE,
                faces_detected INTEGER NOT NULL DEFAULT 0,
                processing_error TEXT DEFAULT '',
                uploaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS photo_faces (
                id TEXT PRIMARY KEY,
                photo_id TEXT NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
                trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                face_index INTEGER NOT NULL,
                bbox_json TEXT NOT NULL,
                detection_score DOUBLE PRECISION NOT NULL,
                embedding_json TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS trip_participants (
                id TEXT PRIMARY KEY,
                trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                consent_given BOOLEAN NOT NULL DEFAULT FALSE,
                consent_timestamp TIMESTAMPTZ,
                consent_text TEXT DEFAULT '',
                selfie_verified BOOLEAN NOT NULL DEFAULT FALSE,
                selfie_embedding_json TEXT,
                selfie_updated_at TIMESTAMPTZ,
                joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE (trip_id, user_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS face_matches (
                id TEXT PRIMARY KEY,
                trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                photo_id TEXT NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
                photo_face_id TEXT NOT NULL REFERENCES photo_faces(id) ON DELETE CASCADE,
                participant_id TEXT NOT NULL REFERENCES trip_participants(id) ON DELETE CASCADE,
                similarity DOUBLE PRECISION NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('matched', 'uncertain', 'rejected', 'reported')),
                report_reason TEXT DEFAULT '',
                reviewed_by TEXT,
                reviewed_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE (photo_face_id, participant_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS privacy_requests (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                trip_id TEXT,
                request_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'completed',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """,
        ]
    else:
        statements = [
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin', 'participant')),
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS trips (
                id TEXT PRIMARY KEY,
                admin_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                destination TEXT DEFAULT '',
                start_date TEXT DEFAULT '',
                end_date TEXT DEFAULT '',
                description TEXT DEFAULT '',
                trip_code TEXT UNIQUE NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                match_threshold REAL NOT NULL DEFAULT 0.38,
                uncertain_threshold REAL NOT NULL DEFAULT 0.28,
                ai_status TEXT NOT NULL DEFAULT 'idle',
                ai_progress INTEGER NOT NULL DEFAULT 0,
                ai_message TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS photos (
                id TEXT PRIMARY KEY,
                trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                storage_path TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                width INTEGER DEFAULT 0,
                height INTEGER DEFAULT 0,
                ai_processed INTEGER NOT NULL DEFAULT 0,
                faces_detected INTEGER NOT NULL DEFAULT 0,
                processing_error TEXT DEFAULT '',
                uploaded_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS photo_faces (
                id TEXT PRIMARY KEY,
                photo_id TEXT NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
                trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                face_index INTEGER NOT NULL,
                bbox_json TEXT NOT NULL,
                detection_score REAL NOT NULL,
                embedding_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS trip_participants (
                id TEXT PRIMARY KEY,
                trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                consent_given INTEGER NOT NULL DEFAULT 0,
                consent_timestamp TEXT,
                consent_text TEXT DEFAULT '',
                selfie_verified INTEGER NOT NULL DEFAULT 0,
                selfie_embedding_json TEXT,
                selfie_updated_at TEXT,
                joined_at TEXT NOT NULL,
                UNIQUE (trip_id, user_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS face_matches (
                id TEXT PRIMARY KEY,
                trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
                photo_id TEXT NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
                photo_face_id TEXT NOT NULL REFERENCES photo_faces(id) ON DELETE CASCADE,
                participant_id TEXT NOT NULL REFERENCES trip_participants(id) ON DELETE CASCADE,
                similarity REAL NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('matched', 'uncertain', 'rejected', 'reported')),
                report_reason TEXT DEFAULT '',
                reviewed_by TEXT,
                reviewed_at TEXT,
                created_at TEXT NOT NULL,
                UNIQUE (photo_face_id, participant_id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS privacy_requests (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                trip_id TEXT,
                request_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'completed',
                created_at TEXT NOT NULL
            )
            """,
        ]

    indexes = [
        "CREATE INDEX IF NOT EXISTS idx_trips_code ON trips(trip_code)",
        "CREATE INDEX IF NOT EXISTS idx_photos_trip ON photos(trip_id)",
        "CREATE INDEX IF NOT EXISTS idx_photo_faces_trip ON photo_faces(trip_id)",
        "CREATE INDEX IF NOT EXISTS idx_photo_faces_photo ON photo_faces(photo_id)",
        "CREATE INDEX IF NOT EXISTS idx_participants_trip ON trip_participants(trip_id)",
        "CREATE INDEX IF NOT EXISTS idx_participants_user ON trip_participants(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_face_matches_participant ON face_matches(participant_id)",
        "CREATE INDEX IF NOT EXISTS idx_face_matches_trip_status ON face_matches(trip_id, status)",
    ]

    with get_conn() as conn:
        cur = conn.cursor()
        if not settings.use_postgres:
            cur.execute("PRAGMA journal_mode=WAL")
        for stmt in statements + indexes:
            cur.execute(stmt)

    existing = fetch_one("SELECT id FROM users WHERE email = ?", (settings.DEFAULT_ADMIN_EMAIL.lower(),))
    if not existing:
        execute(
            "INSERT INTO users (id, email, name, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                str(uuid.uuid4()),
                settings.DEFAULT_ADMIN_EMAIL.lower(),
                settings.DEFAULT_ADMIN_NAME,
                hash_password(settings.DEFAULT_ADMIN_PASSWORD),
                "admin",
                now_iso(),
            ),
        )
