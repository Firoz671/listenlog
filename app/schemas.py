"""Pydantic request and response validation schemas."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


class MediaType(str, Enum):
    """Supported media categories."""

    AUDIOBOOK = "audiobook"
    PODCAST = "podcast"
    ALBUM = "album"
    LECTURE = "lecture"
    OTHER = "other"


class ListenStatus(str, Enum):
    """Listening lifecycle states."""

    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    PAUSED = "paused"
    DROPPED = "dropped"


class MediaItemCreate(BaseModel):
    """Request payload for creating a media item."""

    title: str = Field(..., min_length=1, max_length=200)
    creator: str = Field(default="", max_length=200)
    media_type: MediaType = MediaType.PODCAST
    status: ListenStatus = ListenStatus.PLANNED
    total_seconds: int = Field(default=0, ge=0)
    listened_seconds: int = Field(default=0, ge=0)
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    notes: Optional[str] = None

    @model_validator(mode="after")
    def validate_progress_bounds(self) -> "MediaItemCreate":
        if self.total_seconds > 0 and self.listened_seconds > self.total_seconds:
            raise ValueError("listened_seconds cannot exceed total_seconds")
        return self


class MediaItemUpdate(BaseModel):
    """Request payload for partially updating a media item."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    creator: Optional[str] = Field(default=None, max_length=200)
    media_type: Optional[MediaType] = None
    status: Optional[ListenStatus] = None
    total_seconds: Optional[int] = Field(default=None, ge=0)
    listened_seconds: Optional[int] = Field(default=None, ge=0)
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    notes: Optional[str] = None


class ProgressUpdate(BaseModel):
    """Request payload for logging listening progress on a media item."""

    listened_seconds: Optional[int] = Field(default=None, ge=0)
    add_seconds: Optional[int] = Field(default=None, gt=0)
    status: Optional[ListenStatus] = None
    note: Optional[str] = None

    @model_validator(mode="after")
    def validate_progress_input(self) -> "ProgressUpdate":
        if self.listened_seconds is not None and self.add_seconds is not None:
            raise ValueError(
                "Provide either listened_seconds or add_seconds, not both"
            )
        if (
            self.listened_seconds is None
            and self.add_seconds is None
            and self.status is None
        ):
            raise ValueError(
                "Provide at least one of listened_seconds, add_seconds, or status"
            )
        return self


class ProgressLogResponse(BaseModel):
    """Response schema for a progress log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    media_item_id: int
    previous_seconds: int
    new_seconds: int
    note: Optional[str]
    logged_at: datetime


class MediaItemResponse(BaseModel):
    """Response schema for a media item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    creator: str
    media_type: str
    status: str
    total_seconds: int
    listened_seconds: int
    rating: Optional[int]
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def progress_percent(self) -> float:
        """Percentage of the item listened to, rounded to two decimal places."""
        if self.total_seconds <= 0:
            return 100.0 if self.status == ListenStatus.COMPLETED.value else 0.0
        pct = (self.listened_seconds / self.total_seconds) * 100.0
        return round(min(pct, 100.0), 2)


class StatsResponse(BaseModel):
    """Aggregated listening statistics across all media items."""

    total_items: int
    total_listened_seconds: int
    total_duration_seconds: int
    overall_completion_percent: float
    average_rating: Optional[float]
    by_status: dict[str, int]
    by_media_type: dict[str, int]
