"""End-to-end HTTP tests for multifamily topic categories and subcategories."""

import uuid

from fastapi.testclient import TestClient

from app.main import app
from tests.helpers.auth import login_as_super_admin

client = TestClient(app)


def _sign_in_new_owner(client_type_id: str = "multifamily") -> None:
    login_as_super_admin(client)
    owner_email = f"owner.{uuid.uuid4().hex[:8]}@tucomite.local"
    created = client.post(
        "/api/v1/clients",
        json={
            "name": f"Edificio Categorias {uuid.uuid4().hex[:6]}",
            "email": owner_email,
            "password": "secreto-1",
            "responsible_rut": "12.345.678-5",
            "building_rut": "76.123.456-0",
            "client_type_id": client_type_id,
            "license_starts_at": "2026-01-01",
            "license_ends_at": "2027-12-31",
        },
    )
    assert created.status_code == 201, created.text
    client.post("/api/v1/auth/logout")
    signed = client.post(
        "/api/v1/auth/login",
        json={"email": owner_email, "password": "secreto-1"},
    )
    assert signed.status_code == 200, signed.text


def test_new_building_starts_with_the_default_categories() -> None:
    _sign_in_new_owner()
    listed = client.get("/api/v1/topic-categories")
    assert listed.status_code == 200, listed.text
    ids = [item["category_id"] for item in listed.json()["items"]]
    assert ids == ["price", "expense", "collection", "rotation", "maintenance"]
    names = [item["name"] for item in listed.json()["items"]]
    assert names[-1] == "Mantención"


def test_category_crud_with_subcategories_reaches_topics() -> None:
    _sign_in_new_owner()
    created = client.post("/api/v1/topic-categories", json={"name": "Seguridad"})
    assert created.status_code == 201, created.text
    category_id = created.json()["category_id"]
    assert category_id.startswith("mf_")

    duplicate = client.post("/api/v1/topic-categories", json={"name": "seguridad"})
    assert duplicate.status_code == 409

    renamed = client.patch(f"/api/v1/topic-categories/{category_id}", json={"name": "Seguridad y accesos"})
    assert renamed.status_code == 204

    sub = client.post(f"/api/v1/topic-categories/{category_id}/subcategories", json={"name": "Cámaras"})
    assert sub.status_code == 201, sub.text
    subcategory_id = sub.json()["subcategory_id"]

    topic = client.post(
        "/api/v1/topics",
        json={
            "title": "Cambiar cámara del hall",
            "description": "La cámara no graba.",
            "category_id": category_id,
            "subcategory_id": subcategory_id,
            "attachment_name": "",
            "priority_id": 1,
        },
    )
    assert topic.status_code == 201, topic.text
    body = topic.json()
    assert body["category_id"] == category_id
    assert body["subcategory_id"] == subcategory_id
    assert body["requires_voting"] is False

    in_use = client.delete(f"/api/v1/topic-subcategories/{subcategory_id}")
    assert in_use.status_code == 409
    category_in_use = client.delete(f"/api/v1/topic-categories/{category_id}")
    assert category_in_use.status_code == 409

    listed = client.get("/api/v1/topic-categories").json()["items"]
    mine = next(item for item in listed if item["category_id"] == category_id)
    assert mine["name"] == "Seguridad y accesos"
    assert mine["subcategories"] == [{"subcategory_id": subcategory_id, "name": "Cámaras"}]


def test_topic_rejects_subcategory_from_another_category() -> None:
    _sign_in_new_owner()
    sub = client.post("/api/v1/topic-categories/price/subcategories", json={"name": "Arriendo"})
    assert sub.status_code == 201, sub.text
    topic = client.post(
        "/api/v1/topics",
        json={
            "title": "Gasto común",
            "description": "Cobro de agua.",
            "category_id": "expense",
            "subcategory_id": sub.json()["subcategory_id"],
            "attachment_name": "",
            "priority_id": 2,
        },
    )
    assert topic.status_code == 422


def test_unused_category_and_subcategory_can_be_deleted() -> None:
    _sign_in_new_owner()
    sub = client.post("/api/v1/topic-categories/rotation/subcategories", json={"name": "Salida"})
    assert sub.status_code == 201
    assert client.delete(f"/api/v1/topic-subcategories/{sub.json()['subcategory_id']}").status_code == 204
    assert client.delete("/api/v1/topic-categories/rotation").status_code == 204
    ids = [item["category_id"] for item in client.get("/api/v1/topic-categories").json()["items"]]
    assert "rotation" not in ids
