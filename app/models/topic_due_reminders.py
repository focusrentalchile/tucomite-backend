"""Sent reminders for multifamily topics whose due date is approaching."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TopicDueReminderModel(Base):
    """One reminder already sent for a topic and its due date."""

    __tablename__ = "topic_due_reminders"
    __table_args__ = (
        UniqueConstraint("topic_id", "due_date", name="uq_topic_due_reminder"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    topic_id: Mapped[str] = mapped_column(String(36), index=True)
    client_id: Mapped[str] = mapped_column(String(36), index=True)
    due_date: Mapped[date] = mapped_column(Date)
    sent_at: Mapped[datetime] = mapped_column(DateTime)
