"""Unit tests for insurance quote email composition."""

from app.core.config import settings
from app.services.insurance_service import InsuranceQuoteService, build_insurance_quote_html


def test_build_insurance_quote_html_includes_fields() -> None:
    html = build_insurance_quote_html(
        insurance_need="Incendio",
        full_name="Ana Pérez",
        email="ana@correo.cl",
        phone="+5691111",
        has_policy=True,
        building_name="Edificio Centro",
    )
    assert "Incendio" in html
    assert "Ana Pérez" in html
    assert "ana@correo.cl" in html
    assert "+5691111" in html
    assert "Edificio Centro" in html
    assert "archivo adjunto" in html


def test_insurance_notify_recipients_default() -> None:
    assert "Focusrentalchile@gmail.com" in settings.insurance_notify_emails
    assert "Javier@tucomite.cl" in settings.insurance_notify_emails


def test_submit_quote_requires_fields() -> None:
    service = InsuranceQuoteService()
    try:
        service.submit_quote(
            insurance_need="",
            full_name="Ana",
            email="ana@correo.cl",
            phone="123",
        )
        assert False, "expected ValueError"
    except ValueError:
        pass
