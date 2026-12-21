"""Persistence for multifamily recurring topics."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.recurring_topics import RecurringTopicModel, RecurringTopicOccurrenceModel


class SqlRecurringTopicRepository:
    """SQLAlchemy access to recurring topic templates and occurrences."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, row: RecurringTopicModel) -> RecurringTopicModel:
        """Store a new recurring topic."""
        self._session.add(row)
        self._session.flush()
        return row

    def get(self, recurring_topic_id: str) -> RecurringTopicModel | None:
        """Return one active recurring topic."""
        row = self._session.get(RecurringTopicModel, recurring_topic_id)
        if row is None or row.deleted_at is not None:
            return None
        return row

    def list_for_client(self, client_id: str) -> list[RecurringTopicModel]:
        """Return active recurring topics for one building."""
        return list(
            self._session.scalars(
                select(RecurringTopicModel)
                .where(
                    RecurringTopicModel.client_id == client_id,
                    RecurringTopicModel.deleted_at.is_(None),
                )
                .order_by(RecurringTopicModel.created_at.desc()),
            ).all(),
        )

    def list_due(self, today: date) -> list[RecurringTopicModel]:
        """Return active rules whose next run is today or earlier, locked for generation."""
        return list(
            self._session.scalars(
                select(RecurringTopicModel)
                .where(
                    RecurringTopicModel.deleted_at.is_(None),
                    RecurringTopicModel.next_run_on <= today,
                )
                .order_by(RecurringTopicModel.next_run_on)
                .with_for_update(),
            ).all(),
        )

    def occurrence_exists(self, recurring_topic_id: str, occurrence_date: date) -> bool:
        """True when this scheduled date already produced a topic."""
        found = self._session.scalar(
            select(RecurringTopicOccurrenceModel.id).where(
                RecurringTopicOccurrenceModel.recurring_topic_id == recurring_topic_id,
                RecurringTopicOccurrenceModel.occurrence_date == occurrence_date,
            ),
        )
        return found is not None

    def add_occurrence(self, row: RecurringTopicOccurrenceModel) -> None:
        """Record the topic created for one scheduled date."""
        self._session.add(row)
        self._session.flush()

    def soft_delete(self, row: RecurringTopicModel, deleted_at: datetime) -> None:
        """Stop future copies without removing topics already created."""
        row.deleted_at = deleted_at
        row.updated_at = deleted_at
        self._session.flush()
