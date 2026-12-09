"""Read and update legal counsel notification settings."""

from app.domain.legal_settings import LEGAL_SETTINGS_ID, LegalSettingsRecord
from app.repositories.legal_settings_repository import LegalSettingsRepository


class LegalSettingsService:
    """Application rules for the legal notification inbox email."""

    def __init__(self, repository: LegalSettingsRepository) -> None:
        self._repository = repository

    def get_settings(self) -> LegalSettingsRecord:
        """Return saved settings or an empty default."""
        current = self._repository.get()
        if current is not None:
            return current
        return LegalSettingsRecord(id=LEGAL_SETTINGS_ID, notification_email="")

    def update_settings(self, *, notification_email: str) -> LegalSettingsRecord:
        """Persist the notification inbox email."""
        return self._repository.save(
            LegalSettingsRecord(
                id=LEGAL_SETTINGS_ID,
                notification_email=notification_email.strip(),
            ),
        )
