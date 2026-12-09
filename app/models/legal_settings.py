"""MySQL singleton for legal counsel notification settings."""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class LegalSettingsModel(Base):
    """One-row table for the legal notification inbox email."""

    __tablename__ = "legal_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    notification_email: Mapped[str] = mapped_column(String(255), nullable=False, default="")
