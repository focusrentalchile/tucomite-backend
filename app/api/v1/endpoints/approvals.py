"""Multifamily owner approval list and decide endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_current_actor, get_db
from app.schemas.approvals import ApprovalListResponse, ApprovalResponse
from app.services.approval_service import (
    ApprovalAlreadyDecided,
    ApprovalNotFound,
    ApprovalService,
    get_approval_service,
)

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _response(record) -> ApprovalResponse:
    status = record.status if record.status in {"pending", "approved", "rejected"} else "pending"
    return ApprovalResponse(
        approval_id=record.approval_id,
        client_id=record.client_id,
        category_id=record.category_id,
        title=record.title,
        description=record.description,
        created_at=record.created_at,
        updated_at=record.updated_at,
        status=status,  # type: ignore[arg-type]
        topic_id=record.topic_id,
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


@router.post("/{approval_id}/approve", response_model=ApprovalResponse)
def approve_approval(
    approval_id: str,
    actor: Actor = Depends(get_current_actor),
    service: ApprovalService = Depends(_service),
) -> ApprovalResponse:
    """Owner approves a pending Tema — topic leaves Esperando decisión."""
    if "approvals.view" not in actor.permissions:
        raise HTTPException(status_code=403, detail="Forbidden.")
    if not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    try:
        return _response(service.approve(approval_id, client_id=actor.client_id))
    except ApprovalNotFound as error:
        raise HTTPException(status_code=404, detail="Approval not found.") from error
    except ApprovalAlreadyDecided as error:
        raise HTTPException(status_code=409, detail="Approval already decided.") from error


@router.post("/{approval_id}/reject", response_model=ApprovalResponse)
def reject_approval(
    approval_id: str,
    actor: Actor = Depends(get_current_actor),
    service: ApprovalService = Depends(_service),
) -> ApprovalResponse:
    """Owner rejects a pending Tema — topic closes."""
    if "approvals.view" not in actor.permissions:
        raise HTTPException(status_code=403, detail="Forbidden.")
    if not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    try:
        return _response(service.reject(approval_id, client_id=actor.client_id))
    except ApprovalNotFound as error:
        raise HTTPException(status_code=404, detail="Approval not found.") from error
    except ApprovalAlreadyDecided as error:
        raise HTTPException(status_code=409, detail="Approval already decided.") from error
