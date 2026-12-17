-- TripPix PostgreSQL / Supabase Schema
-- Run this in your Supabase SQL Editor when deploying with Supabase PostgreSQL.

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'participant')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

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
);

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
);

CREATE TABLE IF NOT EXISTS photo_faces (
    id TEXT PRIMARY KEY,
    photo_id TEXT NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
    trip_id TEXT NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    face_index INTEGER NOT NULL,
    bbox_json TEXT NOT NULL,
    detection_score DOUBLE PRECISION NOT NULL,
    embedding_json TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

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
);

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
);

CREATE TABLE IF NOT EXISTS privacy_requests (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    trip_id TEXT,
    request_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_trips_code ON trips(trip_code);
CREATE INDEX IF NOT EXISTS idx_photos_trip ON photos(trip_id);
CREATE INDEX IF NOT EXISTS idx_photo_faces_trip ON photo_faces(trip_id);
CREATE INDEX IF NOT EXISTS idx_photo_faces_photo ON photo_faces(photo_id);
CREATE INDEX IF NOT EXISTS idx_participants_trip ON trip_participants(trip_id);
CREATE INDEX IF NOT EXISTS idx_participants_user ON trip_participants(user_id);
CREATE INDEX IF NOT EXISTS idx_face_matches_participant ON face_matches(participant_id);
CREATE INDEX IF NOT EXISTS idx_face_matches_trip_status ON face_matches(trip_id, status);

-- Private Supabase Storage Bucket Setup (run once or let backend service role create it):
-- INSERT INTO storage.buckets (id, name, public)
-- VALUES ('trippix-photos', 'trippix-photos', false)
-- ON CONFLICT (id) DO NOTHING;
