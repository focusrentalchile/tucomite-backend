"""Email legal counsel when a building writes a new case or message."""

import html
import logging

from sqlalchemy.orm import Session

from app.domain.legal import LegalCaseRecord
from app.repositories.legal_settings_repository import SqlLegalSettingsRepository
from app.repositories.platform_settings_repository import SqlPlatformSettingsRepository
from app.services.email_service import (
    EmailNotConfigured,
    EmailSendError,
    SmtpDeliveryConfig,
    send_html_email,
    smtp_configured,
)
from app.services.legal_settings_service import LegalSettingsService
from app.services.platform_settings_service import PlatformSettingsService

logger = logging.getLogger(__name__)


def _smtp(db: Session) -> SmtpDeliveryConfig:
    platform = PlatformSettingsService(SqlPlatformSettingsRepository(db)).get_settings()
    return SmtpDeliveryConfig(
        host=platform.smtp_host,
        port=platform.smtp_port,
        user=platform.smtp_user,
        password=platform.smtp_password,
        from_address=platform.smtp_from,
        use_tls=platform.smtp_use_tls,
    )


def _notification_email(db: Session) -> str:
    return LegalSettingsService(SqlLegalSettingsRepository(db)).get_settings().notification_email.strip()


def _html(*, title: str, intro: str, case_title: str, detail: str) -> str:
    safe_title = html.escape(title)
    safe_intro = html.escape(intro)
    safe_case = html.escape(case_title)
    safe_detail = html.escape(detail).replace("\n", "<br />")
    return f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="utf-8" /><title>{safe_title}</title></head>
<body style="margin:0;padding:0;background:#f4f6fb;font-family:Arial,Helvetica,sans-serif;color:#001545;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f4f6fb;padding:24px 12px;">
    <tr><td align="center">
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:#ffffff;border:1px solid #d9e0ef;border-radius:16px;overflow:hidden;">
        <tr><td style="padding:28px 28px 12px;background:#001545;color:#ffffff;">
          <div style="font-size:22px;font-weight:700;">Tu Comité</div>
          <div style="margin-top:6px;font-size:14px;opacity:0.85;">Consulta legal</div>
        </td></tr>
        <tr><td style="padding:28px;">
          <p style="margin:0 0 16px;font-size:16px;line-height:1.5;">{safe_intro}</p>
          <p style="margin:0 0 8px;font-size:15px;font-weight:700;">{safe_case}</p>
          <div style="margin:0;padding:16px 18px;border-left:4px solid #1554d1;background:#f0f4fc;border-radius:8px;font-size:15px;line-height:1.55;">
            {safe_detail}
          </div>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


def send_legal_inbox_email(
    db: Session,
    *,
    case: LegalCaseRecord,
    subject: str,
    intro: str,
    detail: str,
) -> None:
    """Send one email to the configured legal notification inbox when present."""
    to_email = _notification_email(db)
    if not to_email:
        logger.info("Legal notification email skipped: inbox email is empty.")
        return
    smtp = _smtp(db)
    if not smtp_configured(smtp):
        logger.warning("Legal notification email skipped: SMTP is not configured.")
        return
    try:
        send_html_email(
            to_email=to_email,
            subject=subject,
            html_body=_html(title=subject, intro=intro, case_title=case.title, detail=detail),
            smtp=smtp,
        )
    except (EmailNotConfigured, EmailSendError) as error:
        logger.warning("Legal notification email failed: %s", error)
