"""Multifamily owner approval list and decide endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_current_actor, get_db
from app.schemas.approvals import (
    ApprovalListResponse,
    ApprovalRejectRequest,
    ApprovalResponse,
)
from app.services.approval_service import (
    ApprovalAlreadyDecided,
    ApprovalNotFound,
    ApprovalService,
    InvalidRejectionReason,
    get_approval_service,
)
from app.services.multifamily_notices import (
    add_bell_notices,
    property_manager_recipients,
    send_notice_emails,
)

router = APIRouter(prefix="/approvals", tags=["approvals"])

ADMIN_TOPICS_URL = "https://admin.tucomite.cl/topics"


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
        rejection_reason=record.rejection_reason,
    )


def _service(db: Session = Depends(get_db)) -> ApprovalService:
    return get_approval_service(db)


def _notify_property_managers(
    db: Session,
    *,
    client_id: str,
    actor_id: str,
    approved: bool,
    title: str,
    reason: str | None = None,
) -> None:
    """Bell + email the building Property Managers after the Owner decides."""
    recipients = [
        user
        for user in property_manager_recipients(db, client_id)
        if user.id != actor_id
    ]
    if not recipients:
        return
    if approved:
        notice_title = "Tema aprobado"
        body = f"El propietario aprobó el tema «{title}». Ya está En ejecución."
        kind = "topic_approval_approved"
    else:
        notice_title = "Tema rechazado"
        cleaned = (reason or "").strip()
        body = f"El propietario rechazó el tema «{title}»."
        if cleaned:
            body = f"{body} Motivo: {cleaned}"
        kind = "topic_approval_rejected"
    add_bell_notices(db, recipients, kind=kind, title=notice_title, body=body)
    send_notice_emails(
        db,
        recipients,
        subject=notice_title,
        title=notice_title,
        body=body,
        detail=title,
        link_url=ADMIN_TOPICS_URL,
        link_label="Ver temas",
    )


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
    db: Session = Depends(get_db),
) -> ApprovalResponse:
    """Owner approves a pending Tema — topic leaves Esperando decisión."""
    if "approvals.view" not in actor.permissions:
        raise HTTPException(status_code=403, detail="Forbidden.")
    if not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    try:
        saved = service.approve(approval_id, client_id=actor.client_id)
    except ApprovalNotFound as error:
        raise HTTPException(status_code=404, detail="Approval not found.") from error
    except ApprovalAlreadyDecided as error:
        raise HTTPException(status_code=409, detail="Approval already decided.") from error
    _notify_property_managers(
        db,
        client_id=actor.client_id,
        actor_id=actor.user_id,
        approved=True,
        title=saved.title,
    )
    return _response(saved)


@router.post("/{approval_id}/reject", response_model=ApprovalResponse)
def reject_approval(
    approval_id: str,
    body: ApprovalRejectRequest,
    actor: Actor = Depends(get_current_actor),
    service: ApprovalService = Depends(_service),
    db: Session = Depends(get_db),
) -> ApprovalResponse:
    """Owner rejects a pending Tema — topic closes. A reason is required."""
    if "approvals.view" not in actor.permissions:
        raise HTTPException(status_code=403, detail="Forbidden.")
    if not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    try:
        saved = service.reject(approval_id, client_id=actor.client_id, reason=body.reason)
    except ApprovalNotFound as error:
        raise HTTPException(status_code=404, detail="Approval not found.") from error
    except ApprovalAlreadyDecided as error:
        raise HTTPException(status_code=409, detail="Approval already decided.") from error
    except InvalidRejectionReason as error:
        raise HTTPException(status_code=422, detail="A rejection reason is required.") from error
    _notify_property_managers(
        db,
        client_id=actor.client_id,
        actor_id=actor.user_id,
        approved=False,
        title=saved.title,
        reason=saved.rejection_reason,
    )
    return _response(saved)
