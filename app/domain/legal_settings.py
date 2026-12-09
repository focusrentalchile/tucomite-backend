"""Platform legal counsel settings (notification inbox email)."""

from dataclasses import dataclass

LEGAL_SETTINGS_ID = "legal-settings"


@dataclass(frozen=True)
class LegalSettingsRecord:
    """Singleton settings for the platform legal inbox."""

    id: str
    notification_email: str
