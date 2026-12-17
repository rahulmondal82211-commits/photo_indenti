from typing import Optional
from pydantic import BaseModel, Field


class AdminLoginRequest(BaseModel):
    email: str
    password: str


class AdminRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str
    password: str = Field(min_length=6, max_length=128)


class ParticipantRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str
    password: str = Field(min_length=6, max_length=128)
    trip_code: str = Field(min_length=3, max_length=32)
    consent_given: bool


class ParticipantLoginRequest(BaseModel):
    email: str
    password: str
    trip_code: Optional[str] = None


class JoinTripRequest(BaseModel):
    trip_code: str = Field(min_length=3, max_length=32)
    consent_given: bool


class CreateTripRequest(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    destination: str = ""
    start_date: str = ""
    end_date: str = ""
    description: str = ""
    match_threshold: float = Field(default=0.38, ge=0.20, le=0.80)
    uncertain_threshold: float = Field(default=0.28, ge=0.10, le=0.70)


class UpdateTripRequest(BaseModel):
    title: Optional[str] = None
    destination: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    match_threshold: Optional[float] = Field(default=None, ge=0.20, le=0.80)
    uncertain_threshold: Optional[float] = Field(default=None, ge=0.10, le=0.70)


class StartAIRequest(BaseModel):
    match_threshold: Optional[float] = Field(default=None, ge=0.20, le=0.80)
    uncertain_threshold: Optional[float] = Field(default=None, ge=0.10, le=0.70)
    reprocess_all: bool = False


class ReviewDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")


class ReportMatchRequest(BaseModel):
    reason: str = ""


class ZipDownloadRequest(BaseModel):
    photo_ids: Optional[list[str]] = None
