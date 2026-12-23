"""Use cases for roles and users."""

import uuid

from app.core.access_catalog import AccessCatalog
from app.domain.access import (
    BuildingRoleOccupied,
    DuplicateEmail,
    DuplicateRoleName,
    ProtectedRole,
    ProtectedUser,
    RoleInUse,
    RoleNotFound,
    RoleRecord,
    SINGLETON_BUILDING_ROLES,
    UnknownPermission,
    UnknownRole,
    UserNotFound,
    UserRecord,
    permission_key,
)
from app.repositories.access_repository import AccessRepository
from app.services.access_bootstrap import (
    BUILDING_GRANTABLE_PERMISSIONS,
    HIDDEN_ROLES,
    NON_ASSIGNABLE_ROLES,
)
from app.utils.passwords import hash_password
from app.utils.rut import InvalidRut, normalize_rut


class PermissionPolicy:
    """Decides whether a set of permission keys allows one action."""

    def allows(self, permissions: frozenset[str], module_key: str, functionality_key: str) -> bool:
        """Return True when the key is present."""
        return permission_key(module_key, functionality_key) in permissions


class RoleService:
    """Creates roles and grants or removes a single permission immediately."""

    def __init__(self, repository: AccessRepository, catalog: AccessCatalog) -> None:
        self._repository = repository
        self._catalog = catalog

    def list_catalog(self) -> list:
        """Return the modules stored for the permission matrix."""
        return self._repository.list_modules()

    def list_roles(self, client_id: str | None = None) -> list[RoleRecord]:
        """Platform roles (starters included) plus the role types of ``client_id``."""
        hidden = {name.casefold() for name in HIDDEN_ROLES}
        return [
            role
            for role in self._repository.list_roles()
            if not role.system
            and role.name.casefold() not in hidden
            and (role.client_id is None or (client_id is not None and role.client_id == client_id))
        ]

    def list_building_roles(self, client_id: str) -> list[RoleRecord]:
        """Role types one building created for itself."""
        return [role for role in self._repository.list_roles() if role.client_id == client_id]

    def create_building_role(self, client_id: str, name: str, permissions: list[str]) -> RoleRecord:
        """Create a role type for one building with grantable permissions only."""
        cleaned = self._building_role_name(client_id, name)
        role = RoleRecord(
            id=str(uuid.uuid4()),
            name=cleaned,
            system=False,
            permissions=self._grantable(permissions),
            client_id=client_id,
        )
        self._repository.add_role(role)
        return role

    def update_building_role(
        self,
        client_id: str,
        role_id: str,
        name: str,
        permissions: list[str],
    ) -> RoleRecord:
        """Rename a building role type and replace its permissions."""
        current = self._building_role(client_id, role_id)
        cleaned = self._building_role_name(client_id, name, skip_id=role_id)
        updated = RoleRecord(
            id=current.id,
            name=cleaned,
            system=False,
            permissions=self._grantable(permissions),
            client_id=client_id,
        )
        self._repository.save_role(updated)
        return updated

    def delete_building_role(self, client_id: str, role_id: str) -> None:
        """Delete a building role type that nobody holds."""
        self._building_role(client_id, role_id)
        if self._repository.count_users_with_role(role_id):
            raise RoleInUse(role_id)
        self._repository.delete_role(role_id)

    def _building_role(self, client_id: str, role_id: str) -> RoleRecord:
        role = self._repository.get_role(role_id)
        if role is None or role.client_id != client_id:
            raise RoleNotFound(role_id)
        return role

    def _building_role_name(self, client_id: str, name: str, skip_id: str | None = None) -> str:
        cleaned = " ".join((name or "").split())[:80]
        if not cleaned:
            raise DuplicateRoleName(cleaned)
        key = cleaned.casefold()
        for role in self._repository.list_roles():
            if role.id == skip_id or role.name.casefold() != key:
                continue
            # Platform role names stay reserved so session role keys never collide.
            if role.client_id is None or role.client_id == client_id:
                raise DuplicateRoleName(cleaned)
        return cleaned

    @staticmethod
    def _grantable(permissions: list[str]) -> frozenset[str]:
        requested = {(item or "").strip() for item in permissions or []}
        unknown = requested - BUILDING_GRANTABLE_PERMISSIONS - {""}
        if unknown:
            raise UnknownPermission(sorted(unknown)[0])
        return frozenset(requested & BUILDING_GRANTABLE_PERMISSIONS)

    def create_role(self, name: str) -> RoleRecord:
        """Create a role with no permissions yet."""
        cleaned = name.strip()
        if any(role.name.casefold() == cleaned.casefold() for role in self._repository.list_roles()):
            raise DuplicateRoleName(cleaned)
        role = RoleRecord(id=str(uuid.uuid4()), name=cleaned, system=False, permissions=frozenset())
        self._repository.add_role(role)
        return role

    def set_permission(
        self,
        role_id: str,
        module_key: str,
        functionality_key: str,
        granted: bool,
    ) -> RoleRecord:
        """Add or remove one permission. The system role stays fully granted."""
        role = self._repository.get_role(role_id)
        if role is None:
            raise RoleNotFound(role_id)
        if role.system:
            raise ProtectedRole(role_id)
        if not self._catalog.has(module_key, functionality_key):
            raise UnknownPermission(permission_key(module_key, functionality_key))
        permissions = set(role.permissions)
        key = permission_key(module_key, functionality_key)
        if granted:
            permissions.add(key)
        else:
            permissions.discard(key)
        updated = RoleRecord(
            id=role.id,
            name=role.name,
            system=False,
            permissions=frozenset(permissions),
            client_id=role.client_id,
        )
        self._repository.save_role(updated)
        return updated

    def delete_role(self, role_id: str) -> None:
        """Remove a building role and every user assigned to it. System role stays."""
        role = self._repository.get_role(role_id)
        if role is None:
            raise RoleNotFound(role_id)
        if role.system:
            raise ProtectedRole(role_id)
        self._repository.delete_users_with_role(role_id)
        self._repository.delete_role(role_id)


class UserService:
    """Creates people and assigns them a role."""

    def __init__(self, repository: AccessRepository) -> None:
        self._repository = repository

    def list_users(self) -> list[UserRecord]:
        """Return every user."""
        return self._repository.list_users()

    def create_user(
        self,
        full_name: str,
        email: str,
        password: str,
        role_id: str | None = None,
        client_id: str | None = None,
        period_id: str | None = None,
        floor_number: str | None = None,
        apartment_number: str | None = None,
        *,
        rut: str = "",
        must_change_password: bool = True,
    ) -> UserRecord:
        """Create a user when the email is free in the building (or platform-wide)."""
        normalized = email.strip().lower()
        cleaned_rut = ""
        if (rut or "").strip():
            try:
                cleaned_rut = normalize_rut(rut)
            except InvalidRut as error:
                raise ValueError(str(error)) from error
        if client_id:
            if self._repository.get_user_by_email_in_client(normalized, client_id) is not None:
                raise DuplicateEmail(normalized)
        elif self._repository.get_user_by_email(normalized) is not None:
            raise DuplicateEmail(normalized)
        assigned_role_id = role_id or self._default_role_id()
        role = self._repository.get_role(assigned_role_id)
        if role is None:
            raise UnknownRole(assigned_role_id)
        if role.system or role.name.casefold() in {name.casefold() for name in NON_ASSIGNABLE_ROLES}:
            raise UnknownRole(assigned_role_id)
        role_name = role.name.casefold()
        if role_name in SINGLETON_BUILDING_ROLES and client_id:
            roles = {item.id: item for item in self._repository.list_roles()}
            for existing in self._repository.list_users():
                if existing.client_id != client_id:
                    continue
                existing_role = roles.get(existing.role_id)
                if existing_role is not None and existing_role.name.casefold() == role_name:
                    raise BuildingRoleOccupied(role_name)
        cleaned_floor = (floor_number or "").strip() or None
        cleaned_apartment = (apartment_number or "").strip() or None
        # Floor/apartment stay optional on direct create; public register still asks residents.
        user = UserRecord(
            id=str(uuid.uuid4()),
            full_name=full_name.strip(),
            email=normalized,
            password_hash=hash_password(password),
            role_id=assigned_role_id,
            client_id=client_id,
            period_id=period_id,
            floor_number=cleaned_floor,
            apartment_number=cleaned_apartment,
            must_change_password=must_change_password,
            rut=cleaned_rut,
        )
        self._repository.add_user(user)
        return user

    def update_user(
        self,
        user_id: str,
        full_name: str,
        email: str,
        password: str | None = None,
        role_id: str | None = None,
        floor_number: str | None = None,
        apartment_number: str | None = None,
        *,
        rut: str = "",
        protected_user_ids: frozenset[str] | None = None,
    ) -> UserRecord:
        """Update name, email, optional password, optional role, and unit location."""
        current = self._repository.get_user(user_id)
        if current is None:
            raise UserNotFound()
        if self._is_protected(current, protected_user_ids):
            raise ProtectedUser()
        normalized = email.strip().lower()
        if current.client_id:
            other = self._repository.get_user_by_email_in_client(normalized, current.client_id)
        else:
            other = self._repository.get_user_by_email(normalized)
        if other is not None and other.id != user_id:
            raise DuplicateEmail(normalized)
        assigned_role_id = current.role_id
        role = None
        if role_id is not None:
            role = self._repository.get_role(role_id)
            if (
                role is None
                or role.system
                or role.name.casefold() in {name.casefold() for name in NON_ASSIGNABLE_ROLES}
            ):
                raise UnknownRole(role_id)
            assigned_role_id = role_id
        else:
            role = self._repository.get_role(assigned_role_id)
        cleaned_floor = (
            (floor_number.strip() if isinstance(floor_number, str) else None)
            if floor_number is not None
            else current.floor_number
        )
        cleaned_apartment = (
            (apartment_number.strip() if isinstance(apartment_number, str) else None)
            if apartment_number is not None
            else current.apartment_number
        )
        cleaned_floor = cleaned_floor or None
        cleaned_apartment = cleaned_apartment or None
        try:
            cleaned_rut = normalize_rut(rut) if rut.strip() else (current.rut or "")
        except InvalidRut as error:
            raise ValueError(str(error)) from error
        updated = UserRecord(
            id=current.id,
            full_name=full_name.strip(),
            email=normalized,
            password_hash=hash_password(password) if password else current.password_hash,
            role_id=assigned_role_id,
            client_id=current.client_id,
            period_id=current.period_id,
            floor_number=cleaned_floor,
            apartment_number=cleaned_apartment,
            account_closed_at=current.account_closed_at,
            must_change_password=True if password else current.must_change_password,
            activation_token=current.activation_token,
            password_reset_token=current.password_reset_token,
            password_reset_expires_at=current.password_reset_expires_at,
            avatar_url=current.avatar_url,
            rut=cleaned_rut,
        )
        self._repository.save_user(updated)
        return updated

    def delete_user(
        self,
        user_id: str,
        *,
        protected_user_ids: frozenset[str] | None = None,
    ) -> None:
        """Delete a user that is not protected (system or building admin)."""
        current = self._repository.get_user(user_id)
        if current is None:
            raise UserNotFound()
        if self._is_protected(current, protected_user_ids):
            raise ProtectedUser()
        self._repository.delete_user(user_id)

    def _is_protected(
        self,
        user: UserRecord,
        protected_user_ids: frozenset[str] | None,
    ) -> bool:
        role = self._repository.get_role(user.role_id)
        if role is not None and role.system:
            return True
        if protected_user_ids and user.id in protected_user_ids:
            return True
        return False

    def _default_role_id(self) -> str:
        roles = self._repository.list_roles()
        preferred = next((role for role in roles if role.name.casefold() == "caretaker"), None)
        if preferred is None:
            preferred = next((role for role in roles if role.name.casefold() == "resident"), None)
        if preferred is None:
            preferred = next((role for role in roles if not role.system), None)
        if preferred is not None:
            return preferred.id
        if roles:
            return roles[0].id
        raise UnknownRole("")
