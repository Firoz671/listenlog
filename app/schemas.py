from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field

MediaType = Literal["audiobook", "podcast", "lecture", "video"]
ProgressStatus = Literal["queued", "in_progress", "completed"]


# --- Media Item Schemas ---


class MediaItemCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    creator: str | None = Field(default=None, max_length=150)
    media_type: MediaType = "audiobook"
    total_seconds: int = Field(..., gt=0, description="Total duration in seconds")


class ProgressUpdate(BaseModel):
    position_seconds: int = Field(..., ge=0, description="Current playback position in seconds")


class MediaItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    title: str
    creator: str | None
    media_type: str
    total_seconds: int
    position_seconds: int
    status: str
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def progress_percent(self) -> float:
        if self.total_seconds <= 0:
            return 0.0
        pct = (self.position_seconds / self.total_seconds) * 100
        return round(min(pct, 100.0), 2)


class StatsResponse(BaseModel):
    total_items: int
    completed_items: int
    in_progress_items: int
    queued_items: int
    total_listened_seconds: int


# --- Auth Schemas ---


class UserRegister(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=80)
    password: str = Field(..., min_length=8, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    username: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"