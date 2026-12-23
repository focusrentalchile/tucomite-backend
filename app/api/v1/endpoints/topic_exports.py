"""Download multifamily Temas as a professional Excel or PDF file."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_current_actor, get_topic_service
from app.core.database import get_db
from app.repositories.client_repository import SqlClientRepository
from app.repositories.period_repository import SqlPeriodRepository
from app.services.topic_export_service import build_export_rows, export_pdf, export_xlsx
from app.services.topic_scope import list_topics_for_building
from app.services.topic_service import TopicService

router = APIRouter(tags=["topic-exports"])

_MEDIA_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


class TopicExportRequest(BaseModel):
    """Empty ``topic_ids`` exports every Tema on the board."""

    format: Literal["xlsx", "pdf"]
    topic_ids: list[str] = Field(default_factory=list, max_length=500)


@router.post("/topic-exports")
def export_topics(
    body: TopicExportRequest,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> Response:
    """Return the selected Temas of the actor's building as an attachment."""
    if not ({"matters.create", "matters.comment"} & set(actor.permissions)) or not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    client = SqlClientRepository(db).get_client(actor.client_id)
    if client is None or (client.client_type or "").casefold() != "multifamily":
        raise HTTPException(status_code=403, detail="Only multifamily buildings export Temas.")
    topics = list_topics_for_building(service, SqlPeriodRepository(db), client_id=actor.client_id)
    wanted = [item.strip() for item in body.topic_ids if item and item.strip()]
    if wanted:
        by_id = {topic.id: topic for topic in topics}
        topics = [by_id[topic_id] for topic_id in wanted if topic_id in by_id]
        if not topics:
            raise HTTPException(status_code=404, detail="Topic not found.")
    rows = build_export_rows(db, actor.client_id, topics)
    content = export_xlsx(client.name, rows) if body.format == "xlsx" else export_pdf(client.name, rows)
    filename = f"temas.{body.format}" if len(rows) != 1 else f"tema.{body.format}"
    return Response(
        content=content,
        media_type=_MEDIA_TYPES[body.format],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
