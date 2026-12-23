"""Unit tests for multifamily Temas rules: defaults, delete rights, people, roles, exports."""

import zipfile
from datetime import datetime, timezone
from io import BytesIO

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.access_catalog import AccessCatalog
from app.core.database import Base
from app.domain.access import (
    DuplicateRoleName,
    ModuleDefinition,
    RoleInUse,
    RoleRecord,
    UnknownPermission,
    UserRecord,
)
from app.domain.multifamily_topics import can_delete_multifamily_topic, is_multifamily_topic_category
from app.domain.topics import TopicRecord
from app.models import access as access_models  # noqa: F401
from app.models import recurring_topics as recurring_models  # noqa: F401
from app.models import topic_categories as topic_category_models  # noqa: F401
from app.models import topics as topic_models  # noqa: F401
from app.models.topic_categories import TopicCategoryModel
from app.models.topics import TopicModel
from app.services.access_service import RoleService
from app.services.topic_category_service import DEFAULT_CATEGORIES, TopicCategoryService
from app.services.topic_export_service import TopicExportRow, export_pdf, export_xlsx
from app.services.topic_service import TopicService
from tests.support.memory_access_repository import InMemoryAccessRepository
from tests.support.memory_topic_repository import InMemoryTopicRepository


def _topic(creator: str | None) -> TopicRecord:
    return TopicRecord(
        id="topic-1",
        title="Bomba",
        description="Falla",
        category_key="repairs",
        attachment_name="",
        decision="",
        status_id=2,
        priority_id=2,
        created_by_user_id=creator,
    )


def test_owner_deletes_any_topic_and_others_only_their_own() -> None:
    assert can_delete_multifamily_topic(_topic("pm-1"), actor_user_id="owner-1", owner_user_id="owner-1")
    assert can_delete_multifamily_topic(_topic("pm-1"), actor_user_id="pm-1", owner_user_id="owner-1")
    assert not can_delete_multifamily_topic(_topic("owner-1"), actor_user_id="pm-1", owner_user_id="owner-1")
    assert not can_delete_multifamily_topic(_topic(None), actor_user_id="pm-1", owner_user_id="owner-1")


def test_new_default_ids_are_multifamily_categories() -> None:
    for category_id, _ in DEFAULT_CATEGORIES:
        assert is_multifamily_topic_category(category_id)
    assert [name for _, name in DEFAULT_CATEGORIES] == [
        "Infraestructura",
        "Reparaciones",
        "Mantenciones",
        "Gasto",
        "Rotación",
        "Cobranza",
        "Comercial",
        "Mejora",
    ]


def test_participants_are_deduplicated_and_kept_when_not_sent() -> None:
    service = TopicService(InMemoryTopicRepository())
    topic = service.create_topic(
        "Bomba",
        "Falla",
        "repairs",
        "",
        "",
        requires_voting=False,
        created_by_user_id="pm-1",
        participant_user_ids=["u-1", " u-1 ", "u-2", ""],
    )
    assert topic.participant_user_ids == ("u-1", "u-2")
    assert topic.created_by_user_id == "pm-1"
    kept = service.update_topic(topic.id, "Bomba", "Falla", "repairs", "", "", requires_voting=False)
    assert kept.participant_user_ids == ("u-1", "u-2")
    cleared = service.update_topic(
        topic.id, "Bomba", "Falla", "repairs", "", "", requires_voting=False, participant_user_ids=[],
    )
    assert cleared.participant_user_ids == ()


@pytest.fixture()
def session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'rules.db'}")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    try:
        yield db
    finally:
        db.close()


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _legacy_row(client_id: str, category_id: str, name: str, order: int) -> TopicCategoryModel:
    return TopicCategoryModel(
        client_id=client_id,
        category_id=category_id,
        name=name,
        sort_order=order,
        created_at=_now(),
        updated_at=_now(),
    )


def test_new_building_gets_the_eight_default_categories(session) -> None:
    items = TopicCategoryService(session).list_for_client("building-new")
    assert [item["name"] for item in items] == [name for _, name in DEFAULT_CATEGORIES]


def test_migration_renames_retires_unused_price_and_adds_missing(session) -> None:
    for order, (category_id, name) in enumerate(
        [("price", "Precio"), ("expense", "Gasto"), ("maintenance", "Mantención")],
    ):
        session.add(_legacy_row("building-a", category_id, name, order))
        session.add(_legacy_row("building-b", category_id, name, order))
    session.add(
        TopicModel(
            id="t-1",
            title="Precio luz",
            description="Alza",
            category_key="price",
            decision="",
            status_id=2,
            priority_id=2,
            client_id="building-b",
        ),
    )
    session.commit()
    service = TopicCategoryService(session)
    service.migrate_default_catalog()
    names_a = [item["name"] for item in service.list_for_client("building-a")]
    names_b = [item["name"] for item in service.list_for_client("building-b")]
    assert "Precio" not in names_a
    assert "Precio" in names_b
    assert "Mantenciones" in names_a and "Mantención" not in names_a
    for _, name in DEFAULT_CATEGORIES:
        assert name in names_a
    service.migrate_default_catalog()
    rows = session.scalars(
        select(TopicCategoryModel).where(TopicCategoryModel.client_id == "building-a"),
    ).all()
    assert len(rows) == len(DEFAULT_CATEGORIES) + 1


def _roles_service() -> tuple[RoleService, InMemoryAccessRepository]:
    catalog = AccessCatalog()
    catalog.register(ModuleDefinition(key="matters", functionalities=("create", "comment")))
    catalog.register(ModuleDefinition(key="users", functionalities=("view", "create")))
    repository = InMemoryAccessRepository()
    repository.add_role(
        RoleRecord(id="global-pm", name="property_manager", system=False, permissions=frozenset()),
    )
    return RoleService(repository, catalog), repository


def test_building_role_grants_only_whitelisted_permissions() -> None:
    service, _ = _roles_service()
    role = service.create_building_role("building-a", "Conserje", ["matters.comment"])
    assert role.client_id == "building-a"
    assert role.permissions == frozenset({"matters.comment"})
    with pytest.raises(UnknownPermission):
        service.create_building_role("building-a", "Jefe", ["users.create"])


def test_building_role_names_are_scoped_and_platform_names_reserved() -> None:
    service, _ = _roles_service()
    service.create_building_role("building-a", "Conserje", [])
    with pytest.raises(DuplicateRoleName):
        service.create_building_role("building-a", "conserje", [])
    with pytest.raises(DuplicateRoleName):
        service.create_building_role("building-a", "Property_Manager", [])
    service.create_building_role("building-b", "Conserje", [])
    names_a = {role.name for role in service.list_roles(client_id="building-a")}
    assert "Conserje" in names_a and "property_manager" in names_a
    assert len([role for role in service.list_roles(client_id="building-a") if role.name == "Conserje"]) == 1
    assert all(role.client_id is None for role in service.list_roles())


def test_building_role_in_use_cannot_be_deleted() -> None:
    service, repository = _roles_service()
    role = service.create_building_role("building-a", "Conserje", [])
    repository.add_user(
        UserRecord(
            id="u-1",
            full_name="Ana",
            email="ana@example.com",
            password_hash="x",
            role_id=role.id,
            client_id="building-a",
        ),
    )
    with pytest.raises(RoleInUse):
        service.delete_building_role("building-a", role.id)


def _row(title: str) -> TopicExportRow:
    return TopicExportRow(
        title=title,
        category="Reparaciones",
        subcategory="Bombas",
        status="En ejecución",
        priority="Alta",
        assignee="Ana",
        due_date="31-12-2026",
        created_by="Pedro",
        participants="Ana, Luis",
        created_at="23-12-2026",
        description="Cambiar <bomba> & revisar",
    )


def test_excel_export_is_a_valid_workbook_with_escaped_text() -> None:
    content = export_xlsx("Edificio Uno", [_row("Bomba"), _row("Portón")])
    with zipfile.ZipFile(BytesIO(content)) as archive:
        sheet = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "xl/styles.xml" in archive.namelist()
    assert "Cambiar &lt;bomba&gt; &amp; revisar" in sheet
    assert "Portón" in sheet
    assert 'state="frozen"' in sheet


def test_pdf_export_builds_single_and_group_documents() -> None:
    assert export_pdf("Edificio Uno", [_row("Bomba")]).startswith(b"%PDF")
    assert export_pdf("Edificio Uno", [_row("Bomba"), _row("Portón")]).startswith(b"%PDF")
