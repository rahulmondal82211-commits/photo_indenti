import uuid
from fastapi import APIRouter, Depends, HTTPException, status

from app.config import settings
from app.db import execute, fetch_one, now_iso
from app.schemas import (
    AdminLoginRequest,
    AdminRegisterRequest,
    ParticipantLoginRequest,
    ParticipantRegisterRequest,
)
from app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

CONSENT_POLICY_TEXT = (
    "I explicitly consent to TripPix extracting a temporary mathematical facial embedding "
    "from my selfie solely to identify photos in this trip album. Raw selfies are not stored permanently."
)


def _bool_val(v: bool):
    return v if settings.use_postgres else (1 if v else 0)


def _sanitize_user(u: dict) -> dict:
    return {
        "id": u["id"],
        "email": u["email"],
        "name": u["name"],
        "role": u["role"],
        "created_at": u["created_at"],
    }


@router.post("/admin/login")
def admin_login(body: AdminLoginRequest):
    user = fetch_one(
        "SELECT * FROM users WHERE email = ?",
        (body.email.strip().lower(),),
    )
    if not user or user["role"] != "admin" or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid photographer email or password.",
        )
    token = create_access_token(user["id"], user["role"], user["email"])
    return {"access_token": token, "user": _sanitize_user(user)}


@router.post("/admin/register", status_code=status.HTTP_201_CREATED)
def admin_register(body: AdminRegisterRequest):
    email = body.email.strip().lower()
    existing = fetch_one("SELECT id FROM users WHERE email = ?", (email,))
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    user_id = str(uuid.uuid4())
    created = now_iso()
    execute(
        "INSERT INTO users (id, email, name, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, email, body.name.strip(), hash_password(body.password), "admin", created),
    )
    user = fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    token = create_access_token(user["id"], user["role"], user["email"])
    return {"access_token": token, "user": _sanitize_user(user)}


@router.post("/participant/register", status_code=status.HTTP_201_CREATED)
def participant_register(body: ParticipantRegisterRequest):
    if not body.consent_given:
        raise HTTPException(
            status_code=400,
            detail="Explicit biometric consent is required before registering.",
        )

    trip_code = body.trip_code.strip().upper()
    trip = fetch_one("SELECT * FROM trips WHERE trip_code = ?", (trip_code,))
    if not trip or not trip["is_active"]:
        raise HTTPException(status_code=404, detail="Trip code not found or inactive.")

    email = body.email.strip().lower()
    existing = fetch_one("SELECT * FROM users WHERE email = ?", (email,))
    if existing:
        if existing["role"] != "participant":
            raise HTTPException(
                status_code=400,
                detail="This email belongs to a photographer account. Please use another email.",
            )
        if not verify_password(body.password, existing["password_hash"]):
            raise HTTPException(
                status_code=400,
                detail="An account with this email already exists. Switch to 'Already Registered' to sign in.",
            )
        user = existing
    else:
        user_id = str(uuid.uuid4())
        execute(
            "INSERT INTO users (id, email, name, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                user_id,
                email,
                body.name.strip(),
                hash_password(body.password),
                "participant",
                now_iso(),
            ),
        )
        user = fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))

    membership = fetch_one(
        "SELECT * FROM trip_participants WHERE trip_id = ? AND user_id = ?",
        (trip["id"], user["id"]),
    )
    if not membership:
        part_id = str(uuid.uuid4())
        ts = now_iso()
        execute(
            """
            INSERT INTO trip_participants (
                id, trip_id, user_id, consent_given, consent_timestamp, consent_text, selfie_verified, joined_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                part_id,
                trip["id"],
                user["id"],
                _bool_val(True),
                ts,
                CONSENT_POLICY_TEXT,
                _bool_val(False),
                ts,
            ),
        )
        membership = fetch_one("SELECT * FROM trip_participants WHERE id = ?", (part_id,))

    token = create_access_token(user["id"], user["role"], user["email"])
    return {
        "access_token": token,
        "user": _sanitize_user(user),
        "trip": {
            "id": trip["id"],
            "title": trip["title"],
            "trip_code": trip["trip_code"],
            "destination": trip["destination"],
        },
        "participant": {
            "id": membership["id"],
            "consent_given": bool(membership["consent_given"]),
            "selfie_verified": bool(membership["selfie_verified"]),
        },
    }


@router.post("/participant/login")
def participant_login(body: ParticipantLoginRequest):
    email = body.email.strip().lower()
    user = fetch_one("SELECT * FROM users WHERE email = ?", (email,))
    if not user or user["role"] != "participant" or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    membership = None
    if body.trip_code:
        trip = fetch_one(
            "SELECT * FROM trips WHERE trip_code = ?",
            (body.trip_code.strip().upper(),),
        )
        if not trip or not trip["is_active"]:
            raise HTTPException(status_code=404, detail="Trip code not found or inactive.")
        membership = fetch_one(
            "SELECT id, consent_given, selfie_verified FROM trip_participants WHERE trip_id = ? AND user_id = ?",
            (trip["id"], user["id"]),
        )
        if not membership:
            part_id = str(uuid.uuid4())
            ts = now_iso()
            execute(
                """
                INSERT INTO trip_participants (
                    id, trip_id, user_id, consent_given, consent_timestamp, consent_text, selfie_verified, joined_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    part_id,
                    trip["id"],
                    user["id"],
                    _bool_val(False),
                    None,
                    "",
                    _bool_val(False),
                    ts,
                ),
            )
            membership = fetch_one(
                "SELECT id, consent_given, selfie_verified FROM trip_participants WHERE id = ?",
                (part_id,),
            )

    token = create_access_token(user["id"], user["role"], user["email"])
    return {
        "access_token": token,
        "user": _sanitize_user(user),
        "participant": (
            {
                "id": membership["id"],
                "consent_given": bool(membership["consent_given"]),
                "selfie_verified": bool(membership["selfie_verified"]),
            }
            if membership
            else None
        ),
    }


@router.get("/me")
def get_me(user: dict = Depends(get_current_user)):
    return {"user": _sanitize_user(user)}
