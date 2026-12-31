"""Schemas for topics and votes. Status is assigned by the server."""

from typing import Literal

from pydantic import BaseModel, Field


class TopicAttachmentPayload(BaseModel):
    """One image, video, or file preview for a topic."""

    kind: Literal["image", "video", "file"]
    name: str = Field(min_length=1, max_length=255)
    url: str = Field(min_length=1)


class TopicVoteOptionPayload(BaseModel):
    """One custom answer option label (id is assigned by the server when omitted)."""

    id: str | None = Field(default=None, max_length=36)
    label: str = Field(min_length=1, max_length=120)


class CreateTopicRequest(BaseModel):
    """Fields collected by the new-topic form. Status is not accepted from the client.

    Residential Temas send ``category_key``, ``decision``, priority, and a voting window.
    Multifamily Temas send ``category_id`` (Precio/Gasto/Cobranza/Rotación) only — no voting.
    """

    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=500)
    # Residential category key; multifamily may leave empty and use category_id.
    category_key: str = Field(default="", max_length=64)
    # Multifamily catalog id: price | expense | collection | rotation.
    category_id: str = Field(default="", max_length=64)
    # Multifamily only: optional subcategory inside category_id.
    subcategory_id: str | None = Field(default=None, max_length=36)
    # Multifamily only: building people related to the Tema (notified by email).
    participant_user_ids: list[str] = Field(default_factory=list, max_length=50)
    attachment_name: str = Field(default="", max_length=255)
    # Required for residential voting topics; ignored for multifamily.
    decision: str = Field(default="", max_length=500)
    priority_id: int = Field(default=2, ge=1, le=3)
    vote_type: Literal["yes_no", "custom"] = "yes_no"
    vote_options: list[TopicVoteOptionPayload] = []
    attachments: list[TopicAttachmentPayload] = []
    voting_starts_at: str | None = Field(default=None, max_length=40)
    voting_ends_at: str | None = Field(default=None, max_length=40)
    # Multifamily Temas require a deadline (YYYY-MM-DD) when creating.
    due_date: str | None = Field(default=None, max_length=10)
    # Multifamily only: recreate this topic on the chosen schedule.
    is_recurring: bool = False
    recurrence_frequency: Literal[
        "daily", "weekly", "monthly", "bimonthly", "quarterly", "semiannual", "annual"
    ] | None = None
    # Monday = 0 ... Sunday = 6, used by weekly recurrence.
    recurrence_weekday: int | None = Field(default=None, ge=0, le=6)
    # First day of the recurrence schedule (YYYY-MM-DD). Defaults to today.
    recurrence_start_on: str | None = Field(default=None, max_length=10)


class UpdateTopicRequest(BaseModel):
    """Editable topic fields. Status is changed with the move endpoint."""

    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=500)
    category_key: str = Field(default="", max_length=64)
    # Multifamily catalog id when category_key is empty.
    category_id: str = Field(default="", max_length=64)
    # Multifamily only: optional subcategory inside category_id.
    subcategory_id: str | None = Field(default=None, max_length=36)
    # None keeps the current related people.
    participant_user_ids: list[str] | None = Field(default=None, max_length=50)
    attachment_name: str = Field(default="", max_length=255)
    # Required for residential; empty for multifamily (no voting question).
    decision: str = Field(default="", max_length=500)
    priority_id: int = Field(default=2, ge=1, le=3)
    vote_type: Literal["yes_no", "custom"] = "yes_no"
    vote_options: list[TopicVoteOptionPayload] = []
    attachments: list[TopicAttachmentPayload] = []
    due_date: str | None = Field(default=None, max_length=10)


class MoveTopicRequest(BaseModel):
    """Board column for one topic. Moving to execution requires assignee and dates."""

    status_id: int = Field(ge=1, le=4)
    assignee_user_id: str | None = Field(default=None, max_length=36)
    start_date: str | None = Field(default=None, max_length=10)
    due_date: str | None = Field(default=None, max_length=10)


class CastVoteRequest(BaseModel):
    """Yes/no/abstain, or a custom option id for multi-choice polls."""

    choice: str = Field(min_length=1, max_length=36)


class UpsertOpinionRequest(BaseModel):
    """Written opinion body and optional WhatsApp-style voice note for one topic."""

    body: str = Field(default="", max_length=500)
    reply_to_opinion_id: str | None = Field(default=None, max_length=36)
    audio_url: str | None = Field(default=None, max_length=12_000_000)
    audio_duration_ms: int | None = Field(default=None, ge=1, le=300_000)


class SubmitCompletionRequest(BaseModel):
    """Solution note and evidence when execution work is finished."""

    note: str = Field(min_length=1, max_length=500)
    attachments: list[TopicAttachmentPayload] = []


class ConfirmCompletionRequest(BaseModel):
    """Committee Resultado vote: was the topic resolved?"""

    choice: Literal["yes", "no"]
    reason: str | None = Field(default=None, max_length=500)


class TopicVoteOptionResponse(BaseModel):
    """One stored custom poll option."""

    id: str
    label: str


class TopicVoteResponse(BaseModel):
    """One stored vote."""

    id: str
    author_id: str
    author_name: str
    author_avatar_url: str = ""
    choice: str


class TopicOpinionResponse(BaseModel):
    """One stored opinion."""

    id: str
    author_id: str
    author_name: str
    author_avatar_url: str = ""
    body: str
    created_at: str
    reply_to_opinion_id: str | None = None
    reply_to_author_name: str | None = None
    reply_to_body: str | None = None
    audio_url: str | None = None
    audio_duration_ms: int | None = None


class TopicConfirmationResponse(BaseModel):
    """One stored Resultado vote."""

    id: str
    author_id: str
    author_name: str
    created_at: str
    choice: Literal["yes", "no"] = "yes"
    reason: str | None = None


class TopicAttachmentResponse(BaseModel):
    """One stored attachment preview."""

    id: str
    kind: Literal["image", "video", "file"]
    name: str
    url: str


class TopicCompletionRoundResponse(BaseModel):
    """One sealed Resultado attempt (failed or passed)."""

    round_number: int
    note: str
    submitted_at: str
    closed_at: str
    outcome: Literal["failed", "passed"]
    confirmations: list[TopicConfirmationResponse] = []
    attachments: list[TopicAttachmentResponse] = []


class TopicResponse(BaseModel):
    """A stored topic, including status, priority, votes, and opinions."""

    id: str
    title: str
    description: str
    category_key: str
    # Same value as category_key; preferred name for multifamily clients.
    category_id: str = ""
    subcategory_id: str | None = None
    created_by_user_id: str | None = None
    participant_user_ids: list[str] = []
    attachment_name: str
    decision: str
    status_id: int
    priority_id: int
    # False for multifamily Temas (create without voting).
    requires_voting: bool = True
    assignee_user_id: str | None = None
    assignee_role_key: str | None = None
    start_date: str | None = None
    due_date: str | None = None
    vote_type: Literal["yes_no", "custom"] = "yes_no"
    vote_options: list[TopicVoteOptionResponse] = []
    client_id: str | None = None
    voting_starts_at: str | None = None
    voting_ends_at: str | None = None
    status_entered_at: str | None = None
    votes: list[TopicVoteResponse]
    opinions: list[TopicOpinionResponse] = []
    attachments: list[TopicAttachmentResponse] = []
    completion_note: str | None = None
    completion_submitted_at: str | None = None
    completion_round: int = 1
    completion_rounds: list[TopicCompletionRoundResponse] = []
    completion_attachments: list[TopicAttachmentResponse] = []
    confirmations: list[TopicConfirmationResponse] = []
    # Per-actor fields filled by GET /topics.
    unread_opinion_count: int = 0
    opinions_last_seen_at: str | None = None
    # Waiting column, vote majority met, and nobody assigned yet.
    assign_ready: bool = False
    has_assign_ready_alert: bool = False
    # Waiting + voting ended without majority (standby / debate in Opiniones).
    no_consensus: bool = False
    # voting_ends_at + 5 days (ISO), when the consensus grace window closes.
    consensus_ends_at: str | None = None
    # Topic creation instant (UTC ISO-8601). Stays fixed across reloads.
    created_at: str | None = None
    # Owner reject reason when the linked approval closed this Tema.
    rejection_reason: str | None = None


class TopicListResponse(BaseModel):
    """Topics currently stored."""

    items: list[TopicResponse]


class CastVoteResponse(BaseModel):
    """The saved vote and the topic status after voting."""

    topic_id: str
    status_id: int
    vote: TopicVoteResponse


class UpsertOpinionResponse(BaseModel):
    """One newly appended opinion on a topic."""

    topic_id: str
    opinion: TopicOpinionResponse


class SeenOpinionsResponse(BaseModel):
    """Instant stored when the actor opened the opinions of a topic."""

    topic_id: str
    last_seen_at: str


class SubmitCompletionResponse(BaseModel):
    """The topic after completion evidence was stored."""

    topic: TopicResponse


class ConfirmCompletionResponse(BaseModel):
    """The saved confirmation and refreshed topic (may clear after No majority)."""

    topic_id: str
    confirmation: TopicConfirmationResponse
    topic: TopicResponse | None = None
