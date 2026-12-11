"""SQLAlchemy database table definitions for ListenLog."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MediaItem(Base):
    """Represents a trackable audio or media item in the user's listen log."""

    __tablename__ = "media_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    creator: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    media_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="podcast", index=True
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="planned", index=True
    )
    total_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    listened_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False
    )

    progress_logs: Mapped[list["ProgressLog"]] = relationship(
        back_populates="media_item",
        cascade="all, delete-orphan",
        order_by="ProgressLog.logged_at.desc()",
    )


class ProgressLog(Base):
    """Records individual listening progress updates for a media item."""

    __tablename__ = "progress_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    media_item_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("media_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    logged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )

    media_item: Mapped[MediaItem] = relationship(back_populates="progress_logs")
