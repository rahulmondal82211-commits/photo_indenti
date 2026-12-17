import mimetypes
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.config import settings
from app.db import init_db
from app.routers import ai, auth, participant, photos, trips
from app.security import verify_signed_file_token
from app.storage import storage


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="TripPix API",
    description="AI-Powered Trip Photo Identifier Backend",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(trips.router)
app.include_router(photos.router)
app.include_router(ai.router)
app.include_router(participant.router)


@app.get("/api/health")
def health_check():
    db_mode = (
        "postgresql"
        if settings.use_postgres
        else ("supabase" if settings.use_supabase_db else "sqlite")
    )
    return {
        "status": "ok",
        "database": db_mode,
        "storage": "supabase" if settings.use_supabase_storage else "local-signed",
        "yunet_ready": settings.YUNET_MODEL_PATH.exists(),
        "sface_ready": settings.SFACE_MODEL_PATH.exists(),
    }


@app.get("/api/media/signed")
def serve_signed_media(token: str = Query(...)):
    payload = verify_signed_file_token(token)
    storage_path = payload["p"]
    filename = payload.get("f", "photo.jpg")
    download = bool(payload.get("d", 0))

    try:
        file_path = storage.resolve_local_file(storage_path)
    except (FileNotFoundError, ValueError):
        raise HTTPException(status_code=404, detail="Photo file not found.")

    media_type, _ = mimetypes.guess_type(filename)
    headers = {}
    if download:
        ascii_name = filename.encode("ascii", "ignore").decode("ascii").replace('"', "_") or "photo.jpg"
        headers["Content-Disposition"] = (
            f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(filename)}'
        )
    else:
        headers["Cache-Control"] = "private, max-age=300"

    return FileResponse(
        path=str(file_path),
        media_type=media_type or "application/octet-stream",
        headers=headers,
    )
