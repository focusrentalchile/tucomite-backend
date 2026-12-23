"""End-to-end HTTP tests for topics and votes on MySQL."""

from fastapi.testclient import TestClient

from app.main import app
from tests.helpers.auth import login_as_demo_admin, login_as_super_admin

client = TestClient(app)


def _ensure_actor_on_committee() -> str:
    login_as_super_admin(client)
    me = client.get("/api/v1/access/me")
    assert me.status_code == 200
    user_id = me.json()["id"]
    if me.json().get("is_committee_member"):
        return user_id
    added = client.post("/api/v1/committee/members", json={"user_id": user_id})
    assert added.status_code in {201, 409}
    return user_id


def test_non_member_cannot_create_a_topic() -> None:
    login_as_super_admin(client)
    me = client.get("/api/v1/access/me")
    assert me.status_code == 200
    user_id = me.json()["id"]
    if me.json().get("is_committee_member"):
        removed = client.delete(f"/api/v1/committee/members/{user_id}")
        assert removed.status_code == 204

    created = client.post(
        "/api/v1/topics",
        json={
            "title": "Solo ver",
            "description": "Sin comité.",
            "category_key": "security",
            "attachment_name": "",
            "decision": "¿Se puede?",
            "priority_id": 2,
        },
    )
    assert created.status_code == 403


def test_custom_poll_is_created_and_accepts_option_votes() -> None:
    _ensure_actor_on_committee()
    created = client.post(
        "/api/v1/topics",
        json={
            "title": "Pintura",
            "description": "Hay que elegir color.",
            "category_key": "maintenance",
            "attachment_name": "",
            "decision": "¿Qué color pintamos el hall?",
            "priority_id": 2,
            "vote_type": "custom",
            "vote_options": [
                {"label": "Azul"},
                {"label": "Verde"},
                {"label": "Blanco"},
            ],
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["vote_type"] == "custom"
    assert len(body["vote_options"]) == 3
    option_id = body["vote_options"][1]["id"]
    assert body["vote_options"][1]["label"] == "Verde"

    voted = client.post(f"/api/v1/topics/{body['id']}/votes", json={"choice": option_id})
    assert voted.status_code == 200
    assert voted.json()["vote"]["choice"] == option_id
    assert voted.json()["status_id"] == 2

    rejected = client.post(f"/api/v1/topics/{body['id']}/votes", json={"choice": "yes"})
    assert rejected.status_code in {400, 409, 422}


def test_vote_is_stored_and_moves_topic_to_waiting() -> None:
    _ensure_actor_on_committee()
    created = client.post(
        "/api/v1/topics",
        json={
            "title": "Luminarias",
            "description": "Están apagadas.",
            "category_key": "security",
            "attachment_name": "",
            "decision": "¿Pedimos cotizaciones?",
            "priority_id": 2,
        },
    )
    assert created.status_code == 201
    topic_id = created.json()["id"]
    assert created.json()["status_id"] == 1
    assert created.json()["priority_id"] == 2
    assert created.json()["votes"] == []

    voted = client.post(f"/api/v1/topics/{topic_id}/votes", json={"choice": "yes"})
    assert voted.status_code == 200
    body = voted.json()
    assert body["topic_id"] == topic_id
    assert body["status_id"] == 2
    assert body["vote"]["choice"] == "yes"
    assert body["vote"]["author_id"]
    assert body["vote"]["author_name"]

    listed = client.get("/api/v1/topics")
    assert listed.status_code == 200
    stored = next(item for item in listed.json()["items"] if item["id"] == topic_id)
    assert stored["status_id"] == 2
    assert len(stored["votes"]) == 1
    assert stored["votes"][0]["choice"] == "yes"

    changed = client.post(f"/api/v1/topics/{topic_id}/votes", json={"choice": "no"})
    assert changed.status_code == 409
    listed_again = client.get("/api/v1/topics")
    stored_again = next(item for item in listed_again.json()["items"] if item["id"] == topic_id)
    assert len(stored_again["votes"]) == 1
    assert stored_again["votes"][0]["choice"] == "yes"


def test_topic_update_move_and_delete_survive_reload() -> None:
    _ensure_actor_on_committee()
    created = client.post(
        "/api/v1/topics",
        json={
            "title": "Portón",
            "description": "No cierra bien.",
            "category_key": "security",
            "attachment_name": "",
            "decision": "¿Lo reparamos?",
            "priority_id": 1,
        },
    )
    assert created.status_code == 201
    topic_id = created.json()["id"]

    updated = client.patch(
        f"/api/v1/topics/{topic_id}",
        json={
            "title": "Portón principal",
            "description": "No cierra bien.",
            "category_key": "maintenance",
            "attachment_name": "",
            "decision": "¿Lo reparamos?",
            "priority_id": 3,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Portón principal"

    me = client.get("/api/v1/access/me")
    assert me.status_code == 200
    moved = client.patch(
        f"/api/v1/topics/{topic_id}/status",
        json={
            "status_id": 3,
            "assignee_user_id": me.json()["id"],
            "start_date": "2026-12-01",
            "due_date": "2026-12-31",
        },
    )
    assert moved.status_code == 200
    assert moved.json()["status_id"] == 3
    assert moved.json()["assignee_user_id"] == me.json()["id"]
    assert moved.json()["start_date"] == "2026-12-01"
    assert moved.json()["due_date"] == "2026-12-31"

    listed = client.get("/api/v1/topics")
    assert listed.status_code == 200
    stored = next(item for item in listed.json()["items"] if item["id"] == topic_id)
    assert stored["title"] == "Portón principal"
    assert stored["status_id"] == 3

    deleted = client.delete(f"/api/v1/topics/{topic_id}")
    assert deleted.status_code == 204
    listed_after = client.get("/api/v1/topics")
    assert all(item["id"] != topic_id for item in listed_after.json()["items"])


def test_opinion_is_stored_and_visible_to_everyone() -> None:
    _ensure_actor_on_committee()
    created = client.post(
        "/api/v1/topics",
        json={
            "title": "Ascensor",
            "description": "Hace ruido.",
            "category_key": "maintenance",
            "attachment_name": "",
            "decision": "¿Llamamos al técnico?",
            "priority_id": 2,
        },
    )
    assert created.status_code == 201
    topic_id = created.json()["id"]

    written = client.post(
        f"/api/v1/topics/{topic_id}/opinions",
        json={"body": "Hay que cotizar dos proveedores."},
    )
    assert written.status_code == 200
    assert written.json()["opinion"]["body"] == "Hay que cotizar dos proveedores."

    listed = client.get("/api/v1/topics")
    assert listed.status_code == 200
    stored = next(item for item in listed.json()["items"] if item["id"] == topic_id)
    assert len(stored["opinions"]) == 1
    assert stored["opinions"][0]["body"] == "Hay que cotizar dos proveedores."
    assert stored["opinions"][0]["author_name"]

    second = client.post(
        f"/api/v1/topics/{topic_id}/opinions",
        json={"body": "Mejor tres proveedores."},
    )
    assert second.status_code == 200
    listed_again = client.get("/api/v1/topics")
    stored_again = next(item for item in listed_again.json()["items"] if item["id"] == topic_id)
    assert len(stored_again["opinions"]) == 2
    assert [item["body"] for item in stored_again["opinions"]] == [
        "Hay que cotizar dos proveedores.",
        "Mejor tres proveedores.",
    ]


def test_opinions_seen_endpoint_stores_last_seen_and_own_opinions_are_never_unread() -> None:
    _ensure_actor_on_committee()
    created = client.post(
        "/api/v1/topics",
        json={
            "title": "Portón",
            "description": "No cierra bien.",
            "category_key": "maintenance",
            "attachment_name": "",
            "decision": "¿Lo reparamos?",
            "priority_id": 2,
        },
    )
    assert created.status_code == 201
    topic_id = created.json()["id"]
    written = client.post(f"/api/v1/topics/{topic_id}/opinions", json={"body": "Sí, hay que repararlo."})
    assert written.status_code == 200

    listed = client.get("/api/v1/topics")
    stored = next(item for item in listed.json()["items"] if item["id"] == topic_id)
    assert stored["unread_opinion_count"] == 0
    assert stored["opinions_last_seen_at"] is None
    assert stored["assign_ready"] is False

    seen = client.post(f"/api/v1/topics/{topic_id}/opinions/seen")
    assert seen.status_code == 200
    assert seen.json()["topic_id"] == topic_id
    assert seen.json()["last_seen_at"]

    listed_again = client.get("/api/v1/topics")
    stored_again = next(item for item in listed_again.json()["items"] if item["id"] == topic_id)
    assert stored_again["opinions_last_seen_at"] == seen.json()["last_seen_at"]
    assert client.post("/api/v1/topics/missing-topic/opinions/seen").status_code == 404


def test_assigning_building_admin_opens_support_task_with_same_priority() -> None:
    login_as_demo_admin(client)
    me = client.get("/api/v1/access/me")
    assert me.status_code == 200
    admin_id = me.json()["id"]
    if not me.json().get("is_committee_member"):
        login_as_super_admin(client)
        added = client.post("/api/v1/committee/members", json={"user_id": admin_id})
        assert added.status_code in {201, 409}
        login_as_demo_admin(client)

    created = client.post(
        "/api/v1/topics",
        json={
            "title": "Filtración en techo",
            "description": "Hay humedad en el hall.",
            "category_key": "maintenance",
            "attachment_name": "",
            "decision": "¿Contratamos reparación?",
            "priority_id": 1,
            "attachments": [
                {
                    "kind": "image",
                    "name": "humedad.jpg",
                    "url": "https://example.com/humedad.jpg",
                }
            ],
        },
    )
    assert created.status_code == 201
    topic_id = created.json()["id"]

    moved = client.patch(
        f"/api/v1/topics/{topic_id}/status",
        json={
            "status_id": 3,
            "assignee_user_id": admin_id,
            "start_date": "2026-11-01",
            "due_date": "2026-11-15",
        },
    )
    assert moved.status_code == 200
    assert moved.json()["status_id"] == 3

    # Building owner (client role) cannot open Gestión; staff verifies the auto ticket.
    login_as_super_admin(client)
    tickets = client.get("/api/v1/management/tasks")
    assert tickets.status_code == 200
    match = next(
        (item for item in tickets.json()["items"] if item.get("topic_id") == topic_id),
        None,
    )
    assert match is not None
    assert match["status"] == "todo"
    assert match["priority_id"] == 1
    assert match["subject"] == "Filtración en techo"
    assert match["due_date"] == "2026-11-15"
    assert match["assignee_user_id"] == admin_id
    assert len(match.get("attachments") or []) == 1
    assert match["attachments"][0]["kind"] == "image"
    assert match["attachments"][0]["name"] == "humedad.jpg"
    assert match["attachments"][0]["url"] == "https://example.com/humedad.jpg"


def test_assigning_administrator_role_opens_gestion_task() -> None:
    """When the assignee has the administrator role, Gestión gets a card automatically."""
    import uuid

    from tests.helpers.platform_accounts import SEED_PASSWORD

    login_as_demo_admin(client)
    roles = client.get("/api/v1/roles")
    assert roles.status_code == 200
    admin_role = next(item for item in roles.json()["items"] if item["name"] == "administrator")
    email = f"asignee.admin.{uuid.uuid4().hex[:8]}@tucomite.local"
    created_user = client.post(
        "/api/v1/users",
        json={
            "full_name": "Administrador asignado",
            "email": email,
            "password": SEED_PASSWORD,
            "role_id": admin_role["id"],
        },
    )
    assert created_user.status_code == 201, created_user.text
    assignee_id = created_user.json()["id"]

    me = client.get("/api/v1/access/me")
    assert me.status_code == 200
    if not me.json().get("is_committee_member"):
        login_as_super_admin(client)
        added = client.post("/api/v1/committee/members", json={"user_id": me.json()["id"]})
        assert added.status_code in {201, 409}
        login_as_demo_admin(client)

    created = client.post(
        "/api/v1/topics",
        json={
            "title": "Cámaras exteriores",
            "description": "Falta cobertura en el estacionamiento.",
            "category_key": "security",
            "attachment_name": "",
            "decision": "¿Instalamos más cámaras?",
            "priority_id": 3,
        },
    )
    assert created.status_code == 201
    topic_id = created.json()["id"]

    moved = client.patch(
        f"/api/v1/topics/{topic_id}/status",
        json={
            "status_id": 3,
            "assignee_user_id": assignee_id,
            "start_date": "2026-11-01",
            "due_date": "2026-11-30",
        },
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["status_id"] == 3
    assert moved.json()["assignee_user_id"] == assignee_id

    signed = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": SEED_PASSWORD},
    )
    assert signed.status_code == 200, signed.text
    tickets = client.get("/api/v1/management/tasks")
    assert tickets.status_code == 200
    match = next(
        (item for item in tickets.json()["items"] if item.get("topic_id") == topic_id),
        None,
    )
    assert match is not None
    assert match["status"] == "todo"
    assert match["priority_id"] == 3
    assert match["subject"] == "Cámaras exteriores"
    assert match["assignee_user_id"] == assignee_id


def test_completion_requires_quorum_before_close() -> None:
    from tests.helpers.platform_accounts import SEED_PASSWORD

    def login(email: str) -> None:
        response = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": SEED_PASSWORD},
        )
        assert response.status_code == 200, response.text

    login("comite@demo.tucomite.local")
    me = client.get("/api/v1/access/me")
    assert me.status_code == 200
    assignee_id = me.json()["id"]

    created = client.post(
        "/api/v1/topics",
        json={
            "title": "Pintura hall",
            "description": "Hay que pintar.",
            "category_key": "maintenance",
            "attachment_name": "",
            "decision": "¿Contratamos pintor?",
            "priority_id": 2,
        },
    )
    assert created.status_code == 201
    topic_id = created.json()["id"]

    moved = client.patch(
        f"/api/v1/topics/{topic_id}/status",
        json={
            "status_id": 3,
            "assignee_user_id": assignee_id,
            "start_date": "2026-11-01",
            "due_date": "2026-11-20",
        },
    )
    assert moved.status_code == 200

    blocked = client.patch(f"/api/v1/topics/{topic_id}/status", json={"status_id": 4})
    assert blocked.status_code == 409

    login("comite2@demo.tucomite.local")
    forbidden = client.post(
        f"/api/v1/topics/{topic_id}/completion",
        json={
            "note": "No soy el encargado.",
            "attachments": [],
        },
    )
    assert forbidden.status_code == 403

    login("comite@demo.tucomite.local")
    completed = client.post(
        f"/api/v1/topics/{topic_id}/completion",
        json={
            "note": "Ya se pintó el hall.",
            "attachments": [
                {"kind": "image", "name": "hall.jpg", "url": "data:image/jpeg;base64,abc"},
            ],
        },
    )
    assert completed.status_code == 200
    assert completed.json()["topic"]["completion_note"] == "Ya se pintó el hall."
    assert len(completed.json()["topic"]["completion_attachments"]) == 1

    still_blocked = client.patch(f"/api/v1/topics/{topic_id}/status", json={"status_id": 4})
    assert still_blocked.status_code == 409

    first = client.post(f"/api/v1/topics/{topic_id}/confirmations")
    assert first.status_code == 200

    login("comite2@demo.tucomite.local")
    second = client.post(f"/api/v1/topics/{topic_id}/confirmations")
    assert second.status_code == 200

    login("comite@demo.tucomite.local")
    closed = client.patch(f"/api/v1/topics/{topic_id}/status", json={"status_id": 4})
    assert closed.status_code == 200
    assert closed.json()["status_id"] == 4


def test_multifamily_owner_created_topic_is_auto_accepted() -> None:
    import uuid

    login_as_super_admin(client)
    owner_email = f"owner.{uuid.uuid4().hex[:8]}@tucomite.local"
    created_client = client.post(
        "/api/v1/clients",
        json={
            "name": f"Edificio Multi {uuid.uuid4().hex[:6]}",
            "email": owner_email,
            "password": "secreto-1",
            "responsible_rut": "12.345.678-5",
            "building_rut": "76.123.456-0",
            "client_type_id": "multifamily",
            "license_starts_at": "2026-01-01",
            "license_ends_at": "2027-12-31",
        },
    )
    assert created_client.status_code == 201, created_client.text
    client.post("/api/v1/auth/logout")

    signed = client.post(
        "/api/v1/auth/login",
        json={"email": owner_email, "password": "secreto-1"},
    )
    assert signed.status_code == 200, signed.text

    created = client.post(
        "/api/v1/topics",
        json={
            "title": "Mantención caldera",
            "description": "Revisar caldera.",
            "category_id": "maintenance",
            "attachment_name": "",
            "priority_id": 2,
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    # Born accepted: En ejecución (3), never Esperando decisión (2); due_date optional.
    assert body["status_id"] == 3
    assert not body.get("due_date")

    approvals = client.get("/api/v1/approvals")
    assert approvals.status_code == 200, approvals.text
    linked = [item for item in approvals.json()["items"] if item["topic_id"] == body["id"]]
    assert len(linked) == 1
    assert linked[0]["status"] == "approved"
