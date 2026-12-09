"""Unit tests for legal notification settings."""

from app.domain.legal_settings import LEGAL_SETTINGS_ID, LegalSettingsRecord
from app.services.legal_settings_service import LegalSettingsService


class InMemoryLegalSettingsRepository:
    def __init__(self) -> None:
        self.row: LegalSettingsRecord | None = None

    def get(self) -> LegalSettingsRecord | None:
        return self.row

    def save(self, settings: LegalSettingsRecord) -> LegalSettingsRecord:
        self.row = settings
        return settings


def test_get_settings_returns_empty_default() -> None:
    service = LegalSettingsService(InMemoryLegalSettingsRepository())
    current = service.get_settings()
    assert current.id == LEGAL_SETTINGS_ID
    assert current.notification_email == ""


def test_update_settings_trims_email() -> None:
    service = LegalSettingsService(InMemoryLegalSettingsRepository())
    saved = service.update_settings(notification_email="  legal@tucomite.cl  ")
    assert saved.notification_email == "legal@tucomite.cl"
    assert service.get_settings().notification_email == "legal@tucomite.cl"
