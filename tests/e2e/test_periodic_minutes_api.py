"""End-to-end HTTP tests for multifamily periodic minutes."""

from fastapi.testclient import TestClient

from app.main import app
from tests.helpers.auth import login_as_super_admin

client = TestClient(app)


def test_periodic_minutes_require_sign_in() -> None:
    client.cookies.clear()
    assert client.get("/api/v1/periodic-minutes").status_code == 401


def test_periodic_minutes_are_multifamily_building_only() -> None:
    login_as_super_admin(client)
    # The platform super admin has no building, so the list is forbidden.
    assert client.get("/api/v1/periodic-minutes").status_code == 403
    assert client.get("/api/v1/periodic-minutes/unknown/pdf").status_code == 403
