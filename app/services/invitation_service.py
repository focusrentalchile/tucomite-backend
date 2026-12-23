"""Create, list, resend, track, and accept invitations."""

from __future__ import annotations

import logging
import secrets
import uuid
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.access_catalog import access_catalog
from app.core.config import settings
from app.domain.access import DuplicateEmail
from app.domain.email_templates import (
    ROLE_TO_TEMPLATE,
    TEMPLATE_BUILDING_MEMBER_INVITE,
    TEMPLATE_PLATFORM_INVITE,
    TEMPLATE_PLATFORM_INVITE_MULTIFAMILY,
)
from app.domain.invitations import (
    KIND_BUILDING,
    KIND_PLATFORM,
    InvitationAlreadyUsed,
    InvitationEmailFailed,
    InvitationForbidden,
    InvitationNotFound,
    InvitationRecord,
)
from app.repositories.access_repository import AccessRepository, SqlAccessRepository
from app.repositories.client_repository import SqlClientRepository
from app.repositories.invitation_repository import InvitationRepository, SqlInvitationRepository
from app.repositories.email_template_repository import SqlEmailTemplateRepository
from app.repositories.platform_settings_repository import SqlPlatformSettingsRepository
from app.services.access_bootstrap import _ensure_starter_roles
from app.services.client_service import ClientService, DuplicateClientName
from app.services.email_service import EmailNotConfigured, EmailSendError, SmtpDeliveryConfig
from app.services.email_template_service import EmailTemplateService
from app.services.onboarding_email import InviteEmailResult
from app.services.platform_settings_service import PlatformSettingsService

logger = logging.getLogger(__name__)

ASSIGNABLE_INVITE_ROLES = frozenset(
    {"administrator", "committee", "caretaker", "resident", "admin_assistant"},
)
# Multifamily owner may only invite Property Manager for now.
MULTIFAMILY_ASSIGNABLE_INVITE_ROLES = frozenset({"property_manager"})

# 1x1 transparent GIF
_TRACKING_PIXEL = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00!\xf9\x04\x01\x00\x00\x00\x00"
    b",\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)


def tracking_pixel_bytes() -> bytes:
    """Return a tiny GIF used as the email open tracker."""
    return _TRACKING_PIXEL


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")


def _api_base() -> str:
    return (getattr(settings, "api_public_url", None) or "https://api.tucomite.cl").rstrip("/")


class InvitationService:
    """Invitation use cases for super admin, building owners, and public accept."""

    def __init__(
        self,
        repository: InvitationRepository,
        access: AccessRepository,
        db: Session,
    ) -> None:
        self._repository = repository
        self._access = access
        self._db = db

    def list_for_actor(self, *, is_super_admin: bool, client_id: str | None) -> list[InvitationRecord]:
        if is_super_admin:
            return [item for item in self._repository.list_all() if item.kind == KIND_PLATFORM]
        if not client_id:
            return []
        # Building owners only see invites they send for their building — never
        # platform invites from the super admin (even after those are accepted).
        return [
            item
            for item in self._repository.list_for_client(client_id)
            if item.kind == KIND_BUILDING
        ]

    def create_platform(
        self,
        *,
        name: str,
        email: str,
        invited_by_user_id: str,
        client_type_id: str = "residential",
    ) -> tuple[InvitationRecord, InviteEmailResult]:
        cleaned_name = name.strip()
        cleaned_email = email.strip().lower()
        cleaned_type = (client_type_id or "residential").strip() or "residential"
        if cleaned_type not in {"residential", "multifamily"}:
            raise ValueError("Client type must be residential or multifamily.")
        if not cleaned_name or "@" not in cleaned_email:
            raise ValueError("Name and a valid email are required.")
        self._release_platform_email(cleaned_email)
        existing = self._repository.get_by_email(cleaned_email)
        if existing and not existing.registered_at:
            raise ValueError("An open invitation already exists for this email.")
        if existing and existing.registered_at:
            # Finished invite for a building that was later deleted — start clean.
            self._repository.delete(existing.id)
        record = InvitationRecord(
            id=str(uuid.uuid4()),
            kind=KIND_PLATFORM,
            name=cleaned_name,
            email=cleaned_email,
            building_name="",
            # Multifamily platform invites create the Owner account on accept.
            role_key="owner" if cleaned_type == "multifamily" else "client",
            client_id=None,
            invited_by_user_id=invited_by_user_id,
            token=secrets.token_urlsafe(32),
            sent_at=None,
            opened_at=None,
            registered_at=None,
            created_at=_now_iso(),
            client_type_id=cleaned_type,
        )
        self._repository.add(record)
        result = self._send(record)
        if not result.sent:
            self._repository.delete(record.id)
            raise InvitationEmailFailed(result.error or "No se pudo enviar el correo.")
        record = replace(record, sent_at=_now_iso())
        self._repository.save(record)
        return record, result

    def create_building(
        self,
        *,
        name: str,
        email: str,
        role_key: str,
        client_id: str,
        invited_by_user_id: str,
    ) -> tuple[InvitationRecord, InviteEmailResult]:
        cleaned_name = name.strip()
        cleaned_email = email.strip().lower()
        cleaned_role = role_key.strip().lower()
        if not cleaned_name or "@" not in cleaned_email:
            raise ValueError("Name and a valid email are required.")
        if self._access.get_user_by_email_in_client(cleaned_email, client_id) is not None:
            raise DuplicateEmail()
        client = SqlClientRepository(self._db).get_client(client_id)
        if client is None:
            raise ValueError("Building not found.")
        type_key = (client.client_type or client.client_type_id or "residential").casefold()
        allowed_roles = (
            MULTIFAMILY_ASSIGNABLE_INVITE_ROLES
            if type_key == "multifamily"
            else ASSIGNABLE_INVITE_ROLES
        )
        building_role = (
            self._building_role(client_id, cleaned_role) if type_key == "multifamily" else None
        )
        if cleaned_role not in allowed_roles and building_role is None:
            raise ValueError("Role is not allowed for invitations.")
        from app.domain.access import BuildingRoleOccupied, SINGLETON_BUILDING_ROLES

        if cleaned_role in SINGLETON_BUILDING_ROLES:
            roles = {role.id: role for role in self._access.list_roles()}
            for user in self._access.list_users():
                if user.client_id != client_id:
                    continue
                role = roles.get(user.role_id)
                if role is not None and role.name.casefold() == cleaned_role:
                    raise BuildingRoleOccupied(cleaned_role)
            for invite in self._repository.list_for_client(client_id):
                if invite.registered_at:
                    continue
                if (invite.role_key or "").casefold() == cleaned_role:
                    raise BuildingRoleOccupied(cleaned_role)
        for invite in self._repository.list_for_client(client_id):
            if invite.registered_at:
                continue
            if invite.email.casefold() == cleaned_email:
                raise ValueError("An open invitation already exists for this email.")
        record = InvitationRecord(
            id=str(uuid.uuid4()),
            kind=KIND_BUILDING,
            name=cleaned_name,
            email=cleaned_email,
            building_name=client.name,
            role_key=building_role.name if building_role is not None else cleaned_role,
            client_id=client_id,
            invited_by_user_id=invited_by_user_id,
            token=secrets.token_urlsafe(32),
            sent_at=None,
            opened_at=None,
            registered_at=None,
            created_at=_now_iso(),
            # Carry building type so email chrome/logo match multifamily vs residential.
            client_type_id=client.client_type_id or client.client_type or None,
        )
        self._repository.add(record)
        result = self._send(record)
        if not result.sent:
            self._repository.delete(record.id)
            raise InvitationEmailFailed(result.error or "No se pudo enviar el correo.")
        record = replace(record, sent_at=_now_iso())
        self._repository.save(record)
        return record, result

    def resend(
        self,
        invitation_id: str,
        *,
        is_super_admin: bool,
        client_id: str | None,
        actor_user_id: str,
    ) -> tuple[InvitationRecord, InviteEmailResult]:
        record = self._repository.get(invitation_id)
        if record is None:
            raise InvitationNotFound()
        self._assert_can_manage(record, is_super_admin=is_super_admin, client_id=client_id)
        if record.registered_at:
            raise InvitationAlreadyUsed()
        # Rotate token so old register links stop working after resend.
        record = replace(
            record,
            token=secrets.token_urlsafe(32),
            opened_at=None,
            invited_by_user_id=actor_user_id,
        )
        self._repository.save(record)
        result = self._send(record)
        if not result.sent:
            raise InvitationEmailFailed(result.error or "No se pudo enviar el correo.")
        record = replace(record, sent_at=_now_iso())
        self._repository.save(record)
        return record, result

    def delete(
        self,
        invitation_id: str,
        *,
        is_super_admin: bool,
        client_id: str | None,
    ) -> None:
        record = self._repository.get(invitation_id)
        if record is None:
            raise InvitationNotFound()
        self._assert_can_manage(record, is_super_admin=is_super_admin, client_id=client_id)
        self._repository.delete(invitation_id)

    def mark_opened(self, token: str) -> bool:
        record = self._repository.get_by_token(token)
        if record is None or record.registered_at or record.opened_at:
            return False
        self._repository.save(replace(record, opened_at=_now_iso()))
        return True

    def get_public(self, token: str) -> InvitationRecord:
        record = self._repository.get_by_token(token)
        if record is None:
            raise InvitationNotFound()
        return record

    def accept_platform(
        self,
        token: str,
        *,
        building_name: str,
        address: str,
        password: str,
        rut: str,
        building_rut: str,
    ) -> InvitationRecord:
        record = self._require_open_token(token, KIND_PLATFORM)
        license_starts = date.today().isoformat()
        license_ends = (date.today() + timedelta(days=30)).isoformat()
        from app.repositories.client_type_repository import SqlClientTypeRepository

        clients = ClientService(
            SqlClientRepository(self._db),
            self._access,
            SqlClientTypeRepository(self._db),
        )
        try:
            client, admin = clients.create_client(
                building_name.strip(),
                record.email,
                password,
                license_starts,
                license_ends,
                address=address.strip(),
                responsible_name=record.name,
                responsible_rut=rut,
                building_rut=building_rut,
                client_type_id=record.client_type_id or "residential",
                must_change_password=False,
                require_activation=False,
            )
        except DuplicateClientName as error:
            raise ValueError("Client name already exists.") from error
        except DuplicateEmail as error:
            raise DuplicateEmail() from error
        _ensure_starter_roles(self._access, access_catalog.permission_keys())
        updated = replace(
            record,
            building_name=client.name,
            client_id=client.id,
            registered_at=_now_iso(),
        )
        self._repository.save(updated)
        logger.info("Platform invitation accepted for %s as client %s", admin.email, client.id)
        return updated

    def accept_building(
        self,
        token: str,
        *,
        password: str,
        rut: str,
        floor_number: str = "",
        apartment_number: str = "",
    ) -> InvitationRecord:
        from app.services.access_service import UserService

        record = self._require_open_token(token, KIND_BUILDING)
        if not record.client_id:
            raise ValueError("Invitation is missing a building.")
        role = self._building_role(record.client_id, record.role_key) or next(
            (
                item
                for item in self._access.list_roles()
                if item.client_id is None and item.name.casefold() == record.role_key.casefold()
            ),
            None,
        )
        if role is None:
            _ensure_starter_roles(self._access, access_catalog.permission_keys())
            role = next(
                (
                    item
                    for item in self._access.list_roles()
                    if item.name.casefold() == record.role_key.casefold()
                ),
                None,
            )
        if role is None:
            raise ValueError("Role not found.")
        users = UserService(self._access)
        try:
            users.create_user(
                full_name=record.name,
                email=record.email,
                password=password,
                role_id=role.id,
                client_id=record.client_id,
                floor_number=floor_number,
                apartment_number=apartment_number,
                rut=rut,
                must_change_password=False,
            )
        except DuplicateEmail:
            raise
        except ValueError:
            raise
        updated = replace(record, registered_at=_now_iso())
        self._repository.save(updated)
        return updated

    def _release_platform_email(self, email: str) -> None:
        """Clear orphan users for this email. Same email may exist in other buildings."""
        clients = SqlClientRepository(self._db)
        for existing in self._access.list_users():
            if existing.email.casefold() != email.casefold():
                continue
            if not existing.client_id:
                continue
            if clients.get_client(existing.client_id) is not None:
                continue
            self._access.delete_user(existing.id)

    def _require_open_token(self, token: str, kind: str) -> InvitationRecord:
        record = self._repository.get_by_token(token)
        if record is None:
            raise InvitationNotFound()
        if record.kind != kind:
            raise ValueError("Invitation type does not match this form.")
        if record.registered_at:
            raise InvitationAlreadyUsed()
        return record

    def _assert_can_manage(
        self,
        record: InvitationRecord,
        *,
        is_super_admin: bool,
        client_id: str | None,
    ) -> None:
        if is_super_admin:
            return
        if record.kind != KIND_BUILDING or not client_id or record.client_id != client_id:
            raise InvitationForbidden()

    def _building_role(self, client_id: str | None, role_key: str | None):
        """Role type the building created for itself with this name, if any."""
        key = (role_key or "").strip().casefold()
        if not client_id or not key:
            return None
        return next(
            (
                item
                for item in self._access.list_roles()
                if item.client_id == client_id and item.name.casefold() == key
            ),
            None,
        )

    def _send(self, record: InvitationRecord) -> InviteEmailResult:
        platform = PlatformSettingsService(SqlPlatformSettingsRepository(self._db)).get_settings()
        site_url = (platform.public_site_url or settings.public_site_url or "https://tucomite.cl").rstrip(
            "/"
        )
        type_key = (record.client_type_id or "").casefold()
        if not type_key and record.client_id:
            building = SqlClientRepository(self._db).get_client(record.client_id)
            if building is not None:
                type_key = (building.client_type or building.client_type_id or "").casefold()
        is_multifamily = type_key == "multifamily" or (
            record.role_key or ""
        ).casefold() in {"owner", "property_manager", "landing_team"}
        logo_url = (
            f"{site_url}/logo-email-multifamily.png"
            if is_multifamily
            else f"{site_url}/logo-email.png"
        )
        invite_url = f"{site_url}/register?token={record.token}"
        track_url = f"{_api_base()}/api/v1/invitations/track/{record.token}"
        smtp = SmtpDeliveryConfig(
            host=platform.smtp_host,
            port=platform.smtp_port,
            user=platform.smtp_user,
            password=platform.smtp_password,
            from_address=platform.smtp_from,
            use_tls=platform.smtp_use_tls,
        )
        service = EmailTemplateService(SqlEmailTemplateRepository(self._db))
        if record.kind == KIND_PLATFORM:
            template_key = (
                TEMPLATE_PLATFORM_INVITE_MULTIFAMILY
                if is_multifamily
                else TEMPLATE_PLATFORM_INVITE
            )
        else:
            template_key = ROLE_TO_TEMPLATE.get(record.role_key, "")
            if not template_key and record.client_id and self._building_role(record.client_id, record.role_key):
                template_key = TEMPLATE_BUILDING_MEMBER_INVITE
        if not template_key:
            return InviteEmailResult(sent=False, error="No hay plantilla de correo para este rol.")
        try:
            # Isolate template DB work so a missing/broken table never aborts the invite row.
            with self._db.begin_nested():
                template = service._repository.get_by_key(template_key)  # noqa: SLF001
            if template is None:
                return InviteEmailResult(sent=False, error="No hay plantilla de correo para esta invitación.")
            subject, html_body = service.render(
                template,
                name=record.name,
                building_name=record.building_name,
                invite_url=invite_url,
                site_url=site_url,
                logo_url=logo_url,
                login_email=record.email,
            )
            if track_url not in html_body:
                html_body = html_body.replace(
                    "</body>",
                    f'<img src="{track_url}" width="1" height="1" alt="" style="display:none;width:1px;height:1px;" /></body>',
                )
            from app.services.email_service import send_html_email

            send_html_email(to_email=record.email, subject=subject, html_body=html_body, smtp=smtp)
        except EmailNotConfigured as error:
            logger.warning("Invitation email skipped: %s", error)
            return InviteEmailResult(sent=False, error="SMTP no está configurado en Ajustes de plataforma.")
        except EmailSendError as error:
            logger.warning("Invitation email failed for %s: %s", record.email, error)
            return InviteEmailResult(
                sent=False,
                error=f"No se pudo enviar el correo ({error}). Revisa host/puerto SMTP.",
            )
        except Exception as error:  # noqa: BLE001
            logger.exception("Unexpected invitation email failure for %s", record.email)
            return InviteEmailResult(sent=False, error=str(error) or "Error desconocido al enviar el correo.")
        return InviteEmailResult(sent=True)


def get_invitation_service(db: Session) -> InvitationService:
    """Factory used by FastAPI dependencies."""
    return InvitationService(
        SqlInvitationRepository(db),
        SqlAccessRepository(db),
        db,
    )
