"""Role types that the Owner or Property Manager of a multifamily building manage."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_current_actor, get_role_service
from app.core.database import get_db
from app.domain.access import DuplicateRoleName, RoleInUse, RoleNotFound, RoleRecord, UnknownPermission
from app.repositories.access_repository import SqlAccessRepository
from app.repositories.client_repository import SqlClientRepository
from app.schemas.building_roles import (
    BuildingRoleListResponse,
    BuildingRoleRequest,
    BuildingRoleResponse,
)
from app.services.access_bootstrap import BUILDING_GRANTABLE_PERMISSIONS
from app.services.access_service import RoleService

router = APIRouter(tags=["building-roles"])

_MANAGER_ROLE_NAMES = frozenset({"owner", "property_manager"})


def require_building_manager(
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> Actor:
    """Owner or Property Manager of a multifamily building."""
    if not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    client = SqlClientRepository(db).get_client(actor.client_id)
    if client is None or (client.client_type or "").casefold() != "multifamily":
        raise HTTPException(status_code=403, detail="Only multifamily buildings manage role types.")
    if client.admin_user_id == actor.user_id:
        return actor
    access = SqlAccessRepository(db)
    user = access.get_user(actor.user_id)
    role = access.get_role(user.role_id) if user is not None else None
    if role is None or role.name.casefold() not in _MANAGER_ROLE_NAMES:
        raise HTTPException(status_code=403, detail="Forbidden.")
    return actor


def _response(role: RoleRecord, db: Session) -> BuildingRoleResponse:
    return BuildingRoleResponse(
        id=role.id,
        name=role.name,
        permissions=sorted(role.permissions),
        user_count=SqlAccessRepository(db).count_users_with_role(role.id),
    )


@router.get("/building-roles", response_model=BuildingRoleListResponse)
def list_building_roles(
    service: RoleService = Depends(get_role_service),
    actor: Actor = Depends(require_building_manager),
    db: Session = Depends(get_db),
) -> BuildingRoleListResponse:
    """Role types of the actor's building and the permissions they may grant."""
    roles = sorted(service.list_building_roles(actor.client_id), key=lambda item: item.name.casefold())
    return BuildingRoleListResponse(
        items=[_response(role, db) for role in roles],
        grantable_permissions=sorted(BUILDING_GRANTABLE_PERMISSIONS),
    )


@router.post("/building-roles", response_model=BuildingRoleResponse, status_code=201)
def create_building_role(
    body: BuildingRoleRequest,
    service: RoleService = Depends(get_role_service),
    actor: Actor = Depends(require_building_manager),
    db: Session = Depends(get_db),
) -> BuildingRoleResponse:
    """Create a role type for the building."""
    try:
        role = service.create_building_role(actor.client_id, body.name, body.permissions)
    except DuplicateRoleName:
        raise HTTPException(status_code=409, detail="Role name already exists.") from None
    except UnknownPermission:
        raise HTTPException(status_code=422, detail="That permission cannot be granted.") from None
    return _response(role, db)


@router.patch("/building-roles/{role_id}", response_model=BuildingRoleResponse)
def update_building_role(
    role_id: str,
    body: BuildingRoleRequest,
    service: RoleService = Depends(get_role_service),
    actor: Actor = Depends(require_building_manager),
    db: Session = Depends(get_db),
) -> BuildingRoleResponse:
    """Rename a building role type and replace its permissions."""
    try:
        role = service.update_building_role(actor.client_id, role_id, body.name, body.permissions)
    except RoleNotFound:
        raise HTTPException(status_code=404, detail="Role not found.") from None
    except DuplicateRoleName:
        raise HTTPException(status_code=409, detail="Role name already exists.") from None
    except UnknownPermission:
        raise HTTPException(status_code=422, detail="That permission cannot be granted.") from None
    return _response(role, db)


@router.delete("/building-roles/{role_id}", status_code=204, response_class=Response)
def delete_building_role(
    role_id: str,
    service: RoleService = Depends(get_role_service),
    actor: Actor = Depends(require_building_manager),
) -> Response:
    """Delete a building role type nobody holds."""
    try:
        service.delete_building_role(actor.client_id, role_id)
    except RoleNotFound:
        raise HTTPException(status_code=404, detail="Role not found.") from None
    except RoleInUse:
        raise HTTPException(status_code=409, detail="Some people still hold this role.") from None
    return Response(status_code=204)
