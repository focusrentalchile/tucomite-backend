"""HTTP schemas for legal counsel settings."""

from pydantic import BaseModel, Field


class LegalSettingsResponse(BaseModel):
    """Legal notification settings for the counsel editor."""

    notification_email: str


class UpdateLegalSettingsRequest(BaseModel):
    """Body to save the legal notification inbox email."""

    notification_email: str = Field(default="", max_length=255)
