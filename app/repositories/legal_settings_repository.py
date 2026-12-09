"""Persistence for the legal settings singleton."""

from typing import Protocol

from sqlalchemy.orm import Session

from app.domain.legal_settings import LEGAL_SETTINGS_ID, LegalSettingsRecord
from app.models.legal_settings import LegalSettingsModel


class LegalSettingsRepository(Protocol):
    """Persistence port for legal settings."""

    def get(self) -> LegalSettingsRecord | None:
        """Return the singleton row when present."""

    def save(self, settings: LegalSettingsRecord) -> LegalSettingsRecord:
        """Insert or update the singleton row."""


class SqlLegalSettingsRepository:
    """SQLAlchemy adapter for legal_settings."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self) -> LegalSettingsRecord | None:
        row = self._session.get(LegalSettingsModel, LEGAL_SETTINGS_ID)
        if row is None:
            return None
        return LegalSettingsRecord(
            id=row.id,
            notification_email=(row.notification_email or "").strip(),
        )

    def save(self, settings: LegalSettingsRecord) -> LegalSettingsRecord:
        row = self._session.get(LegalSettingsModel, LEGAL_SETTINGS_ID)
        if row is None:
            row = LegalSettingsModel(id=LEGAL_SETTINGS_ID)
            self._session.add(row)
        row.notification_email = settings.notification_email.strip()
        self._session.flush()
        return LegalSettingsRecord(
            id=row.id,
            notification_email=(row.notification_email or "").strip(),
        )
