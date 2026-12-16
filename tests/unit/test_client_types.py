"""Unit tests for client type catalog resolution on create."""

from app.domain.access import ClientRecord, ClientTypeRecord, RoleRecord, UserRecord
from app.models.client_types import MULTIFAMILY_CLIENT_TYPE_ID, RESIDENTIAL_CLIENT_TYPE_ID
from app.services.client_service import ClientService, ClientTypeNotFound


class MemoryTypes:
    def __init__(self) -> None:
        self.rows = {
            RESIDENTIAL_CLIENT_TYPE_ID: ClientTypeRecord(
                client_type_id=RESIDENTIAL_CLIENT_TYPE_ID,
                client_type="residential",
            ),
            MULTIFAMILY_CLIENT_TYPE_ID: ClientTypeRecord(
                client_type_id=MULTIFAMILY_CLIENT_TYPE_ID,
                client_type="multifamily",
            ),
        }

    def ensure_default_types(self) -> None:
        return None

    def list_types(self) -> list[ClientTypeRecord]:
        return list(self.rows.values())

    def get_type(self, client_type_id: str) -> ClientTypeRecord | None:
        return self.rows.get(client_type_id)

    def get_type_by_key(self, client_type: str) -> ClientTypeRecord | None:
        for row in self.rows.values():
            if row.client_type == client_type:
                return row
        return None


class MemoryClients:
    def __init__(self) -> None:
        self.clients: dict[str, ClientRecord] = {}

    def list_clients(self) -> list[ClientRecord]:
        return list(self.clients.values())

    def get_client(self, client_id: str) -> ClientRecord | None:
        return self.clients.get(client_id)

    def get_client_by_name(self, name: str) -> ClientRecord | None:
        for client in self.clients.values():
            if client.name == name:
                return client
        return None

    def add_client(self, client: ClientRecord) -> None:
        self.clients[client.id] = client

    def save_client(self, client: ClientRecord) -> None:
        self.clients[client.id] = client

    def delete_client(self, client_id: str) -> None:
        self.clients.pop(client_id, None)


class MemoryAccess:
    def __init__(self) -> None:
        self.users: dict[str, UserRecord] = {}
        self.roles = [
            RoleRecord(id="role-client", name="client", system=False, permissions=frozenset()),
            RoleRecord(id="role-owner", name="owner", system=False, permissions=frozenset({"notifications.receive"})),
        ]

    def list_roles(self):
        return self.roles

    def list_users(self):
        return list(self.users.values())

    def add_user(self, user: UserRecord) -> None:
        self.users[user.id] = user

    def get_user(self, user_id: str) -> UserRecord | None:
        return self.users.get(user_id)

    def get_user_by_email_in_client(self, email: str, client_id: str | None) -> UserRecord | None:
        for user in self.users.values():
            if user.email == email and user.client_id == client_id:
                return user
        return None

    def save_user(self, user: UserRecord) -> None:
        self.users[user.id] = user

    def delete_user(self, user_id: str) -> None:
        self.users.pop(user_id, None)


def test_create_client_stores_multifamily_type(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.access_bootstrap._ensure_starter_roles",
        lambda *_args, **_kwargs: None,
    )
    access = MemoryAccess()
    clients = MemoryClients()
    service = ClientService(clients, access, MemoryTypes())

    client, user = service.create_client(
        name="Torre Multifamily",
        email="owner@multi.cl",
        password="clave123",
        license_starts_at="2026-01-01",
        license_ends_at="2026-12-31",
        responsible_rut="12.345.678-5",
        building_rut="76.123.456-0",
        client_type_id=MULTIFAMILY_CLIENT_TYPE_ID,
    )

    assert client.client_type_id == MULTIFAMILY_CLIENT_TYPE_ID
    assert client.client_type == "multifamily"
    assert clients.clients[client.id].client_type_id == MULTIFAMILY_CLIENT_TYPE_ID
    assert user.role_id == "role-owner"


def test_create_client_rejects_unknown_type(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.access_bootstrap._ensure_starter_roles",
        lambda *_args, **_kwargs: None,
    )
    service = ClientService(MemoryClients(), MemoryAccess(), MemoryTypes())
    try:
        service.create_client(
            name="Edificio X",
            email="owner@x.cl",
            password="clave123",
            license_starts_at="2026-01-01",
            license_ends_at="2026-12-31",
            responsible_rut="12.345.678-5",
            building_rut="76.123.456-0",
            client_type_id="unknown-type",
        )
        assert False, "expected ClientTypeNotFound"
    except ClientTypeNotFound:
        pass
