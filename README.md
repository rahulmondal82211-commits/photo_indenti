# TripPix — AI-Powered Trip Photo Identifier

**Every Memory. Right Where You Belong.**  
*Thousands of trip photos, one personal gallery. Find your memories with AI.*

TripPix is a full-stack photo-sharing platform built for group trips, vacations, college tours, and milestone events. Photographers upload entire trip albums in bulk, an OpenCV YuNet + SFace neural pipeline indexes every detected face into 128-dimensional embeddings, and participants verify with a single selfie (with explicit biometric consent) to unlock and download only the photographs where they appear.

---

## Architecture & Tech Stack

- **Frontend:** React 19, Vite, Tailwind CSS, React Router, Lucide Icons
- **Backend:** Python 3.13, FastAPI, Uvicorn, Argon2 password hashing, HS256 JWT auth
- **AI Pipeline:** OpenCV DNN (`FaceDetectorYN` YuNet 2023mar + `FaceRecognizerSF` SFace 2021dec)
- **Database:** Supabase PostgreSQL (`psycopg2`) with automatic local SQLite fallback for zero-config development
- **Storage:** Private Supabase Storage with time-limited signed URLs (and HMAC-SHA256 signed local private storage fallback)
- **Deployment:** Vercel (frontend) + Render (backend)

---

## Implemented Pages

1. **Landing Page** (`/`) — Hero section, quick trip code join, photographer login, How It Works, privacy & feature cards, travel showcase, footer
2. **Admin Login** (`/admin/login`) — Photographer sign-in & account creation + demo account helper
3. **Admin Dashboard** (`/admin`) — Trip album management, stats, invite link copy/regeneration, delete trips
4. **Create New Trip** (`/admin/trips/new`) — Album metadata & configurable cosine similarity thresholds
5. **Bulk Photo Upload** (`/admin/trips/:tripId/upload`) — Batched drag-and-drop uploader for hundreds/thousands of photos with progress tracking & validation
6. **AI Processing Dashboard** (`/admin/trips/:tripId/ai`) — Live processing progress, face counts, threshold controls, and manual review queue with face bounding-box highlights for uncertain & user-reported matches
7. **Trip Participants** (`/admin/trips/:tripId/participants`) — Participant roster, consent status, selfie status, matched photo counts, removal
8. **Participant Registration** (`/join` and `/join/:tripCode`) — Trip code verification, registration/login, mandatory explicit biometric consent
9. **Selfie Verification** (`/selfie` and `/trip/:tripCode/selfie`) — Upload photo or live webcam capture, single-face validation, instant AI matching
10. **My Personal Gallery** (`/gallery`) — Private gallery showing only photos matched to the signed-in participant
11. **Photo Preview** (`/gallery/photo/:photoId`) — Full-resolution signed preview, metadata, individual download, and "Report Incorrect Match"
12. **Download Center** (`/downloads`) — Multi-select or full-album ZIP archive download, individual signed downloads, and immediate face-data / account deletion

---

## Local Development Setup

### 1. Prerequisites
- Python 3.11+ (tested on Python 3.13)
- Node.js 20+ & npm

### 2. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Download the OpenCV Zoo ONNX models if `backend/models/` does not already contain them:
- `face_detection_yunet_2023mar.onnx`
- `face_recognition_sface_2021dec.onnx`

Start the FastAPI server:
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

> **Zero-config local mode:** Without `.env` Supabase credentials, TripPix automatically uses `backend/data/trippix.db` (SQLite) and `backend/data/storage/` with HMAC-signed expiring URLs (`/api/media/signed`).  
> Default seeded photographer credentials: `photographer@trippix.app` / `TripPixAdmin2026!`

### 3. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

### 4. Run Automated E2E AI Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Environment Variables

Copy `.env.example` to `.env` (at project root or `backend/.env`):

| Variable | Description | Default / Example |
|---|---|---|
| `SECRET_KEY` | JWT & signed URL HMAC secret | Random 64-char string |
| `FRONTEND_ORIGINS` | Allowed CORS origins (comma-separated) | `http://localhost:5173` |
| `MAX_UPLOAD_MB` | Maximum single photo upload size | `20` |
| `DEFAULT_ADMIN_EMAIL` | Seeded photographer login email | `photographer@trippix.app` |
| `DEFAULT_ADMIN_PASSWORD` | Seeded photographer password | `TripPixAdmin2026!` |
| `DATABASE_URL` | Supabase PostgreSQL connection URI | Empty (uses SQLite) |
| `SUPABASE_URL` | Supabase project URL (`https://<ref>.supabase.co`) | Empty (uses local signed storage) |
| `SUPABASE_PUBLISHABLE_KEY` | Supabase publishable client key (`sb_publishable_...`) | Empty |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase secret / service role key (server-side only) | Empty |
| `SUPABASE_STORAGE_BUCKET` | Private Supabase Storage bucket name | `trippix-photos` |
| `AI_DEFAULT_MATCH_THRESHOLD` | Cosine similarity auto-match threshold | `0.38` |
| `AI_DEFAULT_UNCERTAIN_THRESHOLD` | Cosine similarity manual-review threshold | `0.28` |
| `AI_DETECTION_SCORE_THRESHOLD` | YuNet minimum face detection confidence | `0.65` |

Frontend production env (`frontend/.env`):
- `VITE_API_URL=https://your-render-backend.onrender.com`

---

## Supabase Setup (Production)

1. Create a Supabase project.
2. Open the **SQL Editor** and execute `supabase/schema.sql` (creates all tables, indexes, Row Level Security policies, and the private `trippix-photos` bucket).
3. Set `DATABASE_URL`, `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY` in `.env` (server-side only).
4. Verify connectivity before starting the server:
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe check_supabase.py
   ```

---

## Deployment

### Backend on Render
- Use the included `render.yaml` blueprint or create a Python Web Service with root directory `backend`:
  - **Build Command:** `pip install -r requirements.txt`
  - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
  - Configure all environment variables (`SECRET_KEY`, `FRONTEND_ORIGINS`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`).

### Frontend on Vercel
- Import the repository in Vercel with Root Directory set to `frontend` (SPA rewrite rules are configured in `vercel.json`):
  - **Build Command:** `npm run build`
  - **Output Directory:** `dist`
  - Set `VITE_API_URL` to your deployed Render backend URL.

---

## Security & Privacy Highlights

- **No public bucket URLs:** Trip photos are stored privately and served only via short-lived signed URLs.
- **No raw selfie retention:** Participant selfies are processed in memory to extract a 128-d embedding and discarded immediately.
- **No embedding exposure:** Facial embedding vectors are never returned in any API response.
- **Strict RBAC:** Participants can only preview or download photos verified to contain them (`status = 'matched'`).
- **Explicit Consent & Erasure:** Biometric consent is logged with a timestamp before processing; participants can delete their facial data or full account at any time.
