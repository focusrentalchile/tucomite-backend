"""Request and response schemas for multifamily recurring topics."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.topics import TopicAttachmentPayload


class RecurringTopicUpdateRequest(BaseModel):
    """Editable content and schedule of one recurring topic."""

    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=500)
    category_id: str = Field(min_length=1, max_length=64)
    attachment_name: str = Field(default="", max_length=255)
    due_date: str | None = Field(default=None, max_length=10)
    frequency: Literal["daily", "weekly", "monthly", "bimonthly", "quarterly", "semiannual", "annual"]
    weekday: int | None = Field(default=None, ge=0, le=6)
    start_on: str | None = Field(default=None, max_length=10)
    attachments: list[TopicAttachmentPayload] | None = None


class RecurringTopicResponse(BaseModel):
    """One recurring topic template shown in the multifamily table."""

    recurring_id: int
    source_topic_id: str | None = None
    title: str
    description: str
    category_id: str
    attachment_name: str
    attachments: list[TopicAttachmentPayload] = []
    due_date: str | None = None
    frequency: Literal["daily", "weekly", "monthly", "bimonthly", "quarterly", "semiannual", "annual"]
    weekday: int | None = None
    month_day: int | None = None
    start_on: str
    next_run_on: str
    created_at: str


class RecurringTopicListResponse(BaseModel):
    """Recurring topics of the signed-in multifamily building."""

    items: list[RecurringTopicResponse]
