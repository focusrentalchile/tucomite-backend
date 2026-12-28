"""Opinion @mentions list only committee members and the client of one building."""

from fastapi.testclient import TestClient

from app.main import app
from tests.helpers.auth import login_as_demo_admin

client = TestClient(app)

MENTION_ROLES = {"committee", "client", "owner", "property_manager"}


def test_building_client_lists_only_opinion_mention_people() -> None:
    login_as_demo_admin(client)
    me = client.get("/api/v1/access/me")
    assert me.status_code == 200
    client_id = me.json()["client_id"]
    listed = client.get("/api/v1/topics/mention-people")
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert isinstance(items, list)
    assert items
    for person in items:
        assert person["client_id"] == client_id
        assert person["role_key"] in MENTION_ROLES
        assert person["full_name"]
        assert person["email"]
