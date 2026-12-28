"""Consolidation: email chrome and template rendering share the public logo URL."""

from app.domain.email_templates import EmailTemplateRecord
from app.services.email_logo import email_logo_url
from app.services.email_service import wrap_professional_email
from app.services.email_template_service import EmailTemplateService


class _OneTemplate:
    def get_by_key(self, key: str):
        return None


def test_wrapped_email_and_template_render_use_the_same_logo() -> None:
    logo = email_logo_url("https://tucomite.cl")
    wrapped = wrap_professional_email(title="Aviso", inner_html="<p>Hola</p>")
    template = EmailTemplateRecord(
        id="tpl-1",
        key="client_welcome",
        name="Bienvenida",
        subject="Hola",
        html_body='<img src="{{logo_url}}" alt="TuComité" />',
        updated_at="2026-01-01T00:00:00+00:00",
    )
    _subject, body = EmailTemplateService(_OneTemplate()).render(template, name="Ana")

    assert logo in wrapped
    assert logo in body
