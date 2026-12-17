"""Unit tests for legacy multifamily client → owner mapping."""

from app.domain.access import ClientRecord, RoleRecord, UserRecord
from app.services.multifamily_owner import (
    is_multifamily_client,
    resolve_session_role,
)


class _FakeAccess:
    def __init__(self, roles: list[RoleRecord]) -> None:
        self._roles = roles

    def list_roles(self) -> list[RoleRecord]:
        return list(self._roles)


def test_is_multifamily_client() -> None:
    residential = ClientRecord(
        id="c1",
        name="A",
        admin_user_id="u1",
        client_type_id="residential",
        client_type="residential",
    )
    multifamily = ClientRecord(
        id="c2",
        name="B",
        admin_user_id="u2",
        client_type_id="multifamily",
        client_type="multifamily",
    )
    assert is_multifamily_client(residential) is False
    assert is_multifamily_client(multifamily) is True
    assert is_multifamily_client(None) is False


def test_resolve_session_role_maps_legacy_client_to_owner() -> None:
    client_role = RoleRecord(
        id="r-client",
        name="client",
        system=False,
        permissions=frozenset({"matters.create", "users.view"}),
    )
    owner_role = RoleRecord(
        id="r-owner",
        name="owner",
        system=False,
        permissions=frozenset(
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
            }
        ),
    )
    access = _FakeAccess([client_role, owner_role])
    multifamily = ClientRecord(
        id="c2",
        name="B",
        admin_user_id="u2",
        client_type_id="multifamily",
        client_type="multifamily",
    )
    role_key, permissions = resolve_session_role(access, client_role, client=multifamily)
    assert role_key == "owner"
    assert "approvals.view" in permissions
    assert permissions >= owner_role.permissions


def test_resolve_session_role_owner_keeps_fallback_permissions() -> None:
    owner_role = RoleRecord(
        id="r-owner",
        name="owner",
        system=False,
        permissions=frozenset({"notifications.receive"}),
    )
    access = _FakeAccess([owner_role])
    multifamily = ClientRecord(
        id="c2",
        name="B",
        admin_user_id="u2",
        client_type_id="multifamily",
        client_type="multifamily",
    )
    role_key, permissions = resolve_session_role(access, owner_role, client=multifamily)
    assert role_key == "owner"
    assert "approvals.view" in permissions
    assert "users.view" in permissions


def test_resolve_session_role_keeps_residential_client() -> None:
    client_role = RoleRecord(
        id="r-client",
        name="client",
        system=False,
        permissions=frozenset({"matters.create"}),
    )
    access = _FakeAccess([client_role])
    residential = ClientRecord(
        id="c1",
        name="A",
        admin_user_id="u1",
        client_type_id="residential",
        client_type="residential",
    )
    role_key, permissions = resolve_session_role(access, client_role, client=residential)
    assert role_key == "client"
    assert permissions == client_role.permissions
