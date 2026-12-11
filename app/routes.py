from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import MediaItem
from app.schemas import (
    MediaItemCreate,
    MediaItemResponse,
    ProgressStatus,
    ProgressUpdate,
    StatsResponse,
)

router = APIRouter(prefix="/items", tags=["Media Items"])


@router.post("", response_model=MediaItemResponse, status_code=status.HTTP_201_CREATED)
def create_item(payload: MediaItemCreate, db: Session = Depends(get_db)) -> MediaItem:
    item = MediaItem(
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
) -> list[MediaItem]:
    stmt = select(MediaItem)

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
def get_stats(db: Session = Depends(get_db)) -> StatsResponse:
    total_items = db.scalar(select(func.count(MediaItem.id))) or 0
    completed_items = db.scalar(
        select(func.count(MediaItem.id)).where(MediaItem.status == "completed")
    ) or 0
    in_progress_items = db.scalar(
        select(func.count(MediaItem.id)).where(MediaItem.status == "in_progress")
    ) or 0
    queued_items = db.scalar(
        select(func.count(MediaItem.id)).where(MediaItem.status == "queued")
    ) or 0
    total_listened_seconds = db.scalar(
        select(func.coalesce(func.sum(MediaItem.position_seconds), 0))
    ) or 0

    return StatsResponse(
        total_items=total_items,
        completed_items=completed_items,
        in_progress_items=in_progress_items,
        queued_items=queued_items,
        total_listened_seconds=total_listened_seconds,
    )


@router.get("/{item_id}", response_model=MediaItemResponse)
def get_item(item_id: int, db: Session = Depends(get_db)) -> MediaItem:
    item = db.get(MediaItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    return item


@router.patch("/{item_id}/progress", response_model=MediaItemResponse)
def update_progress(
    item_id: int,
    payload: ProgressUpdate,
    db: Session = Depends(get_db),
) -> MediaItem:
    item = db.get(MediaItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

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
def delete_item(item_id: int, db: Session = Depends(get_db)) -> None:
    item = db.get(MediaItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    db.delete(item)
    db.commit()