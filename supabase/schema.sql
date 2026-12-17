-- TripPix PostgreSQL / Supabase Schema + Row Level Security (RLS)
-- Execute this entire script in your Supabase SQL Editor.

-- ============================================================================
-- 1. Core Tables (Primary Keys, Foreign Keys, Relationships)
-- ============================================================================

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

-- ============================================================================
-- 2. Indexes
-- ============================================================================

CREATE INDEX IF NOT EXISTS idx_trips_code ON trips(trip_code);
CREATE INDEX IF NOT EXISTS idx_photos_trip ON photos(trip_id);
CREATE INDEX IF NOT EXISTS idx_photo_faces_trip ON photo_faces(trip_id);
CREATE INDEX IF NOT EXISTS idx_photo_faces_photo ON photo_faces(photo_id);
CREATE INDEX IF NOT EXISTS idx_participants_trip ON trip_participants(trip_id);
CREATE INDEX IF NOT EXISTS idx_participants_user ON trip_participants(user_id);
CREATE INDEX IF NOT EXISTS idx_face_matches_participant ON face_matches(participant_id);
CREATE INDEX IF NOT EXISTS idx_face_matches_trip_status ON face_matches(trip_id, status);

-- ============================================================================
-- 3. Row Level Security (RLS)
--    All privileged operations run through the FastAPI backend (postgres /
--    service_role). Enabling RLS blocks direct unauthenticated or client-side
--    PostgREST access to password hashes, facial embeddings, and private photos.
-- ============================================================================

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE trips ENABLE ROW LEVEL SECURITY;
ALTER TABLE photos ENABLE ROW LEVEL SECURITY;
ALTER TABLE photo_faces ENABLE ROW LEVEL SECURITY;
ALTER TABLE trip_participants ENABLE ROW LEVEL SECURITY;
ALTER TABLE face_matches ENABLE ROW LEVEL SECURITY;
ALTER TABLE privacy_requests ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "service_role_all_users" ON users;
CREATE POLICY "service_role_all_users" ON users
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "service_role_all_trips" ON trips;
CREATE POLICY "service_role_all_trips" ON trips
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "service_role_all_photos" ON photos;
CREATE POLICY "service_role_all_photos" ON photos
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "service_role_all_photo_faces" ON photo_faces;
CREATE POLICY "service_role_all_photo_faces" ON photo_faces
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "service_role_all_trip_participants" ON trip_participants;
CREATE POLICY "service_role_all_trip_participants" ON trip_participants
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "service_role_all_face_matches" ON face_matches;
CREATE POLICY "service_role_all_face_matches" ON face_matches
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "service_role_all_privacy_requests" ON privacy_requests;
CREATE POLICY "service_role_all_privacy_requests" ON privacy_requests
    FOR ALL TO service_role USING (true) WITH CHECK (true);

-- ============================================================================
-- 4. Existing Private Supabase Storage Bucket ('trippix-photos') & RLS Policies
--    Uses the existing 'trippix-photos' bucket (never creates a duplicate).
-- ============================================================================

UPDATE storage.buckets
SET public = false
WHERE id = 'trippix-photos';

DROP POLICY IF EXISTS "service_role_trippix_storage" ON storage.objects;
DROP POLICY IF EXISTS "service_role_trippix_storage_select" ON storage.objects;
DROP POLICY IF EXISTS "service_role_trippix_storage_insert" ON storage.objects;
DROP POLICY IF EXISTS "service_role_trippix_storage_update" ON storage.objects;
DROP POLICY IF EXISTS "service_role_trippix_storage_delete" ON storage.objects;

CREATE POLICY "service_role_trippix_storage_select" ON storage.objects
    FOR SELECT TO service_role
    USING (bucket_id = 'trippix-photos');

CREATE POLICY "service_role_trippix_storage_insert" ON storage.objects
    FOR INSERT TO service_role
    WITH CHECK (bucket_id = 'trippix-photos');

CREATE POLICY "service_role_trippix_storage_update" ON storage.objects
    FOR UPDATE TO service_role
    USING (bucket_id = 'trippix-photos')
    WITH CHECK (bucket_id = 'trippix-photos');

CREATE POLICY "service_role_trippix_storage_delete" ON storage.objects
    FOR DELETE TO service_role
    USING (bucket_id = 'trippix-photos');
