"""Access endpoints: catalog, roles, and users."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from sqlalchemy.orm import Session

from app.api.deps import Actor, get_current_actor, get_role_service, get_user_service, require_permission
from app.core.database import get_db
from app.domain.access import (
    BuildingRoleOccupied,
    DuplicateEmail,
    DuplicateRoleName,
    ProtectedRole,
    ProtectedUser,
    RoleNotFound,
    RoleRecord,
    UnknownPermission,
    UnknownRole,
    UserNotFound,
    UserRecord,
)
from app.repositories.access_repository import SqlAccessRepository
from app.repositories.client_repository import SqlClientRepository
from app.schemas.access import (
    CatalogModule,
    CatalogResponse,
    CreateRoleRequest,
    CreateUserRequest,
    MeResponse,
    RoleListResponse,
    RoleResponse,
    SetPermissionRequest,
    UpdateUserRequest,
    UserListResponse,
    UserResponse,
)
from app.services.access_service import PermissionPolicy, RoleService, UserService
from app.services.committee_access import ensure_committee_access, is_listed_committee_member

router = APIRouter(tags=["access"])


def _role_response(role: RoleRecord) -> RoleResponse:
    return RoleResponse(
        id=role.id,
        name=role.name,
        system=role.system,
        permissions=sorted(role.permissions),
        client_id=role.client_id,
    )


def _user_response(
    user: UserRecord,
    *,
    protected: bool = False,
    role_key: str = "",
) -> UserResponse:
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role_id=user.role_id,
        role_key=role_key,
        protected=protected,
        client_id=user.client_id,
        floor_number=user.floor_number,
        apartment_number=user.apartment_number,
        rut=user.rut or "",
    )


def _client_admin_id(db: Session, client_id: str | None) -> str | None:
    if not client_id:
        return None
    client = SqlClientRepository(db).get_client(client_id)
    return None if client is None else client.admin_user_id


def _scoped_users(
    service: UserService,
    actor: Actor,
    db: Session,
) -> tuple[list[UserRecord], frozenset[str]]:
    """Return building users visible to the actor and protected user ids.

    Users and roles belong to the building forever. Management periods only
    scope topics/projects; closed work moves to Agreements as history.
    """
    access = SqlAccessRepository(db)
    roles = {role.id: role for role in access.list_roles()}
    admin_id = _client_admin_id(db, actor.client_id)
    protected_ids = frozenset({admin_id} if admin_id else ())
    users: list[UserRecord] = []
    for user in service.list_users():
        role = roles.get(user.role_id)
        if role is not None and role.system:
            continue
        if actor.is_super_admin:
            users.append(user)
            continue
        if actor.client_id and user.client_id == actor.client_id:
            users.append(user)
    users.sort(key=lambda item: item.full_name.casefold())
    return users, protected_ids


def _ensure_role_in_scope(db: Session, actor: Actor, role_id: str | None) -> None:
    """A building role type can only be assigned inside its own building."""
    if not role_id:
        return
    role = SqlAccessRepository(db).get_role(role_id)
    if role is None or role.client_id is None:
        return
    if actor.is_super_admin or role.client_id != actor.client_id:
        raise HTTPException(status_code=422, detail="Role not found.")


def _ensure_user_in_scope(db: Session, actor: Actor, user_id: str) -> None:
    """Building actors only change people of their own building."""
    if actor.is_super_admin:
        return
    user = SqlAccessRepository(db).get_user(user_id)
    if user is None or not actor.client_id or user.client_id != actor.client_id:
        raise HTTPException(status_code=404, detail="User not found.")


@router.get("/access/me", response_model=MeResponse)
def read_me(
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> MeResponse:
    """Return the person performing the request until sign-in selects another actor."""
    access = SqlAccessRepository(db)
    user = next((item for item in access.list_users() if item.id == actor.user_id), None)
    if user is None:
        raise HTTPException(status_code=503, detail="Current user is not available.")
    role = access.get_role(user.role_id)
    client = None
    if user.client_id:
        from app.repositories.client_repository import SqlClientRepository

        client = SqlClientRepository(db).get_client(user.client_id)
    from app.services.multifamily_owner import migrate_user_to_multifamily_owner, resolve_session_role

    if role is not None:
        user, role = migrate_user_to_multifamily_owner(access, user, role, client=client)
        role_key, permission_set = resolve_session_role(access, role, client=client)
        role_name = role.name
    else:
        role_key = "super_admin" if actor.is_super_admin else ""
        permission_set = actor.permissions
        role_name = ""
    if not actor.is_super_admin:
        ensure_committee_access(db, user.id, role_name, permission_set)
    return MeResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role_id=user.role_id,
        role_key=role_key,
        permissions=sorted(permission_set),
        is_committee_member=is_listed_committee_member(db, user.id),
        is_super_admin=actor.is_super_admin,
        client_id=user.client_id,
        floor_number=user.floor_number,
        apartment_number=user.apartment_number,
        client_type=None if client is None else getattr(client, "client_type", None),
        client_type_id=None if client is None else getattr(client, "client_type_id", None),
    )


@router.get("/access/catalog", response_model=CatalogResponse)
def read_catalog(
    service: RoleService = Depends(get_role_service),
    _: object = Depends(require_permission("roles", "view")),
) -> CatalogResponse:
    """Return the modules and functionalities stored from the code registry."""
    modules = service.list_catalog()
    return CatalogResponse(
        modules=[CatalogModule(key=module.key, functionalities=list(module.functionalities)) for module in modules],
    )


@router.get("/roles", response_model=RoleListResponse)
def read_roles(
    service: RoleService = Depends(get_role_service),
    actor: Actor = Depends(get_current_actor),
) -> RoleListResponse:
    """Return every assignable role. Needs roles.view or users.create/view."""
    policy = PermissionPolicy()
    allowed = (
        actor.is_super_admin
        or policy.allows(actor.permissions, "roles", "view")
        or policy.allows(actor.permissions, "users", "view")
        or policy.allows(actor.permissions, "users", "create")
    )
    if not allowed:
        raise HTTPException(status_code=403, detail="Forbidden.")
    client_id = None if actor.is_super_admin else actor.client_id
    return RoleListResponse(
        items=[_role_response(role) for role in service.list_roles(client_id=client_id)],
    )


@router.post("/roles", response_model=RoleResponse, status_code=201)
def create_role(
    body: CreateRoleRequest,
    service: RoleService = Depends(get_role_service),
    _: object = Depends(require_permission("roles", "create")),
) -> RoleResponse:
    """Create a role with no permissions."""
    try:
        role = service.create_role(body.name)
    except DuplicateRoleName:
        raise HTTPException(status_code=409, detail="Role name already exists.") from None
    return _role_response(role)


@router.patch("/roles/{role_id}/permissions", response_model=RoleResponse)
def set_permission(
    role_id: str,
    body: SetPermissionRequest,
    service: RoleService = Depends(get_role_service),
    _: object = Depends(require_permission("roles", "update")),
) -> RoleResponse:
    """Grant or remove one permission. The checkbox is the whole action."""
    try:
        role = service.set_permission(role_id, body.module_key, body.functionality_key, body.granted)
    except RoleNotFound:
        raise HTTPException(status_code=404, detail="Role not found.") from None
    except ProtectedRole:
        raise HTTPException(status_code=409, detail="The system role keeps every permission.") from None
    except UnknownPermission:
        raise HTTPException(status_code=422, detail="Unknown permission.") from None
    return _role_response(role)


@router.delete("/roles/{role_id}", status_code=204, response_class=Response)
def remove_role(
    role_id: str,
    service: RoleService = Depends(get_role_service),
    _: object = Depends(require_permission("roles", "delete")),
) -> Response:
    """Delete a building role and every user that holds it. System role stays."""
    try:
        service.delete_role(role_id)
    except RoleNotFound as error:
        raise HTTPException(status_code=404, detail="Role not found.") from error
    except ProtectedRole as error:
        raise HTTPException(status_code=409, detail="This role cannot be removed.") from error
    return Response(status_code=204)


@router.get("/users", response_model=UserListResponse)
def read_users(
    service: UserService = Depends(get_user_service),
    actor: Actor = Depends(require_permission("users", "view")),
    db: Session = Depends(get_db),
) -> UserListResponse:
    """Return users in the actor's building. The building admin is marked protected."""
    users, protected_ids = _scoped_users(service, actor, db)
    roles = {role.id: role.name for role in SqlAccessRepository(db).list_roles()}
    return UserListResponse(
        items=[
            _user_response(
                user,
                protected=user.id in protected_ids,
                role_key=roles.get(user.role_id, ""),
            )
            for user in users
        ],
    )


@router.post("/users", response_model=UserResponse, status_code=201)
def create_user(
    body: CreateUserRequest,
    service: UserService = Depends(get_user_service),
    actor: Actor = Depends(require_permission("users", "create")),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Create a user in the actor's building and assign a non-system role."""
    if not actor.is_super_admin and not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    _ensure_role_in_scope(db, actor, body.role_id)
    try:
        user = service.create_user(
            body.full_name,
            body.email,
            body.password,
            body.role_id,
            client_id=None if actor.is_super_admin else actor.client_id,
            period_id=None,
            floor_number=body.floor_number,
            apartment_number=body.apartment_number,
            rut=body.rut,
            must_change_password=body.must_change_password,
        )
    except DuplicateEmail:
        raise HTTPException(status_code=409, detail="Email already exists.") from None
    except BuildingRoleOccupied:
        raise HTTPException(
            status_code=409,
            detail="This building already has that role.",
        ) from None
    except UnknownRole:
        raise HTTPException(status_code=422, detail="Role not found.") from None
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    admin_id = _client_admin_id(db, actor.client_id)
    access = SqlAccessRepository(db)
    role = access.get_role(user.role_id)
    role_key = role.name if role is not None else ""
    building_name = ""
    if user.client_id:
        from app.repositories.client_repository import SqlClientRepository

        client = SqlClientRepository(db).get_client(user.client_id)
        building_name = client.name if client is not None else ""
    from app.services.onboarding_email import send_role_invite_email

    send_role_invite_email(
        db,
        role_key=role_key,
        to_email=user.email,
        name=user.full_name,
        building_name=building_name,
        login_email=user.email,
        temporary_password=body.password,
    )
    return _user_response(
        user,
        protected=user.id == admin_id,
        role_key=role_key,
    )


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: str,
    body: UpdateUserRequest,
    service: UserService = Depends(get_user_service),
    actor: Actor = Depends(require_permission("users", "create")),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Update a user's name, email, optional password, and optional role."""
    _ensure_user_in_scope(db, actor, user_id)
    _ensure_role_in_scope(db, actor, body.role_id)
    _, protected_ids = _scoped_users(service, actor, db)
    try:
        user = service.update_user(
            user_id,
            body.full_name,
            body.email,
            body.password,
            body.role_id,
            floor_number=body.floor_number,
            apartment_number=body.apartment_number,
            rut=body.rut,
            protected_user_ids=protected_ids,
        )
    except UserNotFound:
        raise HTTPException(status_code=404, detail="User not found.") from None
    except DuplicateEmail:
        raise HTTPException(status_code=409, detail="Email already exists.") from None
    except ProtectedUser:
        raise HTTPException(status_code=409, detail="The building admin cannot be changed.") from None
    except UnknownRole:
        raise HTTPException(status_code=422, detail="Role not found.") from None
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    role = SqlAccessRepository(db).get_role(user.role_id)
    return _user_response(
        user,
        protected=user.id in protected_ids,
        role_key=role.name if role is not None else "",
    )


@router.delete("/users/{user_id}", status_code=204, response_class=Response)
def delete_user(
    user_id: str,
    service: UserService = Depends(get_user_service),
    actor: Actor = Depends(require_permission("users", "delete")),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a user. Only the building owner (users.delete) may remove people."""
    _ensure_user_in_scope(db, actor, user_id)
    _, protected_ids = _scoped_users(service, actor, db)
    try:
        service.delete_user(user_id, protected_user_ids=protected_ids)
    except UserNotFound:
        raise HTTPException(status_code=404, detail="User not found.") from None
    except ProtectedUser:
        raise HTTPException(status_code=409, detail="The building admin cannot be deleted.") from None
    return Response(status_code=204)

