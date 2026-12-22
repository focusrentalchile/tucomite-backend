"""Use cases for platform clients and their building owner account."""

import secrets
import uuid
from dataclasses import replace
from datetime import date, timedelta

from app.domain.access import (
    ClientRecord,
    DuplicateEmail,
    UnknownRole,
    UserRecord,
)
from app.models.client_types import RESIDENTIAL_CLIENT_TYPE_ID
from app.repositories.access_repository import AccessRepository
from app.repositories.client_repository import ClientRepository
from app.repositories.client_type_repository import ClientTypeRepository
from app.utils.passwords import hash_password
from app.utils.rut import InvalidRut, normalize_rut

LICENSE_RENEWAL_DAYS = 30


class DuplicateClientName(Exception):
    """Raised when a client name is already taken."""


class ClientNotFound(Exception):
    """Raised when a client id does not exist."""


class ClientTypeNotFound(Exception):
    """Raised when a client_type_id is unknown."""


class LicenseStillActive(Exception):
    """Raised when renewing a client whose license has not ended yet."""

    def __init__(self, days_remaining: int) -> None:
        self.days_remaining = days_remaining
        super().__init__(f"License still has {days_remaining} day(s) remaining.")


class ClientService:
    """Creates, updates, and deletes clients and their owner account."""

    def __init__(
        self,
        clients: ClientRepository,
        access: AccessRepository,
        client_types: ClientTypeRepository | None = None,
    ) -> None:
        self._clients = clients
        self._access = access
        self._client_types = client_types

    def list_clients(self) -> list[ClientRecord]:
        """Return every client."""
        return self._clients.list_clients()

    def get_client(self, client_id: str) -> ClientRecord:
        """Return one client or raise."""
        client = self._clients.get_client(client_id)
        if client is None:
            raise ClientNotFound(client_id)
        return client

    def list_client_types(self) -> list:
        """Return the residential / multifamily catalog for the create form."""
        if self._client_types is None:
            return []
        return self._client_types.list_types()

    def _resolved_client_type(self, client_type_id: str | None) -> tuple[str, str]:
        type_id = (client_type_id or RESIDENTIAL_CLIENT_TYPE_ID).strip() or RESIDENTIAL_CLIENT_TYPE_ID
        if self._client_types is None:
            return type_id, type_id
        self._client_types.ensure_default_types()
        found = self._client_types.get_type(type_id)
        if found is None:
            raise ClientTypeNotFound(type_id)
        return found.client_type_id, found.client_type

    def create_client(
        self,
        name: str,
        email: str,
        password: str,
        license_starts_at: str,
        license_ends_at: str,
        address: str = "",
        responsible_name: str = "",
        *,
        responsible_rut: str = "",
        building_rut: str = "",
        client_type_id: str = RESIDENTIAL_CLIENT_TYPE_ID,
        must_change_password: bool = False,
        require_activation: bool = False,
    ) -> tuple[ClientRecord, UserRecord]:
        """Create the building owner account and starter roles. No extra users."""
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValueError("Client name is required.")
        try:
            cleaned_person_rut = normalize_rut(responsible_rut)
            cleaned_building_rut = normalize_rut(building_rut)
        except InvalidRut as error:
            raise ValueError(str(error)) from error
        starts, ends = self._validated_license(license_starts_at, license_ends_at)
        if self._clients.get_client_by_name(cleaned_name) is not None:
            raise DuplicateClientName(cleaned_name)
        resolved_type_id, resolved_type_key = self._resolved_client_type(client_type_id)

        normalized = email.strip().lower()
        self._release_email_if_orphaned(normalized)

        from app.core.access_catalog import access_catalog
        from app.services.access_bootstrap import _ensure_starter_roles

        # Roles only (committee, administrator, resident, …). Users join later by invite.
        _ensure_starter_roles(self._access, access_catalog.permission_keys())
        # Residential buildings use `client`; multifamily buildings use `owner`.
        owner_role_name = "owner" if resolved_type_key == "multifamily" else "client"
        owner_role = next(
            (
                role
                for role in self._access.list_roles()
                if role.name.casefold() == owner_role_name
            ),
            None,
        )
        if owner_role is None:
            raise UnknownRole(owner_role_name)

        client_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        password_hash = hash_password(password)
        cleaned_responsible = responsible_name.strip()
        activation_token = secrets.token_urlsafe(32) if require_activation else None
        user = UserRecord(
            id=user_id,
            full_name=cleaned_responsible or cleaned_name,
            email=normalized,
            password_hash=password_hash,
            role_id=owner_role.id,
            client_id=client_id,
            must_change_password=must_change_password,
            activation_token=activation_token,
            rut=cleaned_person_rut,
        )
        self._access.add_user(user)
        client = ClientRecord(
            id=client_id,
            name=cleaned_name,
            admin_user_id=user_id,
            address=address.strip(),
            responsible_name=cleaned_responsible,
            license_starts_at=starts,
            license_ends_at=ends,
            building_rut=cleaned_building_rut,
            client_type_id=resolved_type_id,
            client_type=resolved_type_key,
        )
        self._clients.add_client(client)
        return client, user

    def update_client(
        self,
        client_id: str,
        name: str,
        email: str,
        password: str | None,
        license_starts_at: str,
        license_ends_at: str,
        address: str = "",
        responsible_name: str = "",
        *,
        responsible_rut: str = "",
        building_rut: str = "",
        client_type_id: str | None = None,
    ) -> tuple[ClientRecord, UserRecord]:
        """Update a client name, license, and building-owner credentials."""
        client = self.get_client(client_id)
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValueError("Client name is required.")
        try:
            cleaned_person_rut = normalize_rut(responsible_rut)
            cleaned_building_rut = normalize_rut(building_rut)
        except InvalidRut as error:
            raise ValueError(str(error)) from error
        starts, ends = self._validated_license(license_starts_at, license_ends_at)
        existing = self._clients.get_client_by_name(cleaned_name)
        if existing is not None and existing.id != client_id:
            raise DuplicateClientName(cleaned_name)
        resolved_type_id, resolved_type_key = self._resolved_client_type(
            client_type_id if client_type_id is not None else client.client_type_id,
        )

        admin = self._access.get_user(client.admin_user_id)
        if admin is None:
            raise ClientNotFound(client_id)

        normalized = email.strip().lower()
        other = self._access.get_user_by_email_in_client(normalized, client_id)
        if other is not None and other.id != admin.id:
            raise DuplicateEmail(normalized)

        cleaned_responsible = responsible_name.strip()
        updated_admin = UserRecord(
            id=admin.id,
            full_name=cleaned_responsible or admin.full_name or cleaned_name,
            email=normalized,
            password_hash=hash_password(password) if password else admin.password_hash,
            role_id=admin.role_id,
            client_id=client_id,
            period_id=admin.period_id,
            floor_number=admin.floor_number,
            apartment_number=admin.apartment_number,
            account_closed_at=admin.account_closed_at,
            must_change_password=True if password else admin.must_change_password,
            activation_token=admin.activation_token,
            password_reset_token=admin.password_reset_token,
            password_reset_expires_at=admin.password_reset_expires_at,
            avatar_url=admin.avatar_url,
            rut=cleaned_person_rut,
        )
        self._access.save_user(updated_admin)
        updated = ClientRecord(
            id=client.id,
            name=cleaned_name,
            admin_user_id=admin.id,
            address=address.strip(),
            responsible_name=cleaned_responsible,
            license_starts_at=starts,
            license_ends_at=ends,
            logo_url=client.logo_url,
            building_rut=cleaned_building_rut,
            client_type_id=resolved_type_id,
            client_type=resolved_type_key,
        )
        self._clients.save_client(updated)
        return updated, updated_admin

    def renew_license(
        self,
        client_id: str,
        *,
        today: date | None = None,
        days: int = LICENSE_RENEWAL_DAYS,
    ) -> tuple[ClientRecord, UserRecord]:
        """Extend a client license by ``days`` only when the current window has ended."""
        client = self.get_client(client_id)
        admin = self._access.get_user(client.admin_user_id)
        if admin is None:
            raise ClientNotFound(client_id)
        current = today or date.today()
        ends = None
        if client.license_ends_at:
            try:
                ends = date.fromisoformat(client.license_ends_at.strip()[:10])
            except ValueError as error:
                raise ValueError("License end date must use YYYY-MM-DD.") from error
        if ends is not None and current <= ends:
            raise LicenseStillActive((ends - current).days)
        starts = current
        new_ends = current + timedelta(days=days)
        updated = ClientRecord(
            id=client.id,
            name=client.name,
            admin_user_id=client.admin_user_id,
            address=client.address,
            responsible_name=client.responsible_name,
            license_starts_at=starts.isoformat(),
            license_ends_at=new_ends.isoformat(),
            logo_url=client.logo_url,
            building_rut=client.building_rut,
            client_type_id=client.client_type_id,
            client_type=client.client_type,
        )
        self._clients.save_client(updated)
        return updated, admin

    def delete_client(self, client_id: str) -> None:
        """Delete a client and every user belonging to that client."""
        client = self.get_client(client_id)
        for user in self._access.list_users():
            if user.client_id != client_id:
                continue
            if user.period_id:
                self._access.save_user(replace(user, period_id=None))
        session = getattr(self._clients, "_session", None)
        if session is not None:
            from app.repositories.client_purge import (
                purge_client_dependencies,
                purge_foreign_key_references,
            )

            user_ids = [user.id for user in self._access.list_users() if user.client_id == client_id]
            if client.admin_user_id and client.admin_user_id not in user_ids:
                admin = self._access.get_user(client.admin_user_id)
                role = self._access.get_role(admin.role_id) if admin is not None else None
                used_elsewhere = any(
                    other.id != client_id and other.admin_user_id == client.admin_user_id
                    for other in self._clients.list_clients()
                )
                if admin is not None and (role is None or not role.system) and not used_elsewhere:
                    user_ids.append(admin.id)
            purge_foreign_key_references(session, "users", "id", user_ids)
            purge_foreign_key_references(session, "clients", "id", [client_id])
            session.flush()
            purge_client_dependencies(session, client_id)
            purge_foreign_key_references(session, "users", "id", user_ids)
            purge_foreign_key_references(session, "clients", "id", [client_id])
            session.flush()
        deleted_ids: set[str] = set()
        for user in self._access.list_users():
            if user.client_id == client_id:
                self._access.delete_user(user.id)
                deleted_ids.add(user.id)
        if client.admin_user_id and client.admin_user_id not in deleted_ids:
            admin = self._access.get_user(client.admin_user_id)
            if admin is not None:
                role = self._access.get_role(admin.role_id)
                used_elsewhere = any(
                    other.id != client_id and other.admin_user_id == admin.id
                    for other in self._clients.list_clients()
                )
                if (role is None or not role.system) and not used_elsewhere:
                    self._access.delete_user(admin.id)
        self._clients.delete_client(client_id)

    def _release_email_if_orphaned(self, email: str) -> None:
        """Remove leftover rows for this email when their building no longer exists.

        The same email may belong to different buildings; uniqueness is per client.
        """
        for existing in self._access.list_users():
            if existing.email.casefold() != email.casefold():
                continue
            if not existing.client_id:
                continue
            if self._clients.get_client(existing.client_id) is not None:
                continue
            self._access.delete_user(existing.id)

    def _validated_license(self, starts_at: str, ends_at: str) -> tuple[str, str]:
        try:
            start = date.fromisoformat(starts_at.strip()[:10])
            end = date.fromisoformat(ends_at.strip()[:10])
        except ValueError as error:
            raise ValueError("License dates must use YYYY-MM-DD.") from error
        if end < start:
            raise ValueError("License end date must be on or after the start date.")
        return start.isoformat(), end.isoformat()
