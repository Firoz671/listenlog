from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.models import MediaItem, User
from app.schemas import (
    MediaItemCreate,
    MediaItemResponse,
    ProgressStatus,
    ProgressUpdate,
    StatsResponse,
)

router = APIRouter(prefix="/items", tags=["Media Items"])


def _get_owned_item(item_id: int, user_id: int, db: Session) -> MediaItem:
    item = db.scalar(
        select(MediaItem).where(MediaItem.id == item_id, MediaItem.user_id == user_id)
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    return item


@router.post("", response_model=MediaItemResponse, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: MediaItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MediaItem:
    item = MediaItem(
        user_id=current_user.id,
        title=payload.title.strip(),
        creator=payload.creator.strip() if payload.creator else None,
        media_type=payload.media_type,
        total_seconds=payload.total_seconds,
        position_seconds=0,
        status="queued",
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("", response_model=list[MediaItemResponse])
def list_items(
    status_filter: ProgressStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MediaItem]:
    stmt = select(MediaItem).where(MediaItem.user_id == current_user.id)

    if status_filter:
        stmt = stmt.where(MediaItem.status == status_filter)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            MediaItem.title.ilike(pattern) | MediaItem.creator.ilike(pattern)
        )

    stmt = stmt.order_by(MediaItem.updated_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


@router.get("/stats", response_model=StatsResponse)
def get_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StatsResponse:
    base_filter = MediaItem.user_id == current_user.id

    total_items = db.scalar(select(func.count(MediaItem.id)).where(base_filter)) or 0
    completed_items = db.scalar(
        select(func.count(MediaItem.id)).where(base_filter, MediaItem.status == "completed")
    ) or 0
    in_progress_items = db.scalar(
        select(func.count(MediaItem.id)).where(base_filter, MediaItem.status == "in_progress")
    ) or 0
    queued_items = db.scalar(
        select(func.count(MediaItem.id)).where(base_filter, MediaItem.status == "queued")
    ) or 0
    total_listened_seconds = db.scalar(
        select(func.coalesce(func.sum(MediaItem.position_seconds), 0)).where(base_filter)
    ) or 0

    return StatsResponse(
        total_items=total_items,
        completed_items=completed_items,
        in_progress_items=in_progress_items,
        queued_items=queued_items,
        total_listened_seconds=total_listened_seconds,
    )


@router.get("/{item_id}", response_model=MediaItemResponse)
def get_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MediaItem:
    return _get_owned_item(item_id, current_user.id, db)


@router.patch("/{item_id}/progress", response_model=MediaItemResponse)
def update_progress(
    item_id: int,
    payload: ProgressUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MediaItem:
    item = _get_owned_item(item_id, current_user.id, db)

    clamped_position = min(payload.position_seconds, item.total_seconds)
    item.position_seconds = clamped_position

    if clamped_position >= item.total_seconds:
        item.status = "completed"
    elif clamped_position > 0:
        item.status = "in_progress"
    else:
        item.status = "queued"

    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    item = _get_owned_item(item_id, current_user.id, db)
    db.delete(item)
    db.commit()