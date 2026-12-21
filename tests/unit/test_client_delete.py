"""Unit tests for deleting a client together with all its users and dependencies."""

from datetime import date, datetime

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.models.access import ClientModel, RoleModel, UserModel
from app.models.approvals import ApprovalModel
from app.models.periodic_minutes import PeriodicMinutesModel
from app.models.recurring_topics import RecurringTopicModel
from app.models.topic_due_reminders import TopicDueReminderModel
from app.repositories.access_repository import SqlAccessRepository
from app.repositories.client_purge import purge_orphaned_client_users
from app.repositories.client_repository import SqlClientRepository
from app.services.client_service import ClientService


@pytest.fixture()
def session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'client_delete.db'}")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(RoleModel(id="role-sys", name="super_admin", is_system=True))
    db.add(RoleModel(id="role-owner", name="owner", is_system=False))
    db.add(RoleModel(id="role-pm", name="property_manager", is_system=False))
    db.add(
        UserModel(
            id="super-1",
            full_name="Super Admin",
            email="super@tucomite.cl",
            password_hash="x",
            role_id="role-sys",
            client_id=None,
        ),
    )
    db.commit()
    try:
        yield db
    finally:
        db.close()


def test_delete_client_removes_all_users_and_multifamily_rows(session) -> None:
    session.add(
        ClientModel(
            id="c-1",
            name="Edificio Uno",
            admin_user_id="owner-1",
            client_type_id="multifamily",
        ),
    )
    session.add(
        UserModel(
            id="owner-1",
            full_name="Owner Uno",
            email="owner1@example.com",
            password_hash="x",
            role_id="role-owner",
            client_id="c-1",
        ),
    )
    session.add(
        UserModel(
            id="pm-1",
            full_name="PM Uno",
            email="pm1@example.com",
            password_hash="x",
            role_id="role-pm",
            client_id="c-1",
        ),
    )
    now = datetime(2026, 12, 21, 10, 0)
    session.add(
        ApprovalModel(
            approval_id="a1",
            client_id="c-1",
            category_id="expense",
            title="Aprobación",
            status="pending",
            created_at=now,
            updated_at=now,
        ),
    )
    session.add(
        PeriodicMinutesModel(
            id="m1",
            client_id="c-1",
            period_kind="monthly",
            period_key="2026-11",
            minutes_number=1,
            code="MF-M-202611-001",
            title="Acta",
            summary="Resumen",
            pdf_name="MF-M-202611-001.pdf",
            pdf_bytes=b"%PDF",
            created_at=now,
        ),
    )
    session.add(
        TopicDueReminderModel(
            id="r1",
            topic_id="t1",
            client_id="c-1",
            due_date=date(2026, 12, 24),
            sent_at=now,
        ),
    )
    session.add(
        RecurringTopicModel(
            client_id="c-1",
            title="Recurrente",
            description="Desc",
            category_id="expense",
            frequency="monthly",
            anchor_date=date(2026, 12, 21),
            last_occurrence_on=date(2026, 12, 21),
            next_run_on=date(2027, 1, 21),
            created_at=now,
            updated_at=now,
        ),
    )
    session.commit()

    service = ClientService(SqlClientRepository(session), SqlAccessRepository(session))
    service.delete_client("c-1")
    session.commit()

    assert session.scalars(select(ClientModel)).all() == []
    assert [u.id for u in session.scalars(select(UserModel)).all()] == ["super-1"]
    assert session.scalars(select(ApprovalModel)).all() == []
    assert session.scalars(select(PeriodicMinutesModel)).all() == []
    assert session.scalars(select(TopicDueReminderModel)).all() == []
    assert session.scalars(select(RecurringTopicModel)).all() == []


def test_purge_orphaned_client_users_removes_users_of_deleted_clients(session) -> None:
    session.add(
        UserModel(
            id="orphan-1",
            full_name="Orphan",
            email="orphan@example.com",
            password_hash="x",
            role_id="role-owner",
            client_id="deleted-client",
        ),
    )
    session.commit()

    assert purge_orphaned_client_users(session) == 1
    session.commit()
    assert [u.id for u in session.scalars(select(UserModel)).all()] == ["super-1"]
