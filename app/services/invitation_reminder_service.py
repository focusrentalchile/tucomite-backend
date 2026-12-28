"""Remind people whose building invitation is still unaccepted."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.email_templates import TEMPLATE_INVITATION_REMINDER
from app.models.invitation_reminders import InvitationReminderModel
from app.models.invitations import InvitationModel
from app.repositories.email_template_repository import SqlEmailTemplateRepository
from app.repositories.platform_settings_repository import SqlPlatformSettingsRepository
from app.services.email_logo import email_logo_url
from app.services.email_service import SmtpDeliveryConfig
from app.services.email_template_service import EmailTemplateService
from app.services.platform_settings_service import PlatformSettingsService

logger = logging.getLogger(__name__)

FIRST_REMINDER_AFTER = timedelta(days=2)
NEXT_REMINDER_AFTER = timedelta(days=7)
MAX_REMINDERS = 3


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def reminder_due(
    *,
    sent_at: datetime | None,
    reminder_times: list[datetime],
    now: datetime,
) -> bool:
    """True when a pending invite should receive the next reminder."""
    start = _aware(sent_at)
    if start is None:
        return False
    if len(reminder_times) >= MAX_REMINDERS:
        return False
    if not reminder_times:
        return now - start >= FIRST_REMINDER_AFTER
    last = max(_aware(item) or now for item in reminder_times)
    return now - last >= NEXT_REMINDER_AFTER


class InvitationReminderService:
    """Sends professional reminder emails for invitations that were never accepted."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def send_due_reminders(self, now: datetime | None = None) -> int:
        """Email pending invitations that are due. Returns reminders sent."""
        current = now or datetime.now(timezone.utc)
        invites = self._session.scalars(
            select(InvitationModel).where(
                InvitationModel.registered_at.is_(None),
                InvitationModel.sent_at.is_not(None),
            ),
        ).all()
        if not invites:
            return 0
        try:
            platform = PlatformSettingsService(SqlPlatformSettingsRepository(self._session)).get_settings()
            smtp = SmtpDeliveryConfig(
                host=platform.smtp_host,
                port=platform.smtp_port,
                user=platform.smtp_user,
                password=platform.smtp_password,
                from_address=platform.smtp_from,
                use_tls=platform.smtp_use_tls,
            )
            site_url = (platform.public_site_url or "https://tucomite.cl").rstrip("/")
            mailer = EmailTemplateService(SqlEmailTemplateRepository(self._session))
        except Exception:
            logger.exception("Invitation reminders could not load mail settings")
            return 0

        sent = 0
        for invite in invites:
            times = [
                row.sent_at
                for row in self._session.scalars(
                    select(InvitationReminderModel).where(
                        InvitationReminderModel.invitation_id == invite.id,
                    ),
                ).all()
            ]
            if not reminder_due(sent_at=invite.sent_at, reminder_times=times, now=current):
                continue
            if not (invite.token or "").strip() or not (invite.email or "").strip():
                continue
            invite_url = f"{site_url}/register?token={invite.token}"
            try:
                ok = mailer.send_by_key(
                    template_key=TEMPLATE_INVITATION_REMINDER,
                    to_email=invite.email,
                    name=invite.name,
                    building_name=invite.building_name or "tu edificio",
                    invite_url=invite_url,
                    site_url=site_url,
                    logo_url=email_logo_url(
                        site_url,
                        multifamily=(invite.client_type_id or "").casefold() == "multifamily",
                    ),
                    smtp=smtp,
                    raise_on_error=True,
                )
            except Exception:
                logger.exception("Invitation reminder failed for %s", invite.email)
                continue
            if not ok:
                continue
            stamp = current.replace(tzinfo=None)
            self._session.add(
                InvitationReminderModel(
                    id=str(uuid.uuid4()),
                    invitation_id=invite.id,
                    client_id=invite.client_id,
                    email=invite.email,
                    sent_at=stamp,
                ),
            )
            sent += 1
        if sent:
            self._session.commit()
        return sent


def run_invitation_reminders() -> None:
    """Scheduled entry point."""
    from app.core.database import SessionLocal

    session = SessionLocal()
    try:
        InvitationReminderService(session).send_due_reminders()
    except Exception:
        session.rollback()
        logger.exception("Invitation reminder job failed")
    finally:
        session.close()
