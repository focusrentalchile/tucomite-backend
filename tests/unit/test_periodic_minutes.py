"""Unit tests for multifamily monthly/annual minutes and due-date reminders."""

from datetime import date, datetime

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401  (registers every table)
from app.core.database import Base
from app.domain.periodic_minutes import (
    annual_code,
    monthly_code,
    previous_month,
    within_generation_window,
)
from app.domain.topics import CLOSED_STATUS_ID, DOING_STATUS_ID
from app.models.access import ClientModel, RoleModel, UserModel
from app.models.approvals import ApprovalModel
from app.models.notifications import NotificationModel
from app.models.periodic_minutes import PeriodicMinutesModel
from app.models.topic_due_reminders import TopicDueReminderModel
from app.models.topics import TopicModel
from app.repositories.topic_repository import SqlTopicRepository
from app.services import periodic_minutes_service, topic_due_reminder_service
from app.services.periodic_minutes_service import PeriodicMinutesService
from app.services.topic_due_reminder_service import TopicDueReminderService
from app.services.topic_service import ensure_topic_priorities, ensure_topic_statuses


def test_previous_month_and_codes() -> None:
    assert previous_month(date(2027, 1, 1)) == (2026, 12)
    assert previous_month(date(2026, 12, 1)) == (2026, 11)
    assert monthly_code(2026, 12, 7) == "MF-M-202612-007"
    assert annual_code(2026, 8) == "MF-Y-2026-008"


def test_generation_window_is_first_week_only() -> None:
    assert within_generation_window(date(2027, 1, 1))
    assert within_generation_window(date(2027, 1, 7))
    assert not within_generation_window(date(2026, 12, 21))


@pytest.fixture()
def session(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'minutes.db'}")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    ensure_topic_statuses(SqlTopicRepository(db))
    ensure_topic_priorities(db)
    db.add(ClientModel(id="mf-1", name="Edificio Norte", admin_user_id="owner-1", client_type_id="multifamily"))
    db.add(ClientModel(id="res-1", name="Condominio Sur", admin_user_id="x", client_type_id="residential"))
    db.add(RoleModel(id="role-owner", name="owner"))
    db.add(RoleModel(id="role-pm", name="property_manager"))
    db.add(RoleModel(id="role-res", name="resident"))
    for user_id, role_id in (("owner-1", "role-owner"), ("pm-1", "role-pm"), ("res-user", "role-res")):
        db.add(
            UserModel(
                id=user_id,
                full_name=user_id,
                email=f"{user_id}@example.com",
                password_hash="x",
                role_id=role_id,
                client_id="mf-1",
            ),
        )
    db.commit()
    sent: list[dict] = []

    def fake_emails(_session, recipients, **kwargs):
        sent.append({"to": [user.email for user in recipients], **kwargs})
        return len(recipients)

    monkeypatch.setattr(periodic_minutes_service, "send_notice_emails", fake_emails)
    monkeypatch.setattr(topic_due_reminder_service, "send_notice_emails", fake_emails)
    db.info["sent"] = sent
    try:
        yield db
    finally:
        db.close()


def _topic(db, topic_id: str, *, created: datetime, status_id: int, due: date | None, closed: datetime | None = None):
    db.add(
        TopicModel(
            id=topic_id,
            title=f"Tema {topic_id}",
            description="Detalle",
            category_key="expense",
            decision="",
            status_id=status_id,
            client_id="mf-1",
            due_date=due,
            created_at=created,
            closed_at=closed,
        ),
    )


def test_monthly_minutes_issued_once_with_number_code_and_pdf(session) -> None:
    _topic(session, "t1", created=datetime(2026, 11, 5, 10), status_id=DOING_STATUS_ID, due=date(2026, 11, 30))
    _topic(
        session,
        "t2",
        created=datetime(2026, 11, 8, 10),
        status_id=CLOSED_STATUS_ID,
        due=date(2026, 11, 20),
        closed=datetime(2026, 11, 25, 9),
    )
    _topic(session, "old", created=datetime(2026, 10, 1, 10), status_id=DOING_STATUS_ID, due=None)
    session.add(
        ApprovalModel(
            approval_id="a1",
            client_id="mf-1",
            category_id="expense",
            title="Tema t1",
            status="approved",
            topic_id="t1",
            created_at=datetime(2026, 11, 5, 10),
            updated_at=datetime(2026, 11, 6, 10),
        ),
    )
    session.commit()

    service = PeriodicMinutesService(session)
    assert service.issue_due_minutes(date(2026, 12, 1)) == 1
    assert service.issue_due_minutes(date(2026, 12, 2)) == 0

    rows = session.scalars(select(PeriodicMinutesModel)).all()
    assert len(rows) == 1
    minutes = rows[0]
    assert minutes.client_id == "mf-1"
    assert minutes.period_kind == "monthly"
    assert minutes.period_key == "2026-11"
    assert minutes.minutes_number == 1
    assert minutes.code == "MF-M-202611-001"
    assert minutes.title == "Acta mensual de noviembre de 2026"
    assert minutes.pdf_bytes.startswith(b"%PDF")
    assert "Temas registrados: 2" in minutes.summary
    assert "Aprobaciones del Owner: 1" in minutes.summary
    assert "Temas cerrados: 1" in minutes.summary

    notices = session.scalars(select(NotificationModel)).all()
    assert {notice.user_id for notice in notices} == {"owner-1", "pm-1"}
    assert {notice.kind for notice in notices} == {"periodic_minutes_issued"}
    assert session.info["sent"][0]["to"] == ["owner-1@example.com", "pm-1@example.com"]


def test_january_first_issues_december_and_annual(session) -> None:
    _topic(session, "t1", created=datetime(2026, 3, 5, 10), status_id=DOING_STATUS_ID, due=None)
    _topic(session, "t2", created=datetime(2026, 12, 5, 10), status_id=DOING_STATUS_ID, due=None)
    session.commit()

    assert PeriodicMinutesService(session).issue_due_minutes(date(2027, 1, 1)) == 2

    rows = session.scalars(select(PeriodicMinutesModel).order_by(PeriodicMinutesModel.minutes_number)).all()
    assert [(row.period_kind, row.period_key, row.minutes_number) for row in rows] == [
        ("monthly", "2026-12", 1),
        ("annual", "2026", 2),
    ]
    assert rows[1].code == "MF-Y-2026-002"
    assert "Temas registrados: 2" in rows[1].summary


def test_no_minutes_outside_first_week(session) -> None:
    assert PeriodicMinutesService(session).issue_due_minutes(date(2026, 12, 21)) == 0
    assert session.scalars(select(PeriodicMinutesModel)).all() == []


def test_due_reminder_notifies_owner_and_pm_once(session) -> None:
    _topic(session, "soon", created=datetime(2026, 12, 1), status_id=DOING_STATUS_ID, due=date(2026, 12, 23))
    _topic(session, "far", created=datetime(2026, 12, 1), status_id=DOING_STATUS_ID, due=date(2027, 1, 30))
    _topic(session, "overdue", created=datetime(2026, 11, 1), status_id=DOING_STATUS_ID, due=date(2026, 12, 1))
    _topic(
        session,
        "closed",
        created=datetime(2026, 12, 1),
        status_id=CLOSED_STATUS_ID,
        due=date(2026, 12, 22),
        closed=datetime(2026, 12, 10),
    )
    session.commit()

    service = TopicDueReminderService(session)
    assert service.send_due_reminders(date(2026, 12, 21)) == 1
    assert service.send_due_reminders(date(2026, 12, 22)) == 0

    notices = session.scalars(select(NotificationModel)).all()
    assert {notice.user_id for notice in notices} == {"owner-1", "pm-1"}
    assert all(notice.kind == "topic_due_soon" for notice in notices)
    assert all("23/12/2026" in notice.body for notice in notices)
    reminders = session.scalars(select(TopicDueReminderModel)).all()
    assert [row.topic_id for row in reminders] == ["soon"]
    assert len(session.info["sent"]) == 1
