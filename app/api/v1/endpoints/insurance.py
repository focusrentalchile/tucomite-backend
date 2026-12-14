"""Authenticated insurance quote requests for Seguros Las Condes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_current_actor, get_db
from app.repositories.client_repository import SqlClientRepository
from app.services.email_service import EmailNotConfigured, EmailSendError
from app.services.insurance_service import InsuranceQuoteService

router = APIRouter(prefix="/insurance", tags=["insurance"])


@router.post("/quotes", status_code=204, response_class=Response)
async def create_insurance_quote(
    insurance_need: str = Form(...),
    full_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    policy_file: UploadFile | None = File(None),
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> Response:
    """Accept a quote form and email Seguros Las Condes partners."""
    building_name = ""
    if actor.client_id:
        client = SqlClientRepository(db).get_client(actor.client_id)
        if client is not None:
            building_name = client.name or ""

    policy_filename = None
    policy_bytes = None
    policy_content_type = None
    if policy_file is not None and policy_file.filename:
        policy_filename = policy_file.filename
        policy_bytes = await policy_file.read()
        policy_content_type = policy_file.content_type or "application/octet-stream"

    service = InsuranceQuoteService()
    try:
        service.submit_quote(
            insurance_need=insurance_need,
            full_name=full_name,
            email=email,
            phone=phone,
            policy_filename=policy_filename,
            policy_bytes=policy_bytes,
            policy_content_type=policy_content_type,
            building_name=building_name,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except EmailNotConfigured as error:
        raise HTTPException(status_code=503, detail="Email is not configured.") from error
    except EmailSendError as error:
        raise HTTPException(status_code=502, detail="Could not send the quote email.") from error
    return Response(status_code=204)
