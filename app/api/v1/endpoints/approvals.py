"""Multifamily owner approval list endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_current_actor, get_db
from app.schemas.approvals import ApprovalListResponse, ApprovalResponse
from app.services.approval_service import ApprovalService, get_approval_service

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _response(record) -> ApprovalResponse:
    return ApprovalResponse(
        approval_id=record.approval_id,
        client_id=record.client_id,
        category_id=record.category_id,
        title=record.title,
        description=record.description,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _service(db: Session = Depends(get_db)) -> ApprovalService:
    return get_approval_service(db)


@router.get("", response_model=ApprovalListResponse)
def list_approvals(
    actor: Actor = Depends(get_current_actor),
    service: ApprovalService = Depends(_service),
) -> ApprovalListResponse:
    """List approvals for the signed-in building (owner DataTable)."""
    if "approvals.view" not in actor.permissions:
        raise HTTPException(status_code=403, detail="Forbidden.")
    if not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    items = service.list_for_client(actor.client_id)
    return ApprovalListResponse(items=[_response(item) for item in items])
