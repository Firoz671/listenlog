"""HTTP endpoints for media items, progress updates, and stats."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MediaItem, ProgressLog
from app.schemas import (
    ListenStatus,
    MediaItemCreate,
    MediaItemResponse,
    MediaItemUpdate,
    MediaType,
    ProgressLogResponse,
    ProgressUpdate,
    StatsResponse,
)

router = APIRouter()


def _get_item_or_404(db: Session, item_id: int) -> MediaItem:
    item = db.get(MediaItem, item_id)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Media item {item_id} not found",
        )
    return item


@router.post(
    "/items",
    response_model=MediaItemResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Media Items"],
)
def create_media_item(
    payload: MediaItemCreate,
    db: Session = Depends(get_db),
) -> MediaItem:
    """Create a new media item in the listen log."""
    item = MediaItem(
        title=payload.title,
        creator=payload.creator,
        media_type=payload.media_type.value,
        status=payload.status.value,
        total_seconds=payload.total_seconds,
        listened_seconds=payload.listened_seconds,
        rating=payload.rating,
        notes=payload.notes,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get(
    "/items",
    response_model=list[MediaItemResponse],
    tags=["Media Items"],
)
def list_media_items(
    item_status: Optional[ListenStatus] = Query(default=None, alias="status"),
    media_type: Optional[MediaType] = Query(default=None),
    search: Optional[str] = Query(default=None, min_length=1),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[MediaItem]:
    """List media items with optional status, type, and search filtering."""
    stmt = select(MediaItem)
    if item_status is not None:
        stmt = stmt.where(MediaItem.status == item_status.value)
    if media_type is not None:
        stmt = stmt.where(MediaItem.media_type == media_type.value)
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(
            or_(MediaItem.title.ilike(pattern), MediaItem.creator.ilike(pattern))
        )
    stmt = stmt.order_by(MediaItem.updated_at.desc(), MediaItem.id.desc())
    stmt = stmt.offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


@router.get(
    "/items/{item_id}",
    response_model=MediaItemResponse,
    tags=["Media Items"],
)
def get_media_item(
    item_id: int,
    db: Session = Depends(get_db),
) -> MediaItem:
    """Retrieve a single media item by ID."""
    return _get_item_or_404(db, item_id)


@router.patch(
    "/items/{item_id}",
    response_model=MediaItemResponse,
    tags=["Media Items"],
)
def update_media_item(
    item_id: int,
    payload: MediaItemUpdate,
    db: Session = Depends(get_db),
) -> MediaItem:
    """Partially update a media item's metadata or listening state."""
    item = _get_item_or_404(db, item_id)
    updates = payload.model_dump(exclude_unset=True)

    new_total = updates.get("total_seconds", item.total_seconds)
    new_listened = updates.get("listened_seconds", item.listened_seconds)
    if new_total > 0 and new_listened > new_total:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="listened_seconds cannot exceed total_seconds",
        )

    for field, value in updates.items():
        if isinstance(value, (MediaType, ListenStatus)):
            value = value.value
        setattr(item, field, value)

    db.commit()
    db.refresh(item)
    return item


@router.delete(
    "/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Media Items"],
)
def delete_media_item(
    item_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a media item and its progress logs."""
    item = _get_item_or_404(db, item_id)
    db.delete(item)
    db.commit()


@router.patch(
    "/items/{item_id}/progress",
    response_model=MediaItemResponse,
    tags=["Progress"],
)
def update_progress(
    item_id: int,
    payload: ProgressUpdate,
    db: Session = Depends(get_db),
) -> MediaItem:
    """Update listening progress for a media item and record a progress log."""
    item = _get_item_or_404(db, item_id)
    previous_seconds = item.listened_seconds

    if payload.listened_seconds is not None:
        if item.total_seconds > 0 and payload.listened_seconds > item.total_seconds:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="listened_seconds cannot exceed total_seconds",
            )
        new_seconds = payload.listened_seconds
    elif payload.add_seconds is not None:
        new_seconds = previous_seconds + payload.add_seconds
        if item.total_seconds > 0:
            new_seconds = min(new_seconds, item.total_seconds)
    else:
        new_seconds = previous_seconds

    item.listened_seconds = new_seconds

    if payload.status is not None:
        item.status = payload.status.value
    elif item.total_seconds > 0 and new_seconds >= item.total_seconds:
        item.status = ListenStatus.COMPLETED.value
    elif new_seconds > 0 and item.status == ListenStatus.PLANNED.value:
        item.status = ListenStatus.IN_PROGRESS.value

    log_entry = ProgressLog(
        media_item_id=item.id,
        previous_seconds=previous_seconds,
        new_seconds=new_seconds,
        note=payload.note,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(item)
    return item


@router.get(
    "/items/{item_id}/progress",
    response_model=list[ProgressLogResponse],
    tags=["Progress"],
)
def get_progress_history(
    item_id: int,
    db: Session = Depends(get_db),
) -> list[ProgressLog]:
    """Retrieve the listening progress log history for a media item."""
    _get_item_or_404(db, item_id)
    stmt = (
        select(ProgressLog)
        .where(ProgressLog.media_item_id == item_id)
        .order_by(ProgressLog.logged_at.desc(), ProgressLog.id.desc())
    )
    return list(db.scalars(stmt).all())


@router.get(
    "/stats",
    response_model=StatsResponse,
    tags=["Stats"],
)
def get_stats(db: Session = Depends(get_db)) -> StatsResponse:
    """Return aggregated listening statistics across all media items."""
    totals = db.execute(
        select(
            func.count(MediaItem.id),
            func.coalesce(func.sum(MediaItem.listened_seconds), 0),
            func.coalesce(func.sum(MediaItem.total_seconds), 0),
            func.avg(MediaItem.rating),
        )
    ).one()

    total_items, total_listened, total_duration, avg_rating = totals

    if total_duration > 0:
        completion_pct = round(min((total_listened / total_duration) * 100.0, 100.0), 2)
    else:
        completion_pct = 0.0

    status_rows = db.execute(
        select(MediaItem.status, func.count(MediaItem.id)).group_by(MediaItem.status)
    ).all()
    type_rows = db.execute(
        select(MediaItem.media_type, func.count(MediaItem.id)).group_by(
            MediaItem.media_type
        )
    ).all()

    return StatsResponse(
        total_items=total_items,
        total_listened_seconds=int(total_listened),
        total_duration_seconds=int(total_duration),
        overall_completion_percent=completion_pct,
        average_rating=round(float(avg_rating), 2) if avg_rating is not None else None,
        by_status={row[0]: row[1] for row in status_rows},
        by_media_type={row[0]: row[1] for row in type_rows},
    )
