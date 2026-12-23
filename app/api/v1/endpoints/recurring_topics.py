"""Multifamily recurring topic endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_current_actor, require_permission
from app.core.database import get_db
from app.repositories.client_repository import SqlClientRepository
from app.schemas.recurring_topics import (
    RecurringTopicListResponse,
    RecurringTopicResponse,
    RecurringTopicUpdateRequest,
)
from app.services.multifamily_owner import is_multifamily_client
from app.services.recurring_topic_service import (
    InvalidRecurrence,
    RecurringTopicNotFound,
    RecurringTopicService,
)
from app.services.topic_category_service import TopicCategoryService

router = APIRouter(tags=["recurring-topics"])


def _multifamily_client_id(actor: Actor, db: Session) -> str:
    """Require a multifamily building for recurring topics."""
    if not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    client = SqlClientRepository(db).get_client(actor.client_id)
    if not is_multifamily_client(client):
        raise HTTPException(status_code=403, detail="Recurring topics are available for Multifamily only.")
    return actor.client_id


@router.get("/recurring-topics", response_model=RecurringTopicListResponse)
def list_recurring_topics(
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> RecurringTopicListResponse:
    """List recurring topics for the signed-in multifamily building."""
    if "matters.create" not in actor.permissions and "matters.comment" not in actor.permissions:
        raise HTTPException(status_code=403, detail="Forbidden.")
    client_id = _multifamily_client_id(actor, db)
    items = RecurringTopicService(db).list_for_client(client_id)
    return RecurringTopicListResponse(items=items)


@router.patch("/recurring-topics/{recurring_id}", response_model=RecurringTopicResponse)
def update_recurring_topic(
    recurring_id: int,
    body: RecurringTopicUpdateRequest,
    actor: Actor = Depends(require_permission("matters", "create")),
    db: Session = Depends(get_db),
) -> RecurringTopicResponse:
    """Edit the content and periodicity of future copies."""
    client_id = _multifamily_client_id(actor, db)
    if not TopicCategoryService(db).is_active_category(client_id, body.category_id):
        raise HTTPException(status_code=422, detail="Choose one of the building categories.")
    try:
        item = RecurringTopicService(db).update(
            recurring_id,
            client_id=client_id,
            title=body.title,
            description=body.description,
            category_id=body.category_id,
            attachment_name=body.attachment_name,
            due_date=body.due_date,
            frequency=body.frequency,
            weekday=body.weekday,
            start_on=body.start_on,
            attachments=(
                [item.model_dump() for item in body.attachments]
                if body.attachments is not None
                else None
            ),
        )
    except RecurringTopicNotFound as error:
        raise HTTPException(status_code=404, detail="Recurring topic not found.") from error
    except InvalidRecurrence as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return RecurringTopicResponse(**item)


@router.delete("/recurring-topics/{recurring_id}", status_code=204, response_class=Response)
def delete_recurring_topic(
    recurring_id: int,
    actor: Actor = Depends(require_permission("matters", "create")),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a recurring topic so it stops creating new copies."""
    client_id = _multifamily_client_id(actor, db)
    try:
        RecurringTopicService(db).delete(recurring_id, client_id=client_id)
    except RecurringTopicNotFound as error:
        raise HTTPException(status_code=404, detail="Recurring topic not found.") from error
    return Response(status_code=204)
