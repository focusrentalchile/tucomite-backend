"""MySQL tables for multifamily recurring topics and generated occurrences."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class RecurringTopicModel(Base):
    """Template that recreates one multifamily topic on a schedule."""

    __tablename__ = "recurring_topics"

    recurring_topic_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    client_id: Mapped[str] = mapped_column(String(36), index=True)
    source_topic_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(String(500))
    category_id: Mapped[str] = mapped_column(String(64))
    attachment_name: Mapped[str] = mapped_column(String(255), default="")
    attachments_json: Mapped[str] = mapped_column(
        MEDIUMTEXT().with_variant(Text(), "sqlite"),
        default="[]",
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_offset_days: Mapped[int] = mapped_column(Integer, default=0)
    frequency: Mapped[str] = mapped_column(String(16))
    weekday: Mapped[int | None] = mapped_column(Integer, nullable=True)
    month_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    anchor_date: Mapped[date] = mapped_column(Date)
    last_occurrence_on: Mapped[date] = mapped_column(Date)
    next_run_on: Mapped[date] = mapped_column(Date, index=True)
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)


class RecurringTopicOccurrenceModel(Base):
    """One topic created by a recurring rule for one scheduled date."""

    __tablename__ = "recurring_topic_occurrences"
    __table_args__ = (
        UniqueConstraint(
            "recurring_topic_id",
            "occurrence_date",
            name="uq_recurring_topic_occurrence",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    recurring_topic_id: Mapped[str] = mapped_column(String(36), index=True)
    occurrence_date: Mapped[date] = mapped_column(Date)
    topic_id: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime)
