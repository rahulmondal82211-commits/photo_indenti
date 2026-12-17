import uuid
from fastapi import APIRouter, Depends, HTTPException, status

from app.db import db_bool, insert_row, now_iso, select_one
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
    user = select_one("users", {"email": body.email.strip().lower()})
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
    existing = select_one("users", {"email": email}, columns="id")
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    user_id = str(uuid.uuid4())
    created = now_iso()
    user = insert_row(
        "users",
        {
            "id": user_id,
            "email": email,
            "name": body.name.strip(),
            "password_hash": hash_password(body.password),
            "role": "admin",
            "created_at": created,
        },
    )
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
    trip = select_one("trips", {"trip_code": trip_code})
    if not trip or not trip["is_active"]:
        raise HTTPException(status_code=404, detail="Trip code not found or inactive.")

    email = body.email.strip().lower()
    existing = select_one("users", {"email": email})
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
        user = insert_row(
            "users",
            {
                "id": user_id,
                "email": email,
                "name": body.name.strip(),
                "password_hash": hash_password(body.password),
                "role": "participant",
                "created_at": now_iso(),
            },
        )

    membership = select_one("trip_participants", {"trip_id": trip["id"], "user_id": user["id"]})
    if not membership:
        part_id = str(uuid.uuid4())
        ts = now_iso()
        membership = insert_row(
            "trip_participants",
            {
                "id": part_id,
                "trip_id": trip["id"],
                "user_id": user["id"],
                "consent_given": db_bool(True),
                "consent_timestamp": ts,
                "consent_text": CONSENT_POLICY_TEXT,
                "selfie_verified": db_bool(False),
                "joined_at": ts,
            },
        )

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
    user = select_one("users", {"email": email})
    if not user or user["role"] != "participant" or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    membership = None
    if body.trip_code:
        trip = select_one("trips", {"trip_code": body.trip_code.strip().upper()})
        if not trip or not trip["is_active"]:
            raise HTTPException(status_code=404, detail="Trip code not found or inactive.")
        membership = select_one(
            "trip_participants",
            {"trip_id": trip["id"], "user_id": user["id"]},
            columns="id, consent_given, selfie_verified",
        )
        if not membership:
            part_id = str(uuid.uuid4())
            ts = now_iso()
            membership = insert_row(
                "trip_participants",
                {
                    "id": part_id,
                    "trip_id": trip["id"],
                    "user_id": user["id"],
                    "consent_given": db_bool(False),
                    "consent_timestamp": None,
                    "consent_text": "",
                    "selfie_verified": db_bool(False),
                    "joined_at": ts,
                },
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
