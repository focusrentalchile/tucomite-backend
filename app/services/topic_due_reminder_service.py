"""Remind multifamily Owner and Property Manager when a topic due date approaches."""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.recurring_topics import chile_today
from app.domain.topics import CLOSED_STATUS_ID
from app.models.access import ClientModel
from app.models.client_types import MULTIFAMILY_CLIENT_TYPE_ID
from app.models.topic_due_reminders import TopicDueReminderModel
from app.models.topics import TopicModel
from app.services.multifamily_notices import (
    add_bell_notices,
    multifamily_recipients,
    send_notice_emails,
)

logger = logging.getLogger(__name__)

REMINDER_DAYS_BEFORE = 3
NOTICE_KIND_TOPIC_DUE = "topic_due_soon"
ADMIN_TOPICS_URL = "https://admin.tucomite.cl/topics"


def _format_date(value: date) -> str:
    return value.strftime("%d/%m/%Y")


class TopicDueReminderService:
    """Sends email and bell notices for topics close to their due date."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def send_due_reminders(self, today: date | None = None) -> int:
        """Notify once per topic and due date. Returns the number of topics reminded."""
        current = today or chile_today()
        limit = current + timedelta(days=REMINDER_DAYS_BEFORE)
        multifamily_ids = set(
            self._session.scalars(
                select(ClientModel.id).where(
                    ClientModel.client_type_id == MULTIFAMILY_CLIENT_TYPE_ID,
                ),
            ).all(),
        )
        if not multifamily_ids:
            return 0
        topics = self._session.scalars(
            select(TopicModel).where(
                TopicModel.client_id.in_(multifamily_ids),
                TopicModel.due_date.is_not(None),
                # Old overdue topics are not re-announced; only the approaching window.
                TopicModel.due_date >= current,
                TopicModel.due_date <= limit,
                TopicModel.status_id != CLOSED_STATUS_ID,
                TopicModel.deleted_at.is_(None),
            ),
        ).all()
        reminded = 0
        for topic in topics:
            if topic.due_date is None or not topic.client_id:
                continue
            already = self._session.scalar(
                select(TopicDueReminderModel.id).where(
                    TopicDueReminderModel.topic_id == topic.id,
                    TopicDueReminderModel.due_date == topic.due_date,
                ),
            )
            if already is not None:
                continue
            recipients = multifamily_recipients(self._session, topic.client_id)
            if not recipients:
                continue
            due_label = _format_date(topic.due_date)
            if topic.due_date == current:
                title = "Tema vence hoy"
                body = f"El tema «{topic.title}» vence hoy, {due_label}."
            else:
                title = "Tema próximo a vencer"
                body = f"El tema «{topic.title}» vence el {due_label}."
            add_bell_notices(
                self._session,
                recipients,
                kind=NOTICE_KIND_TOPIC_DUE,
                title=title,
                body=body,
            )
            send_notice_emails(
                self._session,
                recipients,
                subject=f"{title}: {topic.title}",
                title=title,
                body=body,
                detail=f"Tema: {topic.title}",
                link_url=ADMIN_TOPICS_URL,
                link_label="Ver temas en TuComité Multifamily",
            )
            self._session.add(
                TopicDueReminderModel(
                    id=str(uuid.uuid4()),
                    topic_id=topic.id,
                    client_id=topic.client_id,
                    due_date=topic.due_date,
                    sent_at=datetime.now(timezone.utc).replace(tzinfo=None),
                ),
            )
            reminded += 1
        self._session.flush()
        return reminded


def run_due_reminders() -> int:
    """Run one due-date reminder pass in its own database session."""
    from app.core.database import SessionLocal

    session = SessionLocal()
    try:
        count = TopicDueReminderService(session).send_due_reminders()
        session.commit()
        return count
    except Exception:
        session.rollback()
        logger.exception("Due-date reminders failed")
        return 0
    finally:
        session.close()
