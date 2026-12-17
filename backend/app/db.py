import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Optional

import psycopg2
from psycopg2.extras import RealDictCursor

from app.config import settings

_sqlite_lock = threading.RLock()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _adapt_sql(sql: str) -> str:
    if settings.use_postgres:
        return sql.replace("?", "%s")
    return sql


@contextmanager
def get_conn():
    if settings.use_postgres:
        conn = psycopg2.connect(settings.DATABASE_URL, cursor_factory=RealDictCursor)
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


def init_db() -> None:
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

    # Seed default photographer/admin user if absent
    from app.security import hash_password

    existing = fetch_one(
        "SELECT id FROM users WHERE email = ?",
        (settings.DEFAULT_ADMIN_EMAIL.lower(),),
    )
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
