"""End-to-end HTTP tests for session login and platform clients."""

import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services.access_bootstrap import DEMO_CLIENT_NAME
from tests.helpers.auth import login_as_demo_admin, login_as_super_admin
from tests.helpers.platform_accounts import DEMO_ADMIN_EMAIL, SEED_PASSWORD, SUPER_ADMIN_EMAIL

client = TestClient(app)


def test_super_admin_enters_user_session_without_killing_other_cookies() -> None:
    """Entering a session only rewrites this TestClient cookie, not a parallel one."""
    user_browser = TestClient(app)
    login_as_demo_admin(user_browser)
    before = user_browser.get("/api/v1/auth/session")
    assert before.status_code == 200
    demo_email = before.json()["email"]
    demo_id = before.json()["id"]

    admin_browser = TestClient(app)
    login_as_super_admin(admin_browser)
    entered = admin_browser.post("/api/v1/auth/enter-session", json={"user_id": demo_id})
    assert entered.status_code == 200, entered.text
    assert entered.json()["email"] == demo_email
    assert entered.json()["is_super_admin"] is False
    assert entered.json()["impersonator_id"]

    # The person's own browser session stays intact.
    still = user_browser.get("/api/v1/auth/session")
    assert still.status_code == 200
    assert still.json()["id"] == demo_id

    exited = admin_browser.post("/api/v1/auth/exit-session")
    assert exited.status_code == 200, exited.text
    assert exited.json()["is_super_admin"] is True
    assert exited.json().get("impersonator_id") in (None, "")


def test_ghost_session_cannot_clear_notification_bells() -> None:
    """Entered sessions are read-only for mark-read so the real person keeps campanitas."""
    admin_browser = TestClient(app)
    login_as_super_admin(admin_browser)
    users = admin_browser.get("/api/v1/users")
    assert users.status_code == 200
    target = next(
        (item for item in users.json()["items"] if item.get("email") == DEMO_ADMIN_EMAIL),
        None,
    )
    assert target is not None
    entered = admin_browser.post("/api/v1/auth/enter-session", json={"user_id": target["id"]})
    assert entered.status_code == 200, entered.text
    blocked = admin_browser.post("/api/v1/notifications/read-all")
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "impersonation_read_only"


def test_login_rejects_bad_password_and_accepts_seeded_accounts() -> None:
    rejected = client.post(
        "/api/v1/auth/login",
        json={"email": SUPER_ADMIN_EMAIL, "password": "wrong-password"},
    )
    assert rejected.status_code == 401

    login_as_super_admin(client)
    session = client.get("/api/v1/auth/session")
    assert session.status_code == 200
    assert session.json()["email"] == SUPER_ADMIN_EMAIL
    assert session.json()["is_super_admin"] is True

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 204
    assert client.get("/api/v1/auth/session").status_code == 401


def test_super_admin_lists_demo_client_and_can_create_another() -> None:
    login_as_super_admin(client)
    listed = client.get("/api/v1/clients")
    assert listed.status_code == 200
    names = {item["name"] for item in listed.json()["items"]}
    assert DEMO_CLIENT_NAME in names

    created = client.post(
        "/api/v1/clients",
        json={
            "name": f"Cliente {uuid.uuid4().hex[:6]}",
            "email": f"admin.{uuid.uuid4().hex[:8]}@demo.local",
            "password": SEED_PASSWORD,
            "address": "Av. Providencia 123",
            "responsible_name": "María López",
            "license_starts_at": "2026-01-01",
            "license_ends_at": "2027-01-01",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["admin_email"].endswith("@demo.local")
    assert body["address"] == "Av. Providencia 123"
    assert body["responsible_name"] == "María López"
    assert body["license_starts_at"] == "2026-01-01"
    assert body["license_ends_at"] == "2027-01-01"

    client_id = body["id"]
    roles = {item["name"]: item["id"] for item in client.get("/api/v1/roles").json()["items"]}
    assert "administrator" in roles
    assert "committee" in roles
    users = client.get("/api/v1/users")
    assert users.status_code == 200
    building_users = [item for item in users.json()["items"] if item.get("client_id") == client_id]
    assert any(item["role_id"] == roles["client"] for item in building_users)
    assert not any(item["role_id"] == roles["administrator"] for item in building_users)
    assert not any(item["email"].startswith("administrador.") for item in building_users)
    updated = client.put(
        f"/api/v1/clients/{client_id}",
        json={
            "name": body["name"],
            "email": body["admin_email"],
            "address": "Los Leones 456",
            "responsible_name": "Pedro Soto",
            "license_starts_at": "2026-02-01",
            "license_ends_at": "2027-02-01",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["license_starts_at"] == "2026-02-01"
    assert updated.json()["address"] == "Los Leones 456"
    assert updated.json()["responsible_name"] == "Pedro Soto"

    removed = client.delete(f"/api/v1/clients/{client_id}")
    assert removed.status_code == 204
    listed_again = client.get("/api/v1/clients")
    assert client_id not in {item["id"] for item in listed_again.json()["items"]}


def test_super_admin_can_recreate_client_with_same_email_after_delete() -> None:
    login_as_super_admin(client)
    email = f"reuse.{uuid.uuid4().hex[:8]}@demo.local"
    payload = {
        "name": f"Reuso {uuid.uuid4().hex[:6]}",
        "email": email,
        "password": SEED_PASSWORD,
        "address": "Calle Reuso 1",
        "responsible_name": "Cliente Reuso",
        "license_starts_at": "2026-01-01",
        "license_ends_at": "2027-01-01",
    }
    created = client.post("/api/v1/clients", json=payload)
    assert created.status_code == 201
    client_id = created.json()["id"]

    removed = client.delete(f"/api/v1/clients/{client_id}")
    assert removed.status_code == 204

    again = client.post(
        "/api/v1/clients",
        json={
            **payload,
            "name": f"Reuso Nuevo {uuid.uuid4().hex[:6]}",
        },
    )
    assert again.status_code == 201
    assert again.json()["admin_email"] == email
    assert again.json()["id"] != client_id


def test_public_register_requires_email_activation() -> None:
    payload = {
        "name": f"Registro {uuid.uuid4().hex[:6]}",
        "email": f"registro.{uuid.uuid4().hex[:8]}@demo.local",
        "password": SEED_PASSWORD,
        "address": "Av. Apoquindo 100",
        "responsible_name": "Ana Ruiz",
        "license_starts_at": "2026-01-01",
        "license_ends_at": "2027-01-01",
    }
    created = client.post("/api/v1/clients/register", json=payload)
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == payload["name"]
    assert body["admin_email"] == payload["email"]
    assert body["address"] == payload["address"]
    assert body["responsible_name"] == payload["responsible_name"]
    assert "email_sent" in body

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": payload["email"], "password": payload["password"]},
    )
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "account_inactive"

    from app.core.database import SessionLocal
    from app.models.access import UserModel

    db = SessionLocal()
    try:
        owner = db.query(UserModel).filter(UserModel.email == payload["email"]).one()
        token = owner.activation_token
    finally:
        db.close()
    assert token

    activated = client.post("/api/v1/auth/activate", json={"token": token})
    assert activated.status_code == 200
    assert activated.json()["email"] == payload["email"]
    assert activated.json()["must_change_password"] is False

    session = client.get("/api/v1/auth/session")
    assert session.status_code == 200
    assert session.json()["email"] == payload["email"]


def test_admin_created_client_must_change_temporary_password() -> None:
    login_as_super_admin(client)
    email = f"temp.{uuid.uuid4().hex[:8]}@demo.local"
    created = client.post(
        "/api/v1/clients",
        json={
            "name": f"Temp {uuid.uuid4().hex[:6]}",
            "email": email,
            "password": SEED_PASSWORD,
            "address": "Calle 1",
            "responsible_name": "Temporal",
            "license_starts_at": "2026-01-01",
            "license_ends_at": "2027-01-01",
        },
    )
    assert created.status_code == 201

    client.post("/api/v1/auth/logout")
    signed_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": SEED_PASSWORD},
    )
    assert signed_in.status_code == 200
    assert signed_in.json()["must_change_password"] is True

    changed = client.post(
        "/api/v1/auth/change-password",
        json={"password": "nuevaClave9", "password_confirm": "nuevaClave9"},
    )
    assert changed.status_code == 200
    assert changed.json()["must_change_password"] is False

    client.post("/api/v1/auth/logout")
    again = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "nuevaClave9"},
    )
    assert again.status_code == 200
    assert again.json()["must_change_password"] is False


def test_demo_admin_cannot_list_clients() -> None:
    login_as_demo_admin(client)
    me = client.get("/api/v1/access/me")
    assert me.status_code == 200
    assert me.json()["email"] == DEMO_ADMIN_EMAIL
    assert me.json()["is_super_admin"] is False

    forbidden = client.get("/api/v1/clients")
    assert forbidden.status_code == 403


def test_demo_building_users_exist_for_starter_roles() -> None:
    login_as_demo_admin(client)
    roles = {item["name"]: item["id"] for item in client.get("/api/v1/roles").json()["items"]}
    users = client.get("/api/v1/users")
    assert users.status_code == 200
    by_email = {item["email"]: item for item in users.json()["items"]}
    assert by_email["administrador@demo.tucomite.local"]["role_id"] == roles["administrator"]
    assert by_email["comite@demo.tucomite.local"]["role_id"] == roles["committee"]
    assert by_email["comite2@demo.tucomite.local"]["role_id"] == roles["committee"]
    assert by_email["comite3@demo.tucomite.local"]["role_id"] == roles["committee"]
    assert by_email["mayordomo@demo.tucomite.local"]["role_id"] == roles["caretaker"]
    assert by_email["residente@demo.tucomite.local"]["role_id"] == roles["resident"]
    assert "resident" in roles


def test_password_recovery_flow_is_one_time() -> None:
    email = f"recover.{uuid.uuid4().hex[:8]}@demo.local"
    login_as_super_admin(client)
    created = client.post(
        "/api/v1/clients",
        json={
            "name": f"Recover {uuid.uuid4().hex[:6]}",
            "email": email,
            "password": SEED_PASSWORD,
            "address": "Calle 2",
            "responsible_name": "Recover User",
            "license_starts_at": "2026-01-01",
            "license_ends_at": "2027-01-01",
        },
    )
    assert created.status_code == 201
    client.post("/api/v1/auth/logout")

    # Admin-created clients must change password first; clear that flag for this flow.
    from app.core.database import SessionLocal
    from app.models.access import UserModel
    from dataclasses import replace
    from app.repositories.access_repository import SqlAccessRepository

    db = SessionLocal()
    try:
        access = SqlAccessRepository(db)
        user = access.get_user_by_email(email)
        assert user is not None
        access.save_user(replace(user, must_change_password=False))
        db.commit()
    finally:
        db.close()

    unknown = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert unknown.status_code == 204

    with patch(
        "app.api.v1.endpoints.auth.send_password_reset_email",
        return_value=type("R", (), {"sent": True, "error": ""})(),
    ):
        requested = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert requested.status_code == 204

    db = SessionLocal()
    try:
        row = db.query(UserModel).filter(UserModel.email == email).one()
        token = row.password_reset_token
    finally:
        db.close()
    assert token

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "password": "claveNueva9", "password_confirm": "claveNueva9"},
    )
    assert reset.status_code == 204

    reuse = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "password": "otraClave9", "password_confirm": "otraClave9"},
    )
    assert reuse.status_code == 404
    assert reuse.json()["detail"] == "invalid_reset_token"

    old = client.post("/api/v1/auth/login", json={"email": email, "password": SEED_PASSWORD})
    assert old.status_code == 401
    fresh = client.post("/api/v1/auth/login", json={"email": email, "password": "claveNueva9"})
    assert fresh.status_code == 200

