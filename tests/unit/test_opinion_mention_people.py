"""Opinion @mentions only include committee members and the building client."""

from types import SimpleNamespace

from app.services.opinion_mention_people import list_opinion_mention_people


def _user(user_id: str, name: str, role_id: str, client_id: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id,
        full_name=name,
        email=f"{user_id}@example.com",
        role_id=role_id,
        client_id=client_id,
        account_closed_at=None,
    )


def _role(role_id: str, name: str, can_comment: bool = True) -> SimpleNamespace:
    permissions = frozenset({"matters.comment"} if can_comment else set())
    return SimpleNamespace(id=role_id, name=name, permissions=permissions)


def test_mention_people_keep_committee_and_client_of_this_building(monkeypatch) -> None:
    users = [
        _user("c1", "Cliente", "role-client", "building-1"),
        _user("m1", "Comité", "role-committee", "building-1"),
        _user("r1", "Residente", "role-resident", "building-1"),
        _user("a1", "Administrador", "role-admin", "building-1"),
        _user("m2", "Otro comité", "role-committee", "building-2"),
        _user("mute", "Comité sin opinión", "role-mute", "building-1"),
    ]
    roles = [
        _role("role-client", "client"),
        _role("role-committee", "committee"),
        _role("role-resident", "resident"),
        _role("role-admin", "administrator"),
        _role("role-mute", "committee", can_comment=False),
    ]

    class Access:
        def list_users(self):
            return users

        def list_roles(self):
            return roles

    class Clients:
        def get_client(self, client_id: str):
            return SimpleNamespace(client_type="residential", client_type_id="residential")

    monkeypatch.setattr(
        "app.services.opinion_mention_people.SqlAccessRepository",
        lambda _db: Access(),
    )
    monkeypatch.setattr(
        "app.services.opinion_mention_people.SqlClientRepository",
        lambda _db: Clients(),
    )

    people = list_opinion_mention_people(object(), "building-1")
    assert [person.id for person in people] == ["c1", "m1"]


def test_mention_people_on_multifamily_keep_owner_manager_and_client(monkeypatch) -> None:
    users = [
        _user("o1", "Owner", "role-owner", "building-1"),
        _user("p1", "Manager", "role-manager", "building-1"),
        _user("c1", "Cliente", "role-client", "building-1"),
        _user("r1", "Residente", "role-resident", "building-1"),
        _user("o2", "Otro owner", "role-owner", "building-2"),
    ]
    roles = [
        _role("role-owner", "owner"),
        _role("role-manager", "property_manager"),
        _role("role-client", "client"),
        _role("role-resident", "resident"),
    ]

    class Access:
        def list_users(self):
            return users

        def list_roles(self):
            return roles

    class Clients:
        def get_client(self, client_id: str):
            return SimpleNamespace(client_type="multifamily", client_type_id="multifamily")

    monkeypatch.setattr(
        "app.services.opinion_mention_people.SqlAccessRepository",
        lambda _db: Access(),
    )
    monkeypatch.setattr(
        "app.services.opinion_mention_people.SqlClientRepository",
        lambda _db: Clients(),
    )

    people = list_opinion_mention_people(object(), "building-1")
    assert [person.id for person in people] == ["c1", "p1", "o1"]
