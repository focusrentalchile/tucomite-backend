"""Create, edit, delete, and generate multifamily recurring topics."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.domain.multifamily_topics import is_multifamily_topic_category
from app.domain.recurring_topics import (
    FREQUENCIES,
    MAX_CATCH_UP,
    chile_today,
    due_date_for_occurrence,
    next_occurrence,
    occurrence_on_or_after,
)
from app.domain.topics import DOING_STATUS_ID, WAITING_STATUS_ID
from app.models.recurring_topics import RecurringTopicModel, RecurringTopicOccurrenceModel
from app.repositories.client_repository import SqlClientRepository
from app.repositories.period_repository import SqlPeriodRepository
from app.repositories.recurring_topic_repository import SqlRecurringTopicRepository
from app.repositories.topic_repository import SqlTopicRepository
from app.services.approval_service import get_approval_service
from app.services.period_service import PeriodService
from app.services.topic_service import TopicService

logger = logging.getLogger(__name__)


class RecurringTopicNotFound(Exception):
    """Raised when a recurring topic is missing or belongs to another building."""


class InvalidRecurrence(Exception):
    """Raised when recurrence settings are incomplete or invalid."""


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def _parse_date(value: str | date | None) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _attachments(raw: str | None) -> list[dict[str, str]]:
    try:
        data = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    items: list[dict[str, str]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "file")
        if kind not in {"image", "video", "file"}:
            kind = "file"
        name = str(item.get("name") or "").strip()
        url = str(item.get("url") or "").strip()
        if name and url:
            items.append({"kind": kind, "name": name[:255], "url": url})
    return items


def serialize_recurring_topic(row: RecurringTopicModel) -> dict:
    """API payload for one recurring topic."""
    return {
        "recurring_id": row.recurring_id,
        "source_topic_id": row.source_topic_id,
        "title": row.title,
        "description": row.description,
        "category_id": row.category_id,
        "attachment_name": row.attachment_name or "",
        "attachments": _attachments(row.attachments_json),
        "due_date": row.due_date.isoformat() if row.due_date else None,
        "frequency": row.frequency,
        "weekday": row.weekday,
        "month_day": row.month_day,
        "start_on": row.anchor_date.isoformat(),
        "next_run_on": row.next_run_on.isoformat(),
        "created_at": row.created_at.isoformat() if row.created_at else "",
    }


class RecurringTopicService:
    """Recurring topic use cases for multifamily buildings."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = SqlRecurringTopicRepository(session)

    def list_for_client(self, client_id: str) -> list[dict]:
        """List active recurring topics after generating any due copies."""
        self.generate_due()
        return [
            serialize_recurring_topic(row)
            for row in self._repository.list_for_client(client_id)
        ]

    def create_from_topic(
        self,
        *,
        client_id: str,
        source_topic_id: str,
        title: str,
        description: str,
        category_id: str,
        attachment_name: str,
        attachments: list[dict],
        due_date: str | None,
        frequency: str | None,
        weekday: int | None,
        created_by_user_id: str | None,
        today: date | None = None,
        start_on: str | None = None,
    ) -> RecurringTopicModel:
        """Save the schedule for a newly created multifamily topic."""
        cleaned_frequency = (frequency or "").strip().casefold()
        if cleaned_frequency not in FREQUENCIES:
            raise InvalidRecurrence("Recurrence frequency is required.")
        category = (category_id or "").strip().casefold()
        if not is_multifamily_topic_category(category):
            raise InvalidRecurrence("Invalid multifamily category.")
        current = today or chile_today()
        try:
            anchor = _parse_date(start_on) if start_on and start_on.strip() else current
        except ValueError as error:
            raise InvalidRecurrence("recurrence_start_on must be a valid YYYY-MM-DD date.") from error
        if anchor is None:
            anchor = current
        chosen_weekday = anchor.weekday()
        if cleaned_frequency == "weekly":
            chosen_weekday = anchor.weekday() if weekday is None else int(weekday)
            if chosen_weekday < 0 or chosen_weekday > 6:
                raise InvalidRecurrence("Weekday must be between 0 and 6.")
        try:
            deadline = _parse_date(due_date)
        except ValueError as error:
            raise InvalidRecurrence("due_date must be a valid YYYY-MM-DD date.") from error
        offset = (deadline - anchor).days if deadline is not None else 0
        stored_attachments = [
            {
                "kind": str(item.get("kind") or "file"),
                "name": str(item.get("name") or ""),
                "url": str(item.get("url") or ""),
            }
            for item in attachments
            if item.get("name") and item.get("url")
        ]
        now = _now()
        row = RecurringTopicModel(
            client_id=client_id,
            source_topic_id=source_topic_id,
            title=title.strip(),
            description=description.strip(),
            category_id=category,
            attachment_name=(attachment_name or "").strip(),
            attachments_json=json.dumps(stored_attachments, ensure_ascii=False),
            due_date=deadline,
            due_offset_days=offset,
            frequency=cleaned_frequency,
            weekday=chosen_weekday if cleaned_frequency == "weekly" else None,
            month_day=anchor.day if cleaned_frequency == "monthly" else None,
            anchor_date=anchor,
            last_occurrence_on=anchor if anchor <= current else anchor - timedelta(days=1),
            next_run_on=(
                occurrence_on_or_after(
                    anchor,
                    cleaned_frequency,
                    weekday=chosen_weekday,
                    month_day=anchor.day,
                )
                if anchor > current
                else next_occurrence(
                    current,
                    cleaned_frequency,
                    weekday=chosen_weekday,
                    month_day=anchor.day,
                )
            ),
            created_by_user_id=created_by_user_id,
            created_at=now,
            updated_at=now,
            deleted_at=None,
        )
        return self._repository.add(row)

    def update(
        self,
        recurring_id: int,
        *,
        client_id: str,
        title: str,
        description: str,
        category_id: str,
        attachment_name: str,
        due_date: str | None,
        frequency: str,
        weekday: int | None,
        attachments: list[dict] | None,
        today: date | None = None,
        start_on: str | None = None,
    ) -> dict:
        """Update future copies of one recurring topic."""
        row = self._owned(recurring_id, client_id)
        cleaned_frequency = (frequency or "").strip().casefold()
        if cleaned_frequency not in FREQUENCIES:
            raise InvalidRecurrence("Recurrence frequency is required.")
        category = (category_id or "").strip().casefold()
        if not is_multifamily_topic_category(category):
            raise InvalidRecurrence("Invalid multifamily category.")
        if not title.strip() or not description.strip():
            raise InvalidRecurrence("Title and description are required.")
        try:
            deadline = _parse_date(due_date) if due_date else row.due_date
        except ValueError as error:
            raise InvalidRecurrence("due_date must be a valid YYYY-MM-DD date.") from error

        schedule_changed = cleaned_frequency != row.frequency
        if start_on and start_on.strip():
            try:
                requested_start = _parse_date(start_on)
            except ValueError as error:
                raise InvalidRecurrence("start_on must be a valid YYYY-MM-DD date.") from error
            if requested_start is not None and requested_start != row.anchor_date:
                row.anchor_date = requested_start
                schedule_changed = True
                if cleaned_frequency == "monthly":
                    row.month_day = requested_start.day
        if cleaned_frequency == "weekly":
            chosen_weekday = row.weekday if weekday is None else int(weekday)
            if chosen_weekday is None:
                chosen_weekday = 0
            if chosen_weekday < 0 or chosen_weekday > 6:
                raise InvalidRecurrence("Weekday must be between 0 and 6.")
            if chosen_weekday != row.weekday:
                schedule_changed = True
            row.weekday = chosen_weekday
        else:
            row.weekday = None
        if cleaned_frequency == "monthly" and row.month_day is None:
            row.month_day = row.anchor_date.day
        if cleaned_frequency != "monthly":
            row.month_day = None

        row.title = title.strip()
        row.description = description.strip()
        row.category_id = category
        row.attachment_name = (attachment_name or "").strip()
        row.due_date = deadline
        if deadline is not None:
            row.due_offset_days = (deadline - row.anchor_date).days
        row.frequency = cleaned_frequency
        if attachments is not None:
            row.attachments_json = json.dumps(
                [
                    {
                        "kind": item.get("kind") or "file",
                        "name": item.get("name") or "",
                        "url": item.get("url") or "",
                    }
                    for item in attachments
                    if item.get("name") and item.get("url")
                ],
                ensure_ascii=False,
            )
        if schedule_changed:
            current = today or chile_today()
            if row.anchor_date > current and row.anchor_date > row.last_occurrence_on:
                row.next_run_on = occurrence_on_or_after(
                    row.anchor_date,
                    cleaned_frequency,
                    weekday=row.weekday,
                    month_day=row.month_day,
                )
            else:
                base = max(row.last_occurrence_on, current)
                row.next_run_on = next_occurrence(
                    base,
                    cleaned_frequency,
                    weekday=row.weekday,
                    month_day=row.month_day,
                )
        row.updated_at = _now()
        self._session.flush()
        return serialize_recurring_topic(row)

    def delete(self, recurring_id: int, *, client_id: str) -> None:
        """Stop a recurring topic. Topics already created stay on the board."""
        row = self._owned(recurring_id, client_id)
        self._repository.soft_delete(row, _now())

    def _owned(self, recurring_id: int, client_id: str) -> RecurringTopicModel:
        row = self._repository.get(recurring_id)
        if row is None or row.client_id != client_id:
            raise RecurringTopicNotFound()
        return row

    def generate_due(self, today: date | None = None) -> int:
        """Create topic copies for every scheduled date that has arrived."""
        current = today or chile_today()
        created = 0
        for row in self._repository.list_due(current):
            generated_for_rule = 0
            while row.next_run_on <= current and generated_for_rule < MAX_CATCH_UP:
                occurrence = row.next_run_on
                if not self._repository.occurrence_exists(row.recurring_id, occurrence):
                    topic_id = self._create_copy(row, occurrence)
                    if topic_id is None:
                        break
                    self._repository.add_occurrence(
                        RecurringTopicOccurrenceModel(
                            id=str(uuid.uuid4()),
                            recurring_id=row.recurring_id,
                            occurrence_date=occurrence,
                            topic_id=topic_id,
                            created_at=_now(),
                        ),
                    )
                    created += 1
                row.last_occurrence_on = occurrence
                row.next_run_on = next_occurrence(
                    occurrence,
                    row.frequency,
                    weekday=row.weekday,
                    month_day=row.month_day,
                )
                generated_for_rule += 1
            if generated_for_rule >= MAX_CATCH_UP and row.next_run_on <= current:
                # Skip an extreme backlog instead of creating hundreds of copies.
                row.last_occurrence_on = current
                row.next_run_on = next_occurrence(
                    current,
                    row.frequency,
                    weekday=row.weekday,
                    month_day=row.month_day,
                )
            row.updated_at = _now()
        self._session.flush()
        return created

    def _create_copy(self, row: RecurringTopicModel, occurrence: date) -> str | None:
        topics = TopicService(SqlTopicRepository(self._session))
        period = PeriodService(SqlPeriodRepository(self._session)).ensure_current_month_open(
            row.client_id,
        )
        due = due_date_for_occurrence(occurrence, int(row.due_offset_days or 0))
        attachments = _attachments(row.attachments_json)
        client = SqlClientRepository(self._session).get_client(row.client_id)
        owner_created = bool(
            client is not None and client.admin_user_id == row.created_by_user_id
        )
        try:
            topic = topics.create_topic(
                row.title,
                row.description,
                row.category_id,
                row.attachment_name or "",
                "",
                2,
                period_id=period.id if period is not None else None,
                attachments=attachments,
                client_id=row.client_id,
                requires_voting=False,
                status_id=DOING_STATUS_ID if owner_created else WAITING_STATUS_ID,
                due_date=due.isoformat(),
                created_by_user_id=row.created_by_user_id,
            )
            get_approval_service(self._session).create_for_topic(
                client_id=row.client_id,
                topic_id=topic.id,
                category_id=row.category_id,
                title=topic.title,
                description=topic.description,
                approved=owner_created,
            )
        except Exception:
            logger.exception(
                "Recurring topic %s could not create occurrence %s",
                row.recurring_id,
                occurrence,
            )
            return None
        try:
            from app.services.topic_notification_email import notify_topic_created

            notify_topic_created(
                self._session,
                topic=topic,
                client_id=row.client_id,
                actor_name="",
                author_id=row.created_by_user_id or "",
            )
        except Exception:
            logger.exception("Recurring topic notification failed for %s", topic.id)
        return topic.id


def run_recurring_generation() -> int:
    """Run one scheduled generation pass in its own database session."""
    from app.core.database import SessionLocal

    session = SessionLocal()
    try:
        created = RecurringTopicService(session).generate_due()
        session.commit()
        return created
    except Exception:
        session.rollback()
        logger.exception("Recurring topic generation failed")
        return 0
    finally:
        session.close()
