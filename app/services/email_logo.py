"""Public URLs for the logo shown in transactional email headers."""

EMAIL_LOGO_VERSION = "2"
PUBLIC_EMAIL_SITE = "https://tucomite.cl"


def public_email_site(site_url: str) -> str:
    """Return the public site that actually serves the email logo files."""
    base = (site_url or PUBLIC_EMAIL_SITE).strip().rstrip("/") or PUBLIC_EMAIL_SITE
    lowered = base.casefold()
    if "admin.tucomite" in lowered or "localhost" in lowered or "127.0.0.1" in lowered:
        return PUBLIC_EMAIL_SITE
    return base


def email_logo_url(site_url: str, *, multifamily: bool = False) -> str:
    """Absolute logo URL with a cache buster so mail clients fetch the readable mark."""
    base = public_email_site(site_url)
    filename = "logo-email-multifamily.png" if multifamily else "logo-email.png"
    return f"{base}/{filename}?v={EMAIL_LOGO_VERSION}"
