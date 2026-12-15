"""MySQL repository for platform clients."""

from datetime import date
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.access import ClientRecord
from app.models.access import ClientModel
from app.models.client_types import (
    RESIDENTIAL_CLIENT_TYPE_ID,
    RESIDENTIAL_CLIENT_TYPE_KEY,
    ClientTypeModel,
)


def _day(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None


def _parse_day(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value[:10])


class ClientRepository(Protocol):
    """Persistence port for clients."""

    def list_clients(self) -> list[ClientRecord]:
        """Return every client ordered by name."""

    def get_client(self, client_id: str) -> ClientRecord | None:
        """Return one client, or None."""

    def get_client_by_name(self, name: str) -> ClientRecord | None:
        """Return a client with this name, or None."""

    def add_client(self, client: ClientRecord) -> None:
        """Insert a client."""

    def save_client(self, client: ClientRecord) -> None:
        """Update an existing client."""

    def delete_client(self, client_id: str) -> None:
        """Remove a client row."""


class SqlClientRepository:
    """SQLAlchemy adapter for the clients table."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_clients(self) -> list[ClientRecord]:
        rows = self._session.scalars(select(ClientModel).order_by(ClientModel.name)).all()
        return [self._client(row) for row in rows]

    def get_client(self, client_id: str) -> ClientRecord | None:
        row = self._session.get(ClientModel, client_id)
        if row is None:
            return None
        return self._client(row)

    def get_client_by_name(self, name: str) -> ClientRecord | None:
        row = self._session.scalar(select(ClientModel).where(ClientModel.name == name))
        if row is None:
            return None
        return self._client(row)

    def add_client(self, client: ClientRecord) -> None:
        type_id = (client.client_type_id or RESIDENTIAL_CLIENT_TYPE_ID).strip() or RESIDENTIAL_CLIENT_TYPE_ID
        self._session.add(
            ClientModel(
                id=client.id,
                name=client.name,
                admin_user_id=client.admin_user_id,
                address=client.address,
                responsible_name=client.responsible_name,
                license_starts_at=_parse_day(client.license_starts_at),
                license_ends_at=_parse_day(client.license_ends_at),
                logo_url=client.logo_url or "",
                building_rut=client.building_rut or "",
                client_type_id=type_id,
            ),
        )
        self._session.flush()

    def save_client(self, client: ClientRecord) -> None:
        row = self._session.get(ClientModel, client.id)
        if row is None:
            raise KeyError(client.id)
        row.name = client.name
        row.admin_user_id = client.admin_user_id
        row.address = client.address
        row.responsible_name = client.responsible_name
        row.license_starts_at = _parse_day(client.license_starts_at)
        row.license_ends_at = _parse_day(client.license_ends_at)
        row.logo_url = client.logo_url or ""
        row.building_rut = client.building_rut or ""
        row.client_type_id = (
            (client.client_type_id or RESIDENTIAL_CLIENT_TYPE_ID).strip() or RESIDENTIAL_CLIENT_TYPE_ID
        )
        self._session.flush()

    def delete_client(self, client_id: str) -> None:
        row = self._session.get(ClientModel, client_id)
        if row is None:
            raise KeyError(client_id)
        self._session.delete(row)
        self._session.flush()

    def _client(self, row: ClientModel) -> ClientRecord:
        type_id = getattr(row, "client_type_id", None) or RESIDENTIAL_CLIENT_TYPE_ID
        type_row = self._session.get(ClientTypeModel, type_id)
        return ClientRecord(
            id=row.id,
            name=row.name,
            admin_user_id=row.admin_user_id,
            address=getattr(row, "address", "") or "",
            responsible_name=getattr(row, "responsible_name", "") or "",
            license_starts_at=_day(getattr(row, "license_starts_at", None)),
            license_ends_at=_day(getattr(row, "license_ends_at", None)),
            logo_url=getattr(row, "logo_url", "") or "",
            building_rut=getattr(row, "building_rut", "") or "",
            client_type_id=type_id,
            client_type=(type_row.client_type if type_row is not None else RESIDENTIAL_CLIENT_TYPE_KEY),
        )
