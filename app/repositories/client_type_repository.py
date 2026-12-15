"""MySQL repository for client type catalog rows."""

from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.access import ClientTypeRecord
from app.models.client_types import (
    MULTIFAMILY_CLIENT_TYPE_ID,
    MULTIFAMILY_CLIENT_TYPE_KEY,
    RESIDENTIAL_CLIENT_TYPE_ID,
    RESIDENTIAL_CLIENT_TYPE_KEY,
    ClientTypeModel,
)

DEFAULT_CLIENT_TYPES: tuple[tuple[str, str], ...] = (
    (RESIDENTIAL_CLIENT_TYPE_ID, RESIDENTIAL_CLIENT_TYPE_KEY),
    (MULTIFAMILY_CLIENT_TYPE_ID, MULTIFAMILY_CLIENT_TYPE_KEY),
)


def _stamp(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


class ClientTypeRepository(Protocol):
    """Persistence port for client types."""

    def ensure_default_types(self) -> None:
        """Insert the residential and multifamily catalog rows when missing."""

    def list_types(self) -> list[ClientTypeRecord]:
        """Return every client type ordered by key."""

    def get_type(self, client_type_id: str) -> ClientTypeRecord | None:
        """Return one client type, or None."""

    def get_type_by_key(self, client_type: str) -> ClientTypeRecord | None:
        """Return one client type by machine key, or None."""


class SqlClientTypeRepository:
    """SQLAlchemy adapter for the client_types table."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def ensure_default_types(self) -> None:
        existing = {
            row.client_type_id: row
            for row in self._session.scalars(select(ClientTypeModel)).all()
        }
        now = datetime.now(timezone.utc)
        for type_id, type_key in DEFAULT_CLIENT_TYPES:
            row = existing.get(type_id)
            if row is None:
                self._session.add(
                    ClientTypeModel(
                        client_type_id=type_id,
                        client_type=type_key,
                        created_at=now,
                        updated_at=now,
                    ),
                )
                continue
            if row.client_type != type_key:
                row.client_type = type_key
                row.updated_at = now
        self._session.flush()

    def list_types(self) -> list[ClientTypeRecord]:
        self.ensure_default_types()
        rows = self._session.scalars(
            select(ClientTypeModel).order_by(ClientTypeModel.client_type),
        ).all()
        return [self._type(row) for row in rows]

    def get_type(self, client_type_id: str) -> ClientTypeRecord | None:
        row = self._session.get(ClientTypeModel, client_type_id)
        if row is None:
            return None
        return self._type(row)

    def get_type_by_key(self, client_type: str) -> ClientTypeRecord | None:
        row = self._session.scalar(
            select(ClientTypeModel).where(ClientTypeModel.client_type == client_type.strip()),
        )
        if row is None:
            return None
        return self._type(row)

    def _type(self, row: ClientTypeModel) -> ClientTypeRecord:
        return ClientTypeRecord(
            client_type_id=row.client_type_id,
            client_type=row.client_type,
            created_at=_stamp(getattr(row, "created_at", None)),
            updated_at=_stamp(getattr(row, "updated_at", None)),
        )
