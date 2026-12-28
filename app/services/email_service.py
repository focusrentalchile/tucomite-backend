"""SMTP helpers for branded transactional email."""

import html
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from app.core.config import settings
from app.services.email_logo import email_logo_url, public_email_site


class EmailNotConfigured(Exception):
    """Raised when SMTP settings are missing."""


class EmailSendError(Exception):
    """Raised when SMTP delivery fails."""


@dataclass(frozen=True)
class SmtpDeliveryConfig:
    """Resolved SMTP connection values for one send."""

    host: str
    port: int
    user: str
    password: str
    from_address: str
    use_tls: bool


def smtp_config_from_env() -> SmtpDeliveryConfig:
    """Build SMTP config from process environment defaults."""
    return SmtpDeliveryConfig(
        host=settings.smtp_host,
        port=settings.smtp_port,
        user=settings.smtp_user,
        password=settings.smtp_password,
        from_address=settings.smtp_from,
        use_tls=settings.smtp_use_tls,
    )


def smtp_configured(config: SmtpDeliveryConfig | None = None) -> bool:
    """True when host and from address are present."""
    cfg = config or smtp_config_from_env()
    return bool(cfg.host.strip() and cfg.from_address.strip())


def wrap_professional_email(*, title: str, inner_html: str, site_url: str = "https://tucomite.cl") -> str:
    """Shared professional chrome for emails that are not stored as templates."""
    safe_title = html.escape(title)
    safe_url = html.escape(public_email_site(site_url))
    logo = html.escape(email_logo_url(site_url), quote=True)
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{safe_title}</title>
</head>
<body style="margin:0;padding:0;background:#f3f5f8;font-family:Arial,Helvetica,sans-serif;color:#1b2430;">
  <!-- email-shell-v3 -->
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f3f5f8;padding:32px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#ffffff;border:1px solid #e2e8f0;">
          <tr><td style="height:4px;background:#0f2d6b;font-size:0;line-height:0;">&nbsp;</td></tr>
          <tr>
            <td style="padding:28px 36px 18px;border-bottom:1px solid #e8edf3;">
              <img src="{logo}" alt="TuComité" width="200" style="display:block;max-width:200px;height:auto;border:0;" />
              <div style="margin-top:10px;font-size:12px;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">Tu comunidad, mejor conectada</div>
            </td>
          </tr>
          <tr>
            <td style="padding:32px 36px 12px;">{inner_html}</td>
          </tr>
          <tr>
            <td style="padding:20px 36px 28px;border-top:1px solid #e8edf3;background:#f8fafc;">
              <p style="margin:0 0 4px;font-size:13px;line-height:1.5;color:#1b2430;"><strong>Equipo TuComité</strong></p>
              <p style="margin:0 0 10px;font-size:13px;"><a href="{safe_url}" style="color:#0f2d6b;text-decoration:none;">tucomite.cl</a></p>
              <p style="margin:0;font-size:12px;line-height:1.45;color:#64748b;">Este mensaje fue enviado por TuComité. Si no esperabas este correo, puedes ignorarlo.</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def build_support_reply_html(*, visitor_name: str, reply_body: str, site_url: str) -> str:
    """Branded HTML body for a public contact reply."""
    safe_name = html.escape(visitor_name.strip() or "hola")
    safe_body = html.escape(reply_body).replace("\n", "<br />")
    safe_url = html.escape(site_url.strip() or "https://tucomite.cl")
    inner = f"""
              <p style="margin:0 0 16px;font-size:16px;line-height:1.55;">Hola {safe_name}:</p>
              <p style="margin:0 0 12px;font-size:16px;line-height:1.55;">Respondimos tu mensaje:</p>
              <div style="margin:0 0 24px;padding:16px 18px;border-left:3px solid #0f2d6b;background:#f8fafc;font-size:15px;line-height:1.55;">
                {safe_body}
              </div>
              <p style="margin:0 0 8px;">
                <a href="{safe_url}" style="display:inline-block;padding:12px 22px;background:#0f2d6b;color:#ffffff;text-decoration:none;font-size:15px;font-weight:700;">Ir a TuComité</a>
              </p>
    """
    return wrap_professional_email(title="Respuesta de TuComité", inner_html=inner, site_url=site_url)


def format_from_header(from_address: str, display_name: str = "TuComité") -> str:
    """Build a From header that shows TuComité instead of a bare no-reply local-part."""
    address = (from_address or "").strip()
    if not address:
        return display_name
    if "<" in address and ">" in address:
        inner = address.split("<", 1)[1].rsplit(">", 1)[0].strip()
        return f"{display_name} <{inner}>" if inner else f"{display_name} <{address}>"
    return f"{display_name} <{address}>"


def send_html_email(
    *,
    to_email: str,
    subject: str,
    html_body: str,
    smtp: SmtpDeliveryConfig | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None,
) -> None:
    """Send one HTML email through configured SMTP.

    Port 465 uses implicit SSL (``SMTP_SSL``). Other ports use plain SMTP and,
    when ``use_tls`` is true, upgrade with STARTTLS (typical for 587).
    """
    cfg = smtp or smtp_config_from_env()
    if not smtp_configured(cfg):
        raise EmailNotConfigured("SMTP is not configured.")
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = format_from_header(cfg.from_address)
    message["To"] = to_email
    message.set_content("Abre este correo en un cliente que soporte HTML para ver la respuesta.")
    message.add_alternative(html_body, subtype="html")
    for filename, payload, mime_type in attachments or []:
        maintype, _, subtype = (mime_type or "application/octet-stream").partition("/")
        if not subtype:
            maintype, subtype = "application", "octet-stream"
        message.add_attachment(
            payload,
            maintype=maintype,
            subtype=subtype,
            filename=filename,
        )
    try:
        if cfg.port == 465:
            with smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=30) as server:
                if cfg.user:
                    server.login(cfg.user, cfg.password)
                server.send_message(message)
            return
        with smtplib.SMTP(cfg.host, cfg.port, timeout=30) as server:
            if cfg.use_tls:
                server.starttls()
            if cfg.user:
                server.login(cfg.user, cfg.password)
            server.send_message(message)
    except Exception as error:  # noqa: BLE001 — surface SMTP failures as domain error
        raise EmailSendError(str(error)) from error

