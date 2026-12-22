"""Platform client endpoints for the super admin."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_client_service, require_permission, require_super_admin
from app.core.database import get_db
from app.domain.access import DuplicateEmail
from app.domain.license import evaluate_license
from app.repositories.access_repository import SqlAccessRepository
from app.schemas.clients import (
    ClientListResponse,
    ClientResponse,
    ClientTypeListResponse,
    ClientTypeResponse,
    CreateClientRequest,
    UpdateClientRequest,
)
from app.services.client_service import (
    ClientNotFound,
    ClientService,
    ClientTypeNotFound,
    DuplicateClientName,
    LicenseStillActive,
)
from app.services.onboarding_email import send_client_activation_email, send_role_invite_email

router = APIRouter(prefix="/clients", tags=["clients"])
logger = logging.getLogger(__name__)


def _client_response(
    client,
    admin_email: str,
    *,
    responsible_rut: str = "",
    email_sent: bool | None = None,
    email_error: str | None = None,
) -> ClientResponse:
    license = evaluate_license(client.license_starts_at, client.license_ends_at)
    return ClientResponse(
        id=client.id,
        name=client.name,
        admin_user_id=client.admin_user_id,
        admin_email=admin_email,
        address=getattr(client, "address", "") or "",
        responsible_name=getattr(client, "responsible_name", "") or "",
        responsible_rut=responsible_rut or "",
        building_rut=getattr(client, "building_rut", "") or "",
        client_type_id=getattr(client, "client_type_id", "residential") or "residential",
        client_type=getattr(client, "client_type", "residential") or "residential",
        license_starts_at=client.license_starts_at,
        license_ends_at=client.license_ends_at,
        license_status=license.status,
        email_sent=email_sent,
        email_error=email_error,
    )


def _create_client_account(
    body: CreateClientRequest,
    service: ClientService,
    db: Session,
    *,
    send_temporary_password_email: bool,
    require_activation: bool = False,
) -> ClientResponse:
    """Shared create path for admin (temp password email) and public self-registration."""
    try:
        client, admin = service.create_client(
            body.name,
            body.email,
            body.password,
            body.license_starts_at,
            body.license_ends_at,
            address=body.address,
            responsible_name=body.responsible_name,
            responsible_rut=body.responsible_rut,
            building_rut=body.building_rut,
            client_type_id=body.client_type_id,
            must_change_password=send_temporary_password_email,
            require_activation=require_activation,
        )
    except DuplicateClientName:
        raise HTTPException(status_code=409, detail="Client name already exists.") from None
    except DuplicateEmail:
        raise HTTPException(status_code=409, detail="Email already registered.") from None
    except ClientTypeNotFound:
        raise HTTPException(status_code=422, detail="Unknown client type.") from None
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    if require_activation:
        token = admin.activation_token or ""
        invite = send_client_activation_email(
            db,
            to_email=admin.email,
            name=admin.full_name or client.responsible_name or client.name,
            building_name=client.name,
            activation_token=token,
        )
        return _client_response(
            client,
            admin.email,
            responsible_rut=admin.rut,
            email_sent=invite.sent,
            email_error=invite.error or None,
        )
    if not send_temporary_password_email:
        return _client_response(
            client,
            admin.email,
            responsible_rut=admin.rut,
            email_sent=None,
            email_error=None,
        )
    invite = send_role_invite_email(
        db,
        role_key="client",
        to_email=admin.email,
        name=admin.full_name or client.responsible_name or client.name,
        building_name=client.name,
        login_email=admin.email,
        temporary_password=body.password,
    )
    return _client_response(
        client,
        admin.email,
        responsible_rut=admin.rut,
        email_sent=invite.sent,
        email_error=invite.error or None,
    )


@router.get("/types", response_model=ClientTypeListResponse)
def list_client_types(
    service: ClientService = Depends(get_client_service),
    _: object = Depends(require_permission("clients", "view")),
) -> ClientTypeListResponse:
    """Return residential and multifamily catalog rows for the create form."""
    items = [
        ClientTypeResponse(
            client_type_id=item.client_type_id,
            client_type=item.client_type,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
        for item in service.list_client_types()
    ]
    return ClientTypeListResponse(items=items)


@router.get("", response_model=ClientListResponse)
def list_clients(
    service: ClientService = Depends(get_client_service),
    db: Session = Depends(get_db),
    _: object = Depends(require_permission("clients", "view")),
) -> ClientListResponse:
    """Return every client for the platform super admin."""
    access = SqlAccessRepository(db)
    items: list[ClientResponse] = []
    for client in service.list_clients():
        admin = access.get_user(client.admin_user_id)
        items.append(
            _client_response(
                client,
                admin.email if admin else "",
                responsible_rut=admin.rut if admin else "",
            ),
        )
    return ClientListResponse(items=items)


@router.post("/register", response_model=ClientResponse, status_code=201)
def register_client(
    _body: CreateClientRequest,
) -> ClientResponse:
    """Legacy public register is closed; invitations own the secure path."""
    raise HTTPException(
        status_code=403,
        detail="Registration requires a valid invitation link.",
    )


@router.post("", response_model=ClientResponse, status_code=201)
def create_client(
    body: CreateClientRequest,
    service: ClientService = Depends(get_client_service),
    db: Session = Depends(get_db),
    _: object = Depends(require_permission("clients", "create")),
) -> ClientResponse:
    """Create a client and its administrator account."""
    return _create_client_account(body, service, db, send_temporary_password_email=True)


@router.put("/{client_id}", response_model=ClientResponse)
def update_client(
    client_id: str,
    body: UpdateClientRequest,
    service: ClientService = Depends(get_client_service),
    _: object = Depends(require_super_admin),
) -> ClientResponse:
    """Update a client, license window, and administrator credentials (super admin)."""
    try:
        client, admin = service.update_client(
            client_id,
            body.name,
            body.email,
            body.password,
            body.license_starts_at,
            body.license_ends_at,
            address=body.address,
            responsible_name=body.responsible_name,
            responsible_rut=body.responsible_rut,
            building_rut=body.building_rut,
            client_type_id=body.client_type_id,
        )
    except ClientNotFound:
        raise HTTPException(status_code=404, detail="Client not found.") from None
    except DuplicateClientName:
        raise HTTPException(status_code=409, detail="Client name already exists.") from None
    except DuplicateEmail:
        raise HTTPException(status_code=409, detail="Email already registered.") from None
    except ClientTypeNotFound:
        raise HTTPException(status_code=422, detail="Unknown client type.") from None
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return _client_response(client, admin.email, responsible_rut=admin.rut)


@router.post("/{client_id}/renew-license", response_model=ClientResponse)
def renew_client_license(
    client_id: str,
    service: ClientService = Depends(get_client_service),
    _: object = Depends(require_super_admin),
) -> ClientResponse:
    """Renew a client license for 30 days when the current window has ended."""
    try:
        client, admin = service.renew_license(client_id)
    except ClientNotFound:
        raise HTTPException(status_code=404, detail="Client not found.") from None
    except LicenseStillActive as error:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "license_still_active",
                "days_remaining": error.days_remaining,
            },
        ) from None
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return _client_response(client, admin.email, responsible_rut=admin.rut)


@router.delete("/{client_id}", status_code=204, response_class=Response)
def delete_client(
    client_id: str,
    service: ClientService = Depends(get_client_service),
    _: object = Depends(require_super_admin),
) -> Response:
    """Delete a client and every user that belongs to it (super admin)."""
    from sqlalchemy.exc import IntegrityError

    try:
        service.delete_client(client_id)
    except ClientNotFound:
        raise HTTPException(status_code=404, detail="Client not found.") from None
    except IntegrityError as error:
        # Ensure a failed purge never leaves a half-deleted client committed.
        logger.exception("Client delete blocked by related rows: %s", client_id)
        cause = str(getattr(error, "orig", error))[:240]
        raise HTTPException(
            status_code=409,
            detail=f"No se pudo eliminar el cliente porque aún tiene datos relacionados ({cause}).",
        ) from error
    except Exception as error:
        logger.exception("Client delete failed: %s", client_id)
        raise HTTPException(
            status_code=409,
            detail=f"No se pudo eliminar el cliente: {type(error).__name__}.",
        ) from error
    return Response(status_code=204)

