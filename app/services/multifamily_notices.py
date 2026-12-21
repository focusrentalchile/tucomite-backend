"""Shared bell + email delivery to a multifamily building's Owner and Property Manager."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from html import escape

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.access import RoleModel, UserModel
from app.models.notifications import NotificationModel

logger = logging.getLogger(__name__)

# Legacy multifamily admins may still carry the residential `client` role.
RECIPIENT_ROLE_NAMES = frozenset({"owner", "property_manager", "client"})


def multifamily_recipients(session: Session, client_id: str) -> list[UserModel]:
    """Active Owner and Property Manager users of one building."""
    rows = session.execute(
        select(UserModel, RoleModel)
        .join(RoleModel, RoleModel.id == UserModel.role_id)
        .where(
            UserModel.client_id == client_id,
            UserModel.account_closed_at.is_(None),
        ),
    ).all()
    recipients: list[UserModel] = []
    seen: set[str] = set()
    for user, role in rows:
        if (role.name or "").casefold() not in RECIPIENT_ROLE_NAMES or user.id in seen:
            continue
        seen.add(user.id)
        recipients.append(user)
    return recipients


def add_bell_notices(
    session: Session,
    recipients: list[UserModel],
    *,
    kind: str,
    title: str,
    body: str,
) -> None:
    """Queue one unread bell notification per recipient."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for user in recipients:
        session.add(
            NotificationModel(
                id=str(uuid.uuid4()),
                user_id=user.id,
                kind=kind,
                title=title,
                body=body,
                created_at=now,
                read_at=None,
            ),
        )


def send_notice_emails(
    session: Session,
    recipients: list[UserModel],
    *,
    subject: str,
    title: str,
    body: str,
    detail: str,
    link_url: str,
    link_label: str,
) -> int:
    """Email every recipient once. Failures are logged, never raised. Returns emails sent."""
    from app.repositories.platform_settings_repository import SqlPlatformSettingsRepository
    from app.services.email_service import SmtpDeliveryConfig, send_html_email
    from app.services.platform_settings_service import PlatformSettingsService

    try:
        platform = PlatformSettingsService(SqlPlatformSettingsRepository(session)).get_settings()
        smtp = SmtpDeliveryConfig(
            host=platform.smtp_host,
            port=platform.smtp_port,
            user=platform.smtp_user,
            password=platform.smtp_password,
            from_address=platform.smtp_from,
            use_tls=platform.smtp_use_tls,
        )
    except Exception:
        logger.exception("Multifamily notice could not load mail settings")
        return 0

    sent = 0
    sent_to: set[str] = set()
    for user in recipients:
        email = (user.email or "").strip()
        if not email or email.casefold() in sent_to:
            continue
        sent_to.add(email.casefold())
        name = escape((user.full_name or email).strip())
        html = f"""
        <div style="font-family:Arial,sans-serif;color:#1a1a1a;line-height:1.5">
          <h2 style="margin:0 0 12px">{escape(title)}</h2>
          <p>Hola {name},</p>
          <p>{escape(body)}</p>
          <p><strong>{escape(detail)}</strong></p>
          <p><a href="{escape(link_url)}">{escape(link_label)}</a></p>
        </div>
        """
        try:
            send_html_email(to_email=email, subject=subject, html_body=html, smtp=smtp)
            sent += 1
        except Exception as error:
            logger.warning("Multifamily notice email failed for %s: %s", email, error)
    return sent
