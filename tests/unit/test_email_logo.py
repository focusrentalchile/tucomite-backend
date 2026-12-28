"""Unit tests for transactional email logo URLs."""

from app.services.email_logo import email_logo_url, public_email_site
from app.services.email_service import wrap_professional_email


def test_email_logo_url_uses_public_site_and_cache_buster() -> None:
    assert email_logo_url("https://tucomite.cl") == "https://tucomite.cl/logo-email.png?v=2"
    assert (
        email_logo_url("https://tucomite.cl/", multifamily=True)
        == "https://tucomite.cl/logo-email-multifamily.png?v=2"
    )


def test_email_logo_url_rejects_admin_and_local_hosts() -> None:
    assert public_email_site("https://admin.tucomite.cl") == "https://tucomite.cl"
    assert email_logo_url("http://localhost:5173") == "https://tucomite.cl/logo-email.png?v=2"


def test_professional_email_header_uses_readable_logo_url() -> None:
    html = wrap_professional_email(
        title="Aviso",
        inner_html="<p>Hola</p>",
        site_url="https://admin.tucomite.cl",
    )
    assert 'src="https://tucomite.cl/logo-email.png?v=2"' in html
    assert 'width="200"' in html
