"""Load, update, render, and send platform email templates."""

import html

from app.domain.email_templates import (
    ROLE_TO_TEMPLATE,
    EmailTemplateNotFound,
    EmailTemplateRecord,
)
from app.repositories.email_template_repository import EmailTemplateRepository
from app.services.email_logo import email_logo_url
from app.services.email_service import (
    EmailNotConfigured,
    EmailSendError,
    SmtpDeliveryConfig,
    send_html_email,
)


class EmailTemplateService:
    """CRUD and delivery helpers for onboarding email templates."""

    def __init__(self, repository: EmailTemplateRepository) -> None:
        self._repository = repository

    def list_templates(self) -> list[EmailTemplateRecord]:
        """Return every editable template."""
        return self._repository.list_templates()

    def get(self, template_id: str) -> EmailTemplateRecord:
        """Load one template by id."""
        record = self._repository.get(template_id)
        if record is None:
            raise EmailTemplateNotFound()
        return record

    def update(self, template_id: str, *, subject: str, html_body: str) -> EmailTemplateRecord:
        """Update subject and HTML body for one template."""
        current = self.get(template_id)
        cleaned_subject = subject.strip()
        cleaned_html = html_body.strip()
        if not cleaned_subject or not cleaned_html:
            raise ValueError("Subject and HTML body are required.")
        return self._repository.save(
            EmailTemplateRecord(
                id=current.id,
                key=current.key,
                name=current.name,
                subject=cleaned_subject,
                html_body=cleaned_html,
                updated_at=current.updated_at,
            ),
        )

    def render(
        self,
        template: EmailTemplateRecord,
        *,
        name: str,
        building_name: str = "",
        invite_url: str = "",
        site_url: str = "https://tucomite.cl",
        logo_url: str = email_logo_url("https://tucomite.cl"),
        login_email: str = "",
        temporary_password: str = "",
        topic_title: str = "",
        topic_description: str = "",
        topic_status: str = "",
        previous_status: str = "",
        topic_url: str = "",
        actor_name: str = "",
        project_title: str = "",
        project_description: str = "",
        project_url: str = "",
        project_due_date: str = "",
        opinion_body: str = "",
    ) -> tuple[str, str]:
        """Replace placeholders in subject and HTML."""
        cleaned_site = site_url.strip() or "https://tucomite.cl"
        text_values = {
            "{{name}}": name.strip() or "hola",
            "{{building_name}}": building_name.strip() or "tu edificio",
            "{{email}}": login_email.strip(),
            "{{password}}": temporary_password,
            "{{topic_title}}": topic_title.strip() or "Tema",
            "{{topic_description}}": topic_description.strip() or "Sin descripción.",
            "{{topic_status}}": topic_status.strip() or "Sin estado",
            "{{previous_status}}": previous_status.strip() or "Sin estado",
            "{{actor_name}}": actor_name.strip() or "Alguien del comité",
            "{{project_title}}": project_title.strip() or "Iniciativa",
            "{{project_description}}": project_description.strip() or "Sin descripción.",
            "{{project_due_date}}": project_due_date.strip() or "Sin fecha límite",
            "{{opinion_body}}": opinion_body.strip() or "Sin comentario.",
        }
        url_values = {
            "{{invite_url}}": invite_url.strip() or cleaned_site.rstrip("/") + "/login",
            "{{site_url}}": cleaned_site,
            "{{logo_url}}": logo_url.strip() or email_logo_url("https://tucomite.cl"),
            "{{topic_url}}": topic_url.strip() or "https://admin.tucomite.cl/topics",
            "{{project_url}}": project_url.strip() or "https://admin.tucomite.cl/projects",
        }
        subject = template.subject
        body = template.html_body
        for key, value in {**text_values, **url_values}.items():
            subject = subject.replace(key, value)
        for key, value in text_values.items():
            body = body.replace(key, html.escape(value).replace("\n", "<br />"))
        for key, value in url_values.items():
            body = body.replace(key, html.escape(value, quote=True))
        return subject, body

    def send_by_key(
        self,
        *,
        template_key: str,
        to_email: str,
        name: str,
        building_name: str = "",
        invite_url: str = "",
        site_url: str = "https://tucomite.cl",
        logo_url: str = email_logo_url("https://tucomite.cl"),
        login_email: str = "",
        temporary_password: str = "",
        topic_title: str = "",
        topic_description: str = "",
        topic_status: str = "",
        previous_status: str = "",
        topic_url: str = "",
        actor_name: str = "",
        project_title: str = "",
        project_description: str = "",
        project_url: str = "",
        project_due_date: str = "",
        opinion_body: str = "",
        smtp: SmtpDeliveryConfig | None = None,
        raise_on_error: bool = False,
    ) -> bool:
        """Send one template by key. Returns False if the key is unknown."""
        template = self._repository.get_by_key(template_key)
        if template is None:
            raise EmailTemplateNotFound()
        subject, html_body = self.render(
            template,
            name=name,
            building_name=building_name,
            invite_url=invite_url,
            site_url=site_url,
            logo_url=logo_url,
            login_email=login_email or to_email,
            temporary_password=temporary_password,
            topic_title=topic_title,
            topic_description=topic_description,
            topic_status=topic_status,
            previous_status=previous_status,
            topic_url=topic_url,
            actor_name=actor_name,
            project_title=project_title,
            project_description=project_description,
            project_url=project_url,
            project_due_date=project_due_date,
            opinion_body=opinion_body,
        )
        try:
            send_html_email(
                to_email=to_email,
                subject=subject,
                html_body=html_body,
                smtp=smtp,
            )
        except (EmailNotConfigured, EmailSendError):
            if raise_on_error:
                raise
            return False
        return True

    def send_for_role(
        self,
        *,
        role_key: str,
        to_email: str,
        name: str,
        building_name: str = "",
        invite_url: str = "",
        site_url: str = "https://tucomite.cl",
        logo_url: str = email_logo_url("https://tucomite.cl"),
        login_email: str = "",
        temporary_password: str = "",
        smtp: SmtpDeliveryConfig | None = None,
        raise_on_error: bool = False,
    ) -> bool:
        """Send the matching invite template for a role. Returns False if skipped."""
        template_key = ROLE_TO_TEMPLATE.get(role_key.casefold())
        if template_key is None:
            return False
        return self.send_by_key(
            template_key=template_key,
            to_email=to_email,
            name=name,
            building_name=building_name,
            invite_url=invite_url,
            site_url=site_url,
            logo_url=logo_url,
            login_email=login_email,
            temporary_password=temporary_password,
            smtp=smtp,
            raise_on_error=raise_on_error,
        )
