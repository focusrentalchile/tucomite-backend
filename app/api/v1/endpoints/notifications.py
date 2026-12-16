"""In-app notification endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import Actor, forbid_impersonating, get_current_actor
from app.core.database import get_db
from app.repositories.notification_repository import SqlNotificationRepository
from app.schemas.notifications import NotificationListResponse, NotificationResponse

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _response(record) -> NotificationResponse:
    return NotificationResponse(
        id=record.id,
        kind=record.kind,
        title=record.title,
        body=record.body,
        created_at=record.created_at,
        read_at=record.read_at,
    )


@router.get("", response_model=NotificationListResponse)
def list_notifications(
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> NotificationListResponse:
    """Return notices for the signed-in person."""
    items = SqlNotificationRepository(db).list_for_user(actor.user_id)
    return NotificationListResponse(items=[_response(item) for item in items])


@router.post("/read-all")
def mark_all_notifications_read(
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    _: None = Depends(forbid_impersonating),
) -> dict[str, int]:
    """Mark every unread notice for the signed-in person as read."""
    updated = SqlNotificationRepository(db).mark_all_read(actor.user_id)
    return {"updated": updated}


@router.post("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: str,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    _: None = Depends(forbid_impersonating),
) -> NotificationResponse:
    """Mark one notice as read."""
    record = SqlNotificationRepository(db).mark_read(notification_id, actor.user_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    return _response(record)
