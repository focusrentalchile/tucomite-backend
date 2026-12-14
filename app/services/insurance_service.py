"""Insurance quote requests emailed to Seguros Las Condes partners."""

from __future__ import annotations

import html
import logging

from app.core.config import settings
from app.services.email_service import (
    EmailNotConfigured,
    EmailSendError,
    SmtpDeliveryConfig,
    send_html_email,
    smtp_config_from_env,
)

logger = logging.getLogger(__name__)

MAX_POLICY_BYTES = 8 * 1024 * 1024


def _notify_recipients() -> list[str]:
    raw = (settings.insurance_notify_emails or "").strip()
    return [item.strip() for item in raw.split(",") if item.strip()]


def build_insurance_quote_html(
    *,
    insurance_need: str,
    full_name: str,
    email: str,
    phone: str,
    has_policy: bool,
    building_name: str = "",
) -> str:
    """Branded HTML body for an insurance quote alert."""
    safe_need = html.escape(insurance_need.strip())
    safe_name = html.escape(full_name.strip())
    safe_email = html.escape(email.strip())
    safe_phone = html.escape(phone.strip())
    safe_building = html.escape(building_name.strip()) if building_name.strip() else "—"
    policy_label = "Sí (archivo adjunto)" if has_policy else "No adjuntó póliza"
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Nueva cotización de seguros</title>
</head>
<body style="margin:0;padding:0;background:#f4f6fb;font-family:Arial,Helvetica,sans-serif;color:#001545;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f4f6fb;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#ffffff;border:1px solid #d9e0ef;border-radius:16px;overflow:hidden;">
          <tr>
            <td style="padding:28px 28px 16px;background:#001545;color:#ffffff;">
              <div style="font-size:22px;font-weight:700;letter-spacing:0.02em;">Tu Comité</div>
              <div style="margin-top:6px;font-size:14px;opacity:0.9;">Cotización · Seguros Las Condes</div>
            </td>
          </tr>
          <tr>
            <td style="padding:28px;">
              <p style="margin:0 0 18px;font-size:16px;line-height:1.5;">
                Llegó una nueva solicitud de cotización desde el admin de Tu Comité.
              </p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;font-size:15px;line-height:1.5;">
                <tr>
                  <td style="padding:10px 0;border-bottom:1px solid #e8eef8;width:38%;color:#5a6a8a;font-weight:600;">Seguro a cotizar</td>
                  <td style="padding:10px 0;border-bottom:1px solid #e8eef8;">{safe_need}</td>
                </tr>
                <tr>
                  <td style="padding:10px 0;border-bottom:1px solid #e8eef8;color:#5a6a8a;font-weight:600;">Nombre y apellido</td>
                  <td style="padding:10px 0;border-bottom:1px solid #e8eef8;">{safe_name}</td>
                </tr>
                <tr>
                  <td style="padding:10px 0;border-bottom:1px solid #e8eef8;color:#5a6a8a;font-weight:600;">Correo</td>
                  <td style="padding:10px 0;border-bottom:1px solid #e8eef8;"><a href="mailto:{safe_email}" style="color:#1554d1;">{safe_email}</a></td>
                </tr>
                <tr>
                  <td style="padding:10px 0;border-bottom:1px solid #e8eef8;color:#5a6a8a;font-weight:600;">Teléfono</td>
                  <td style="padding:10px 0;border-bottom:1px solid #e8eef8;">{safe_phone}</td>
                </tr>
                <tr>
                  <td style="padding:10px 0;border-bottom:1px solid #e8eef8;color:#5a6a8a;font-weight:600;">Edificio</td>
                  <td style="padding:10px 0;border-bottom:1px solid #e8eef8;">{safe_building}</td>
                </tr>
                <tr>
                  <td style="padding:10px 0;color:#5a6a8a;font-weight:600;">Póliza anterior</td>
                  <td style="padding:10px 0;">{html.escape(policy_label)}</td>
                </tr>
              </table>
              <p style="margin:22px 0 0;font-size:13px;line-height:1.45;color:#5a6a8a;">
                Responde al correo del solicitante para continuar la cotización.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


class InsuranceQuoteService:
    """Validates and emails insurance quote requests."""

    def __init__(self, smtp: SmtpDeliveryConfig | None = None) -> None:
        self._smtp = smtp

    def submit_quote(
        self,
        *,
        insurance_need: str,
        full_name: str,
        email: str,
        phone: str,
        policy_filename: str | None = None,
        policy_bytes: bytes | None = None,
        policy_content_type: str | None = None,
        building_name: str = "",
    ) -> None:
        """Send the quote request to configured partner inboxes."""
        need = insurance_need.strip()
        name = full_name.strip()
        cleaned_email = email.strip().lower()
        cleaned_phone = phone.strip()
        if not need or not name or not cleaned_email or not cleaned_phone:
            raise ValueError("Insurance need, name, email, and phone are required.")
        if "@" not in cleaned_email or "." not in cleaned_email.split("@", 1)[-1]:
            raise ValueError("A valid email is required.")
        if policy_bytes is not None and len(policy_bytes) > MAX_POLICY_BYTES:
            raise ValueError("Policy file is too large.")

        recipients = _notify_recipients()
        if not recipients:
            raise ValueError("Insurance notify recipients are not configured.")

        has_policy = bool(policy_bytes and policy_filename)
        html_body = build_insurance_quote_html(
            insurance_need=need,
            full_name=name,
            email=cleaned_email,
            phone=cleaned_phone,
            has_policy=has_policy,
            building_name=building_name,
        )
        attachments: list[tuple[str, bytes, str]] = []
        if has_policy and policy_bytes is not None and policy_filename:
            attachments.append(
                (
                    policy_filename,
                    policy_bytes,
                    policy_content_type or "application/octet-stream",
                )
            )

        smtp = self._smtp or smtp_config_from_env()
        subject = f"[Tu Comité] Cotización Seguros Las Condes · {name}"
        sent = 0
        for to_email in recipients:
            try:
                send_html_email(
                    to_email=to_email,
                    subject=subject,
                    html_body=html_body,
                    smtp=smtp,
                    attachments=attachments or None,
                )
                sent += 1
            except (EmailNotConfigured, EmailSendError) as error:
                logger.warning("Insurance quote notify failed for %s: %s", to_email, error)
        if sent == 0:
            raise EmailSendError("Could not deliver the insurance quote email.")
