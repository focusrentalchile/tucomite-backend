"""Map legacy multifamily building admins from residential `client` to `owner`."""

from __future__ import annotations

from dataclasses import replace

from app.domain.access import RoleRecord, UserRecord
from app.repositories.access_repository import AccessRepository

OWNER_FALLBACK_PERMISSIONS: frozenset[str] = frozenset(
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
)


def is_multifamily_client(client) -> bool:
    """True when the building type is multifamily."""
    if client is None:
        return False
    type_key = getattr(client, "client_type", None) or getattr(client, "client_type_id", None) or ""
    return str(type_key).casefold() == "multifamily"


def resolve_session_role(
    access: AccessRepository,
    role: RoleRecord,
    *,
    client,
) -> tuple[str, frozenset[str]]:
    """
    Return (role_key, permissions) for session payloads.

    Legacy multifamily admins may still hold the residential `client` role; expose them
    as `owner` with owner permissions so Inicio/Aprobaciones works before DB migration.
    """
    if role.system:
        return "super_admin", role.permissions
    if role.name.casefold() == "owner" or (
        role.name.casefold() == "client" and is_multifamily_client(client)
    ):
        owner_role = next(
            (item for item in access.list_roles() if item.name.casefold() == "owner"),
            None,
        )
        base = owner_role.permissions if owner_role is not None else frozenset()
        # Keep product permissions even when the DB owner role is stale.
        return "owner", frozenset(base | OWNER_FALLBACK_PERMISSIONS)
    return role.name, role.permissions


def migrate_user_to_multifamily_owner(
    access: AccessRepository,
    user: UserRecord,
    role: RoleRecord,
    *,
    client,
) -> tuple[UserRecord, RoleRecord]:
    """Persist owner role_id when a multifamily admin is still on `client`."""
    if role.system or role.name.casefold() != "client" or not is_multifamily_client(client):
        return user, role
    owner_role = next(
        (item for item in access.list_roles() if item.name.casefold() == "owner"),
        None,
    )
    if owner_role is None or user.role_id == owner_role.id:
        return user, role
    updated = replace(user, role_id=owner_role.id)
    access.save_user(updated)
    return updated, owner_role
