import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent

load_dotenv(ROOT_DIR / ".env")
load_dotenv(BASE_DIR / ".env")


class Settings:
    SECRET_KEY: str = os.getenv("SECRET_KEY", "trippix-dev-secret-change-me-in-production-2026")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_HOURS: int = int(os.getenv("JWT_EXPIRE_HOURS", "24"))
    SIGNED_URL_EXPIRE_SECONDS: int = int(os.getenv("SIGNED_URL_EXPIRE_SECONDS", "900"))

    FRONTEND_ORIGINS: list[str] = [
        o.strip().rstrip("/")
        for o in os.getenv(
            "FRONTEND_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
        ).split(",")
        if o.strip()
    ]

    MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "20"))
    MAX_UPLOAD_BYTES: int = MAX_UPLOAD_MB * 1024 * 1024

    DEFAULT_ADMIN_EMAIL: str = os.getenv("DEFAULT_ADMIN_EMAIL", "photographer@trippix.app")
    DEFAULT_ADMIN_PASSWORD: str = os.getenv("DEFAULT_ADMIN_PASSWORD", "TripPixAdmin2026!")
    DEFAULT_ADMIN_NAME: str = os.getenv("DEFAULT_ADMIN_NAME", "Lead Photographer")

    DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
    SUPABASE_URL: str = (
        os.getenv("SUPABASE_URL", "")
        .strip()
        .rstrip("/")
        .removesuffix("/rest/v1")
        .rstrip("/")
    )
    SUPABASE_PUBLISHABLE_KEY: str = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    SUPABASE_STORAGE_BUCKET: str = os.getenv("SUPABASE_STORAGE_BUCKET", "trippix-photos").strip()

    AI_DEFAULT_MATCH_THRESHOLD: float = float(os.getenv("AI_DEFAULT_MATCH_THRESHOLD", "0.38"))
    AI_DEFAULT_UNCERTAIN_THRESHOLD: float = float(os.getenv("AI_DEFAULT_UNCERTAIN_THRESHOLD", "0.28"))
    AI_DETECTION_SCORE_THRESHOLD: float = float(os.getenv("AI_DETECTION_SCORE_THRESHOLD", "0.65"))

    DATA_DIR: Path = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
    SQLITE_PATH: Path = DATA_DIR / "trippix.db"
    LOCAL_STORAGE_DIR: Path = DATA_DIR / "storage"
    MODELS_DIR: Path = BASE_DIR / "models"

    YUNET_MODEL_PATH: Path = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
    SFACE_MODEL_PATH: Path = MODELS_DIR / "face_recognition_sface_2021dec.onnx"

    @property
    def use_postgres(self) -> bool:
        return bool(self.DATABASE_URL)

    @property
    def use_supabase_db(self) -> bool:
        return not self.use_postgres and bool(self.SUPABASE_URL and self.SUPABASE_SERVICE_ROLE_KEY)

    @property
    def use_postgres_types(self) -> bool:
        return self.use_postgres or self.use_supabase_db

    @property
    def use_supabase_storage(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_SERVICE_ROLE_KEY)


settings = Settings()
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
settings.LOCAL_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
settings.MODELS_DIR.mkdir(parents=True, exist_ok=True)
