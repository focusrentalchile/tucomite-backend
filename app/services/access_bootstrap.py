"""Keeps the MySQL access catalog and starter roles aligned with code."""

import uuid
from datetime import date, timedelta

from app.core.access_catalog import AccessCatalog
from app.domain.access import ClientRecord, RoleRecord, UserRecord
from app.repositories.access_repository import AccessRepository
from app.repositories.client_repository import ClientRepository
from app.utils.passwords import hash_password

DEMO_CLIENT_NAME = "Cliente de prueba"
# Shared by demo building accounts (administrator / committee / caretaker).
DEMO_BUILDING_PASSWORD = "123456"
# Building owner login. Legacy seed used admin@; bootstrap renames it.
DEMO_CLIENT_EMAIL = "client@tucomite.cl"
LEGACY_DEMO_CLIENT_EMAIL = "admin@tucomite.cl"

# English role keys. The admin site translates them in the Spanish locale.
# Residential building roles: committee, caretaker, resident, legal, client,
# admin_assistant (Asistente de administrador), administrator.
# Multifamily building roles: owner, property_manager, landing_team, resident.
CLIENT_PERMISSIONS: frozenset[str] = frozenset(
    {
        "agreements.view",
        "agreements.vote",
        "matters.create",
        "matters.comment",
        "tasks.assign",
        "progress.view",
        "progress.update",
        "documents.view",
        "notifications.receive",
        "users.view",
        "users.create",
        "users.delete",
        "management.approve_import",
        "legal.view",
        "support.view",
        "support.create",
    }
)

STARTER_ROLES: dict[str, frozenset[str]] = {
    "committee": frozenset(
        {
            "agreements.view",
            "matters.create",
            "matters.comment",
            "agreements.vote",
            "tasks.assign",
            "progress.view",
            "progress.update",
            "documents.view",
            "notifications.receive",
            "management.approve_import",
            "legal.view",
            "support.view",
            "support.create",
            "users.view",
            "users.create",
        }
    ),
    "administrator": frozenset(
        {
            "agreements.view",
            "management.view",
            "management.create",
            "management.reply",
            "management.update",
            "messages.manage",
            "notifications.receive",
        }
    ),
    # Same Gestión tools as administrator; assignable (administrator is a singleton).
    "admin_assistant": frozenset(
        {
            "agreements.view",
            "management.view",
            "management.create",
            "management.reply",
            "management.update",
            "messages.manage",
            "notifications.receive",
        }
    ),
    # On-site building caretaker (Spanish UI: Mayordomo) — same tools as administrator.
    "caretaker": frozenset(
        {
            "agreements.view",
            "management.view",
            "management.create",
            "management.reply",
            "management.update",
            "messages.manage",
            "notifications.receive",
        }
    ),
    # Building resident (Spanish UI: Residente). Sidebar: Inicio + Mensajes + Legal (visible only).
    "resident": frozenset(
        {
            "messages.view",
            "messages.create",
            "messages.update",
            "messages.delete",
            "notifications.receive",
            "legal.see",
        }
    ),
    # Building legal counsel. Sidebar: Inicio + Casos (kanban En espera / En proceso / Finalizado).
    "legal": frozenset(
        {
            "legal.view",
            "legal.reply",
            "legal.update",
            "notifications.receive",
        }
    ),
    # Building owner. Full building tools except Gestión (administrators only).
    "client": CLIENT_PERMISSIONS,
    # Multifamily owner: Home, Approvals, Topics, Recurring, Minutes, Legal, Users and Invitations.
    "owner": frozenset(
        {
            "notifications.receive",
            "approvals.view",
            "matters.create",
            "matters.comment",
            "agreements.view",
            "progress.view",
            "users.view",
            "users.create",
            "users.delete",
            "legal.view",
        }
    ),
    # Multifamily property manager. Temas like residential client (execute / vote / assign).
    "property_manager": frozenset(
        {
            "legal.view",
            "notifications.receive",
            "matters.create",
            "matters.comment",
            "agreements.vote",
            "tasks.assign",
            "progress.view",
            "progress.update",
            "documents.view",
            "users.view",
            "users.create",
        }
    ),
    # Multifamily landing team. Stub permissions until product screens land.
    "landing_team": frozenset({"notifications.receive"}),
}

# Shown on /roles. Not offered when assigning a role in Usuarios (one owner per building).
HIDDEN_ROLES: frozenset[str] = frozenset()
NON_ASSIGNABLE_ROLES: frozenset[str] = frozenset({"client", "owner"})

# What an Owner or Property Manager may grant to a role type of their own building.
BUILDING_GRANTABLE_PERMISSIONS: frozenset[str] = frozenset(
    {
        "matters.create",
        "matters.comment",
        "approvals.view",
        "agreements.view",
        "progress.view",
        "documents.view",
        "notifications.receive",
        "legal.view",
    }
)


def bootstrap_access(
    repository: AccessRepository,
    catalog: AccessCatalog,
    clients: ClientRepository | None = None,
) -> None:
    """Sync modules and starter roles. Platform users are stored only in the database."""
    _migrate_legacy_management_permissions(repository)
    _migrate_resident_role_to_caretaker(repository)
    repository.replace_catalog(catalog.modules())
    keys = catalog.permission_keys()
    role = repository.get_system_role()
    if role is None:
        repository.add_role(
            RoleRecord(
                id=str(uuid.uuid4()),
                name="Super admin",
                system=True,
                permissions=keys,
            ),
        )
    elif role.permissions != keys:
        repository.save_role(RoleRecord(id=role.id, name=role.name, system=True, permissions=keys))
    _ensure_starter_roles(repository, keys)
    if clients is not None:
        _rename_legacy_client_email(repository)
        _ensure_building_owners_use_client_role(repository, clients)
        _ensure_demo_client_and_users(repository, clients)


def upsert_platform_accounts(
    repository: AccessRepository,
    clients: ClientRepository,
    *,
    super_admin_email: str,
    super_admin_password: str,
    demo_admin_email: str = DEMO_CLIENT_EMAIL,
    demo_admin_password: str,
    demo_client_name: str = DEMO_CLIENT_NAME,
    demo_admin_name: str = "Cliente demo",
) -> None:
    """Create or update platform accounts in MySQL. Credentials come from the caller, not source."""
    role = repository.get_system_role()
    if role is None:
        raise RuntimeError("System role is missing. Run bootstrap_access first.")
    owner_role = next(
        (item for item in repository.list_roles() if item.name.casefold() == "client"),
        None,
    )
    if owner_role is None:
        raise RuntimeError("Client role is missing. Run bootstrap_access first.")

    super_admin = _find_system_user(repository, role.id, super_admin_email)
    password_hash = hash_password(super_admin_password)
    if super_admin is None:
        repository.add_user(
            UserRecord(
                id=str(uuid.uuid4()),
                full_name="Super admin",
                email=super_admin_email,
                password_hash=password_hash,
                role_id=role.id,
                client_id=None,
            ),
        )
    else:
        repository.save_user(
            UserRecord(
                id=super_admin.id,
                full_name=super_admin.full_name or "Super admin",
                email=super_admin_email,
                password_hash=password_hash,
                role_id=role.id,
                client_id=None,
            ),
        )

    today = date.today()
    starts = today.isoformat()
    ends = (today + timedelta(days=365)).isoformat()
    client = clients.get_client_by_name(demo_client_name)
    demo_user = repository.get_user_by_email(demo_admin_email)
    if client is not None and demo_user is None:
        demo_user = repository.get_user(client.admin_user_id)
    demo_hash = hash_password(demo_admin_password)

    if client is None:
        client_id = str(uuid.uuid4())
        user_id = demo_user.id if demo_user is not None else str(uuid.uuid4())
        if demo_user is None:
            repository.add_user(
                UserRecord(
                    id=user_id,
                    full_name=demo_admin_name,
                    email=demo_admin_email,
                    password_hash=demo_hash,
                    role_id=owner_role.id,
                    client_id=client_id,
                ),
            )
        else:
            repository.save_user(
                UserRecord(
                    id=user_id,
                    full_name=demo_admin_name,
                    email=demo_admin_email,
                    password_hash=demo_hash,
                    role_id=owner_role.id,
                    client_id=client_id,
                ),
            )
        clients.add_client(
            ClientRecord(
                id=client_id,
                name=demo_client_name,
                admin_user_id=user_id,
                license_starts_at=starts,
                license_ends_at=ends,
            ),
        )
        _ensure_demo_building_users(repository, client_id, demo_hash)
        return

    user_id = demo_user.id if demo_user is not None else str(uuid.uuid4())
    if demo_user is None:
        repository.add_user(
            UserRecord(
                id=user_id,
                full_name=demo_admin_name,
                email=demo_admin_email,
                password_hash=demo_hash,
                role_id=owner_role.id,
                client_id=client.id,
            ),
        )
    else:
        repository.save_user(
            UserRecord(
                id=user_id,
                full_name=demo_admin_name,
                email=demo_admin_email,
                password_hash=demo_hash,
                role_id=owner_role.id,
                client_id=client.id,
            ),
        )
    clients.save_client(
        ClientRecord(
            id=client.id,
            name=client.name,
            admin_user_id=user_id,
            license_starts_at=client.license_starts_at or starts,
            license_ends_at=client.license_ends_at or ends,
        ),
    )
    _ensure_demo_building_users(repository, client.id, demo_hash)


def _migrate_resident_role_to_caretaker(repository: AccessRepository) -> None:
    """One-time: rename legacy-only resident → caretaker when caretaker is missing.

    After caretaker exists, resident is a separate starter role (Residente).
    """
    roles = {role.name.casefold(): role for role in repository.list_roles()}
    if "caretaker" in roles:
        return
    legacy = roles.get("resident")
    if legacy is None or legacy.system:
        return
    repository.save_role(
        RoleRecord(
            id=legacy.id,
            name="caretaker",
            system=False,
            permissions=legacy.permissions or STARTER_ROLES["caretaker"],
        ),
    )
    # Point the demo caretaker email at the renamed role when still on the old address.
    legacy_demo = repository.get_user_by_email("residente@demo.tucomite.local")
    if legacy_demo is not None and repository.get_user_by_email("mayordomo@demo.tucomite.local") is None:
        repository.save_user(
            UserRecord(
                id=legacy_demo.id,
                full_name="Mayordomo demo",
                email="mayordomo@demo.tucomite.local",
                password_hash=legacy_demo.password_hash,
                role_id=legacy.id,
                client_id=legacy_demo.client_id,
                period_id=legacy_demo.period_id,
            ),
        )


def _ensure_demo_client_and_users(
    repository: AccessRepository,
    clients: ClientRepository,
) -> None:
    """Create the demo building when missing and refresh shared demo logins."""
    owner_role = next(
        (item for item in repository.list_roles() if item.name.casefold() == "client"),
        None,
    )
    if owner_role is None:
        return

    demo_hash = hash_password(DEMO_BUILDING_PASSWORD)
    demo_client = clients.get_client_by_name(DEMO_CLIENT_NAME)
    today = date.today()
    starts = today.isoformat()
    ends = (today + timedelta(days=365)).isoformat()

    if demo_client is None:
        client_id = str(uuid.uuid4())
        demo_user = repository.get_user_by_email(DEMO_CLIENT_EMAIL)
        if demo_user is None:
            demo_user = repository.get_user_by_email(LEGACY_DEMO_CLIENT_EMAIL)
        user_id = demo_user.id if demo_user is not None else str(uuid.uuid4())
        if demo_user is None:
            repository.add_user(
                UserRecord(
                    id=user_id,
                    full_name="Cliente demo",
                    email=DEMO_CLIENT_EMAIL,
                    password_hash=demo_hash,
                    role_id=owner_role.id,
                    client_id=client_id,
                ),
            )
        else:
            repository.save_user(
                UserRecord(
                    id=user_id,
                    full_name=demo_user.full_name or "Cliente demo",
                    email=DEMO_CLIENT_EMAIL,
                    password_hash=demo_hash,
                    role_id=owner_role.id,
                    client_id=client_id,
                ),
            )
        clients.add_client(
            ClientRecord(
                id=client_id,
                name=DEMO_CLIENT_NAME,
                admin_user_id=user_id,
                license_starts_at=starts,
                license_ends_at=ends,
            ),
        )
        _ensure_demo_building_users(repository, client_id, demo_hash)
        return

    _ensure_demo_building_users(repository, demo_client.id, demo_hash)


def _ensure_demo_building_users(
    repository: AccessRepository,
    client_id: str,
    password_hash: str,
) -> None:
    """Ensure demo users for administrator, committee, caretaker, resident, and legal."""
    by_name = {role.name.casefold(): role for role in repository.list_roles()}
    demo_apartments = {
        "residente@demo.tucomite.local": "101",
        "residente1@tucomite.cl": "102",
        "residente2@tucomite.cl": "201",
        "residente3@tucomite.cl": "301",
    }
    seeds = (
        ("administrator", "Administrador demo", "administrador@demo.tucomite.local"),
        ("committee", "Comité demo", "comite@demo.tucomite.local"),
        ("committee", "Comité demo 2", "comite2@demo.tucomite.local"),
        ("committee", "Comité demo 3", "comite3@demo.tucomite.local"),
        ("caretaker", "Mayordomo demo", "mayordomo@demo.tucomite.local"),
        ("resident", "Residente demo", "residente@demo.tucomite.local"),
        ("resident", "Residente 1", "residente1@tucomite.cl"),
        ("resident", "Residente 2", "residente2@tucomite.cl"),
        ("resident", "Residente 3", "residente3@tucomite.cl"),
        ("legal", "Legal demo", "legal@demo.tucomite.local"),
        ("legal", "Legal", "legal@tucomite.cl"),
    )
    # Platform legal counsel is not tied to one building.
    platform_legal_emails = frozenset({"legal@tucomite.cl", "legal@demo.tucomite.local"})
    for role_name, full_name, email in seeds:
        role = by_name.get(role_name)
        if role is None:
            continue
        apartment = demo_apartments.get(email)
        target_client_id = None if email in platform_legal_emails else client_id
        existing = repository.get_user_by_email(email)
        if existing is not None:
            # Keep demo seed accounts on this building, role, and shared demo password.
            if (
                existing.client_id == target_client_id
                and existing.role_id == role.id
                and existing.password_hash == password_hash
                and (existing.full_name or "") == full_name
                and (existing.apartment_number or None) == apartment
            ):
                continue
            repository.save_user(
                UserRecord(
                    id=existing.id,
                    full_name=full_name,
                    email=email,
                    password_hash=password_hash,
                    role_id=role.id,
                    client_id=target_client_id,
                    apartment_number=apartment if apartment is not None else existing.apartment_number,
                ),
            )
            continue
        repository.add_user(
            UserRecord(
                id=str(uuid.uuid4()),
                full_name=full_name,
                email=email,
                password_hash=password_hash,
                role_id=role.id,
                client_id=target_client_id,
                apartment_number=apartment,
            ),
        )


def _rename_legacy_client_email(repository: AccessRepository) -> None:
    """Move the building owner from admin@ to client@ when the new address is free."""
    current = repository.get_user_by_email(DEMO_CLIENT_EMAIL)
    if current is not None:
        return
    legacy = repository.get_user_by_email(LEGACY_DEMO_CLIENT_EMAIL)
    if legacy is None:
        return
    repository.save_user(
        UserRecord(
            id=legacy.id,
            full_name=legacy.full_name,
            email=DEMO_CLIENT_EMAIL,
            password_hash=legacy.password_hash,
            role_id=legacy.role_id,
            client_id=legacy.client_id,
            period_id=legacy.period_id,
        ),
    )


def _ensure_building_owners_use_client_role(
    repository: AccessRepository,
    clients: ClientRepository,
) -> None:
    """Keep each building admin on client (residential) or owner (multifamily)."""
    roles_by_name = {item.name.casefold(): item for item in repository.list_roles()}
    client_role = roles_by_name.get("client")
    multifamily_owner_role = roles_by_name.get("owner")
    if client_role is None:
        return
    for client in clients.list_clients():
        user = repository.get_user(client.admin_user_id)
        if user is None:
            continue
        type_key = (client.client_type or client.client_type_id or "residential").casefold()
        target_role = (
            multifamily_owner_role
            if type_key == "multifamily" and multifamily_owner_role is not None
            else client_role
        )
        if user.role_id == target_role.id:
            continue
        repository.save_user(
            UserRecord(
                id=user.id,
                full_name=user.full_name,
                email=user.email,
                password_hash=user.password_hash,
                role_id=target_role.id,
                client_id=user.client_id or client.id,
            ),
        )


def _migrate_legacy_management_permissions(repository: AccessRepository) -> None:
    """Rewrite legacy support.* / gestion.* grants to management.* before catalog sync."""

    def rewrite(permission: str) -> str:
        if permission.startswith("support."):
            return "management." + permission[len("support.") :]
        if permission.startswith("gestion."):
            return "management." + permission[len("gestion.") :]
        return permission

    for role in repository.list_roles():
        rewritten = frozenset(rewrite(permission) for permission in role.permissions)
        if rewritten == role.permissions:
            continue
        repository.save_role(
            RoleRecord(id=role.id, name=role.name, system=role.system, permissions=rewritten),
        )


def _ensure_starter_roles(repository: AccessRepository, keys: frozenset[str]) -> None:
    """Add or refresh each building group so catalog actions stay available."""
    by_name = {role.name.casefold(): role for role in repository.list_roles()}
    for name, permissions in STARTER_ROLES.items():
        allowed = frozenset(permission for permission in permissions if permission in keys)
        if not allowed:
            continue
        current = by_name.get(name.casefold())
        if current is None:
            repository.add_role(
                RoleRecord(id=str(uuid.uuid4()), name=name, system=False, permissions=allowed),
            )
            continue
        if current.system or current.permissions == allowed:
            continue
        repository.save_role(
            RoleRecord(id=current.id, name=current.name, system=False, permissions=allowed),
        )


def _find_system_user(repository: AccessRepository, role_id: str, email: str) -> UserRecord | None:
    user = repository.get_user_by_email(email)
    if user is not None:
        return user
    for candidate in repository.list_users():
        if candidate.role_id == role_id and candidate.client_id is None:
            return candidate
    return None
