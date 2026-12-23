"""Unit tests for multifamily recurring topic schedules and generation."""

from datetime import date

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.domain.recurring_topics import next_occurrence
from app.models import recurring_topics as recurring_models  # noqa: F401
from app.models import topics as topic_models  # noqa: F401
from app.models import approvals as approval_models  # noqa: F401
from app.models import approval_categories as approval_category_models  # noqa: F401
from app.models import periods as period_models  # noqa: F401
from app.models import access as access_models  # noqa: F401
from app.models import client_types as client_type_models  # noqa: F401
from app.models.access import ClientModel
from app.models.approvals import ApprovalModel
from app.models.recurring_topics import RecurringTopicOccurrenceModel
from app.models.topics import TopicModel
from app.services.recurring_topic_service import RecurringTopicService
from app.services.topic_service import ensure_topic_priorities, ensure_topic_statuses
from app.repositories.topic_repository import SqlTopicRepository


def test_weekly_monday_after_monday_is_next_monday() -> None:
    assert next_occurrence(date(2026, 12, 21), "weekly", weekday=0) == date(2026, 12, 28)


def test_weekly_monday_after_wednesday_is_next_monday() -> None:
    assert next_occurrence(date(2026, 12, 23), "weekly", weekday=0) == date(2026, 12, 28)


def test_daily_and_monthly_occurrences() -> None:
    assert next_occurrence(date(2026, 12, 21), "daily") == date(2026, 12, 22)
    assert next_occurrence(date(2026, 1, 31), "monthly", month_day=31) == date(2026, 2, 28)
    assert next_occurrence(date(2026, 12, 21), "monthly", month_day=21) == date(2027, 1, 21)


@pytest.fixture()
def session(tmp_path):
    # File database: attachment checks inspect the schema on a second connection.
    engine = create_engine(f"sqlite:///{tmp_path / 'recurring.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    db = factory()
    ensure_topic_statuses(SqlTopicRepository(db))
    ensure_topic_priorities(db)
    db.commit()
    try:
        yield db
    finally:
        db.close()


def test_recurring_rule_generates_copy_with_shifted_due_date(session) -> None:
    service = RecurringTopicService(session)
    rule = service.create_from_topic(
        client_id="building-1",
        source_topic_id="source-1",
        title="Informe semanal",
        description="Mismo contenido",
        category_id="expense",
        attachment_name="foto.png",
        attachments=[{"kind": "image", "name": "foto.png", "url": "data:image/png;base64,abc"}],
        due_date="2026-12-24",
        frequency="weekly",
        weekday=0,
        created_by_user_id="user-1",
        today=date(2026, 12, 21),
    )
    assert rule.next_run_on == date(2026, 12, 28)

    created = service.generate_due(today=date(2026, 12, 28))
    assert created == 1
    copies = session.scalars(select(TopicModel).where(TopicModel.title == "Informe semanal")).all()
    assert len(copies) == 1
    assert copies[0].due_date == date(2026, 12, 31)
    assert copies[0].description == "Mismo contenido"

    # Running again on the same day must not duplicate the occurrence.
    assert service.generate_due(today=date(2026, 12, 28)) == 0
    occurrences = session.scalars(select(RecurringTopicOccurrenceModel)).all()
    assert len(occurrences) == 1
    session.refresh(rule)
    assert rule.next_run_on == date(2027, 1, 4)


def test_owner_created_rule_generates_auto_approved_copy(session) -> None:
    session.add(
        ClientModel(
            id="building-1",
            name="Edificio",
            admin_user_id="user-1",
            client_type_id="multifamily",
        )
    )
    session.commit()
    service = RecurringTopicService(session)
    rule = service.create_from_topic(
        client_id="building-1",
        source_topic_id="source-1",
        title="Informe mensual",
        description="Mismo contenido",
        category_id="maintenance",
        attachment_name="",
        attachments=[],
        due_date=None,
        frequency="monthly",
        weekday=None,
        created_by_user_id="user-1",
        today=date(2026, 12, 21),
    )

    assert service.generate_due(today=rule.next_run_on) == 1

    copies = session.scalars(
        select(TopicModel).where(TopicModel.title == "Informe mensual")
    ).all()
    assert len(copies) == 1
    # Owner-created: born in En ejecución (3), never Esperando decisión (2).
    assert copies[0].status_id == 3
    approvals = session.scalars(select(ApprovalModel)).all()
    assert len(approvals) == 1
    assert approvals[0].status == "approved"
    assert approvals[0].topic_id == copies[0].id


def test_future_start_date_sets_first_generated_occurrence(session) -> None:
    service = RecurringTopicService(session)
    rule = service.create_from_topic(
        client_id="building-1",
        source_topic_id="source-1",
        title="Informe diario",
        description="Mismo contenido",
        category_id="expense",
        attachment_name="",
        attachments=[],
        due_date="2026-12-24",
        frequency="daily",
        weekday=None,
        start_on="2026-12-25",
        created_by_user_id="user-1",
        today=date(2026, 12, 21),
    )
    assert rule.anchor_date == date(2026, 12, 25)
    assert rule.next_run_on == date(2026, 12, 25)
    assert service.generate_due(today=date(2026, 12, 24)) == 0
    assert service.generate_due(today=date(2026, 12, 25)) == 1

    updated = service.update(
        rule.recurring_id,
        client_id="building-1",
        title="Informe diario",
        description="Mismo contenido",
        category_id="expense",
        attachment_name="",
        due_date="2026-12-24",
        frequency="weekly",
        weekday=0,
        attachments=None,
        start_on="2026-12-28",
        today=date(2026, 12, 21),
    )
    assert updated["start_on"] == "2026-12-28"
    session.refresh(rule)
    assert rule.next_run_on == date(2026, 12, 28)


def test_edit_and_delete_recurring_topic(session) -> None:
    service = RecurringTopicService(session)
    rule = service.create_from_topic(
        client_id="building-1",
        source_topic_id="source-1",
        title="Cobranza",
        description="Recordatorio",
        category_id="collection",
        attachment_name="",
        attachments=[],
        due_date="2026-12-22",
        frequency="daily",
        weekday=None,
        created_by_user_id="user-1",
        today=date(2026, 12, 21),
    )
    updated = service.update(
        rule.recurring_id,
        client_id="building-1",
        title="Cobranza mensual",
        description="Recordatorio actualizado",
        category_id="collection",
        attachment_name="",
        due_date="2026-12-22",
        frequency="weekly",
        weekday=2,
        attachments=None,
        today=date(2026, 12, 21),
    )
    assert isinstance(rule.recurring_id, int)
    assert rule.recurring_id >= 1
    assert updated["recurring_id"] == rule.recurring_id
    assert "recurring_topic_id" not in updated
    assert updated["title"] == "Cobranza mensual"
    assert updated["frequency"] == "weekly"
    assert updated["weekday"] == 2

    service.delete(rule.recurring_id, client_id="building-1")
    assert service.list_for_client("building-1") == []
    assert service.generate_due(today=date(2027, 1, 10)) == 0
