"""Acta backup for invitees who never joined and unanswered mentions."""

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.database import Base
from app.domain.topics import TopicOpinionRecord
from app.models.access import RoleModel, UserModel
from app.models.invitation_reminders import InvitationReminderModel
from app.models.invitations import InvitationModel
from app.models.topic_mention_notices import TopicMentionNoticeModel
from app.repositories.committee_repository import SqlCommitteeRepository
from app.services.agreement_participation import participation_backup_notes


@pytest.fixture()
def session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'participation.db'}")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(RoleModel(id="role-committee", name="committee", is_system=False))
    db.add(RoleModel(id="role-client", name="client", is_system=False))
    db.add(RoleModel(id="role-resident", name="resident", is_system=False))
    db.add(
        UserModel(
            id="u-ana",
            full_name="Ana Pérez",
            email="ana@tucomite.local",
            password_hash="x",
            role_id="role-committee",
            client_id="c1",
        ),
    )
    db.add(
        UserModel(
            id="u-luis",
            full_name="Luis Soto",
            email="luis@tucomite.local",
            password_hash="x",
            role_id="role-client",
            client_id="c1",
        ),
    )
    db.add(
        InvitationModel(
            id="inv-jorge",
            kind="building",
            name="Don Jorge",
            email="jorge@tucomite.local",
            building_name="Edificio Norte",
            role_key="committee",
            client_id="c1",
            invited_by_user_id="u-ana",
            token="token-jorge",
            sent_at=datetime(2026, 12, 1, 10, 0, 0),
            created_at=datetime(2026, 12, 1, 10, 0, 0),
        ),
    )
    db.add(
        InvitationModel(
            id="inv-resident",
            kind="building",
            name="Residente",
            email="residente@tucomite.local",
            building_name="Edificio Norte",
            role_key="resident",
            client_id="c1",
            invited_by_user_id="u-ana",
            token="token-res",
            sent_at=datetime(2026, 12, 1, 10, 0, 0),
            created_at=datetime(2026, 12, 1, 10, 0, 0),
        ),
    )
    db.add(
        InvitationReminderModel(
            id="rem-1",
            invitation_id="inv-jorge",
            client_id="c1",
            email="jorge@tucomite.local",
            sent_at=datetime(2026, 12, 3, 10, 0, 0),
        ),
    )
    db.add(
        TopicMentionNoticeModel(
            id="men-1",
            topic_id="topic-1",
            client_id="c1",
            user_id="u-luis",
            recipient_name="Luis Soto",
            email="luis@tucomite.local",
            actor_name="Ana Pérez",
            opinion_excerpt="@Luis Soto ¿qué opinas?",
            sent_at=datetime(2026, 12, 10, 12, 0, 0),
        ),
    )
    db.commit()
    try:
        yield db
    finally:
        db.close()


def test_pending_committee_invite_counts_and_resident_invite_does_not(session) -> None:
    repo = SqlCommitteeRepository(session)
    pending = repo.list_pending_voter_invites("c1")
    assert [item.full_name for item in pending] == ["Don Jorge"]
    assert pending[0].joined is False
    assert repo.count_voter_seats("c1") == 3


def test_acta_backup_records_never_joined_reminders_and_unanswered_mentions(session) -> None:
    opinions = [
        TopicOpinionRecord(
            id="op-1",
            topic_id="topic-1",
            author_id="u-ana",
            author_name="Ana Pérez",
            body="@Luis Soto ¿qué opinas del arreglo?",
            created_at="2026-12-10T12:00:00",
        ),
    ]
    notes = participation_backup_notes(
        session,
        client_id="c1",
        topic_id="topic-1",
        opinions=opinions,
    )
    joined = " ".join(notes)
    assert "Don Jorge" in joined
    assert "nunca ingresó" in joined
    assert "jorge@tucomite.local" in joined
    assert "03/12/2026" in joined
    assert "Luis Soto" in joined
    assert "no respondió" in joined
    assert "Residente" not in joined
