"""Multifamily monthly and annual minutes endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import Actor, require_permission
from app.core.database import get_db
from app.models.periodic_minutes import PeriodicMinutesModel
from app.repositories.client_repository import SqlClientRepository
from app.schemas.periodic_minutes import PeriodicMinutesListResponse, PeriodicMinutesResponse
from app.services.multifamily_owner import is_multifamily_client
from app.services.periodic_minutes_service import PeriodicMinutesNotFound, PeriodicMinutesService

router = APIRouter(tags=["periodic-minutes"])


def _multifamily_client_id(actor: Actor, db: Session) -> str:
    """Periodic minutes belong to one multifamily building."""
    if not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    client = SqlClientRepository(db).get_client(actor.client_id)
    if not is_multifamily_client(client):
        raise HTTPException(status_code=403, detail="Periodic minutes are available for Multifamily only.")
    return actor.client_id


def _response(row: PeriodicMinutesModel) -> PeriodicMinutesResponse:
    return PeriodicMinutesResponse(
        id=row.id,
        period_kind=row.period_kind,
        period_key=row.period_key,
        minutes_number=row.minutes_number,
        code=row.code,
        title=row.title,
        summary=row.summary,
        pdf_name=row.pdf_name,
        created_at=row.created_at.isoformat(),
    )


@router.get("/periodic-minutes", response_model=PeriodicMinutesListResponse)
def list_periodic_minutes(
    actor: Actor = Depends(require_permission("agreements", "view")),
    db: Session = Depends(get_db),
) -> PeriodicMinutesListResponse:
    """List monthly and annual minutes of the signed-in building."""
    client_id = _multifamily_client_id(actor, db)
    rows = PeriodicMinutesService(db).list_for_client(client_id)
    return PeriodicMinutesListResponse(items=[_response(row) for row in rows])


@router.get("/periodic-minutes/{minutes_id}/pdf")
def download_periodic_minutes_pdf(
    minutes_id: str,
    actor: Actor = Depends(require_permission("agreements", "view")),
    db: Session = Depends(get_db),
) -> Response:
    """Download the formal PDF of one minutes document."""
    client_id = _multifamily_client_id(actor, db)
    try:
        row = PeriodicMinutesService(db).get_for_client(client_id, minutes_id)
    except PeriodicMinutesNotFound as error:
        raise HTTPException(status_code=404, detail="Minutes not found.") from error
    return Response(
        content=row.pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{row.pdf_name or "minutes.pdf"}"'},
    )
