"""Legal counsel settings for the notification inbox email."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_db, require_permission
from app.domain.legal_settings import LegalSettingsRecord
from app.repositories.legal_settings_repository import SqlLegalSettingsRepository
from app.schemas.legal_settings import LegalSettingsResponse, UpdateLegalSettingsRequest
from app.services.legal_settings_service import LegalSettingsService

router = APIRouter(tags=["legal-settings"])


def _response(record: LegalSettingsRecord) -> LegalSettingsResponse:
    return LegalSettingsResponse(notification_email=record.notification_email)


def _service(db: Session) -> LegalSettingsService:
    return LegalSettingsService(SqlLegalSettingsRepository(db))


@router.get("/legal-settings", response_model=LegalSettingsResponse)
def read_legal_settings(
    actor: Actor = Depends(require_permission("legal", "reply")),
    db: Session = Depends(get_db),
) -> LegalSettingsResponse:
    """Return the legal notification inbox email for counsel."""
    _ = actor
    return _response(_service(db).get_settings())


@router.put("/legal-settings", response_model=LegalSettingsResponse)
def update_legal_settings(
    body: UpdateLegalSettingsRequest,
    actor: Actor = Depends(require_permission("legal", "reply")),
    db: Session = Depends(get_db),
) -> LegalSettingsResponse:
    """Save the legal notification inbox email."""
    _ = actor
    return _response(
        _service(db).update_settings(notification_email=body.notification_email),
    )
