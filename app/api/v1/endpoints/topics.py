"""Topic endpoints."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.api.deps import (
    Actor,
    forbid_impersonating,
    get_current_actor,
    get_topic_service,
    require_committee_member,
    require_permission,
)
from app.core.database import get_db
from app.domain.multifamily_topics import can_delete_multifamily_topic
from app.domain.topics import (
    CLOSED_STATUS_ID,
    DOING_STATUS_ID,
    OPEN_STATUS_ID,
    WAITING_STATUS_ID,
    ExecutionQuorumNotMet,
    CompletionAlreadySubmitted,
    CompletionNotSubmitted,
    CompletionQuorumNotMet,
    ConfirmationAlreadyCast,
    InvalidTopicStatus,
    InvalidVoteChoice,
    InvalidVoteOptions,
    InvalidVotingWindow,
    TopicAttachmentRecord,
    TopicConfirmationRecord,
    TopicNotFound,
    TopicOpinionRecord,
    TopicRecord,
    TopicVoteRecord,
    VoteAlreadyCast,
    VotingWindowClosed,
    execution_quorum_met,
    is_assign_ready,
    is_no_consensus,
    winning_vote_count,
)
from app.repositories.access_repository import SqlAccessRepository
from app.repositories.client_repository import SqlClientRepository
from app.repositories.client_settings_repository import SqlClientSettingsRepository
from app.repositories.committee_repository import SqlCommitteeRepository
from app.repositories.period_repository import SqlPeriodRepository
from app.repositories.topic_repository import SqlTopicRepository
from app.services.topic_notification_email import (
    notify_topic_assign_ready,
    notify_topic_created,
    notify_topic_deleted,
    notify_topic_no_consensus,
    notify_topic_opinion,
    notify_topic_participants_added,
    notify_topic_resultado_vote,
    notify_topic_status_changed,
)
from app.schemas.access import UserListResponse, UserResponse
from app.schemas.topics import (
    CastVoteRequest,
    CastVoteResponse,
    ConfirmCompletionRequest,
    ConfirmCompletionResponse,
    CreateTopicRequest,
    MoveTopicRequest,
    SeenOpinionsResponse,
    SubmitCompletionRequest,
    SubmitCompletionResponse,
    TopicAttachmentResponse,
    TopicConfirmationResponse,
    TopicListResponse,
    TopicOpinionResponse,
    TopicResponse,
    TopicVoteResponse,
    UpdateTopicRequest,
    UpsertOpinionRequest,
    UpsertOpinionResponse,
)
from app.services.access_service import PermissionPolicy
from app.services.committee_access import is_listed_committee_member
from app.services.client_settings_service import ClientSettingsService
from app.services.period_service import PeriodService
from app.services.topic_scope import list_topics_for_building
from app.services.topic_service import TopicService

MIN_COMMITTEE_FOR_VOTE = 3

router = APIRouter(tags=["topics"])


def _avatar_by_user_ids(db: Session, user_ids: set[str] | list[str]) -> dict[str, str]:
    """Map user ids to avatar URLs for vote and opinion authors."""
    unique = {user_id for user_id in user_ids if user_id}
    if not unique:
        return {}
    access = SqlAccessRepository(db)
    out: dict[str, str] = {}
    for user_id in unique:
        user = access.get_user(user_id)
        if user is not None:
            out[user_id] = user.avatar_url or ""
    return out


def _vote_response(
    vote: TopicVoteRecord,
    avatars: dict[str, str] | None = None,
) -> TopicVoteResponse:
    return TopicVoteResponse(
        id=vote.id,
        author_id=vote.author_id,
        author_name=vote.author_name,
        author_avatar_url=(avatars or {}).get(vote.author_id, ""),
        choice=vote.choice,
    )


def _opinion_response(
    opinion: TopicOpinionRecord,
    *,
    by_id: dict[str, TopicOpinionRecord] | None = None,
    avatars: dict[str, str] | None = None,
) -> TopicOpinionResponse:
    parent = by_id.get(opinion.reply_to_opinion_id) if by_id and opinion.reply_to_opinion_id else None
    return TopicOpinionResponse(
        id=opinion.id,
        author_id=opinion.author_id,
        author_name=opinion.author_name,
        author_avatar_url=(avatars or {}).get(opinion.author_id, ""),
        body=opinion.body,
        created_at=_api_instant(opinion.created_at) or opinion.created_at,
        reply_to_opinion_id=opinion.reply_to_opinion_id,
        reply_to_author_name=parent.author_name if parent is not None else None,
        reply_to_body=parent.body if parent is not None else None,
        audio_url=opinion.audio_url,
        audio_duration_ms=opinion.audio_duration_ms,
    )


def _opinion_responses(
    opinions: list[TopicOpinionRecord],
    avatars: dict[str, str] | None = None,
) -> list[TopicOpinionResponse]:
    by_id = {item.id: item for item in opinions}
    return [_opinion_response(item, by_id=by_id, avatars=avatars) for item in opinions]


def _confirmation_response(confirmation: TopicConfirmationRecord) -> TopicConfirmationResponse:
    choice = (confirmation.choice or "yes").casefold()
    if choice not in {"yes", "no"}:
        choice = "yes"
    return TopicConfirmationResponse(
        id=confirmation.id,
        author_id=confirmation.author_id,
        author_name=confirmation.author_name,
        created_at=_api_instant(confirmation.created_at) or confirmation.created_at,
        choice=choice,  # type: ignore[arg-type]
        reason=confirmation.reason,
    )


def _attachment_response(attachment: TopicAttachmentRecord) -> TopicAttachmentResponse:
    return TopicAttachmentResponse(
        id=attachment.id,
        kind=attachment.kind,  # type: ignore[arg-type]
        name=attachment.name,
        url=attachment.url,
    )


def _validated_multifamily_category(
    db: Session,
    client_id: str,
    category_id: str,
    subcategory_id: str | None,
) -> str | None:
    """Check the category and optional subcategory belong to the building; return the subcategory."""
    from app.services.topic_category_service import TopicCategoryService

    categories = TopicCategoryService(db)
    if not client_id or not categories.is_active_category(client_id, category_id):
        raise HTTPException(status_code=422, detail="Choose one of the building categories.")
    cleaned = (subcategory_id or "").strip() or None
    if cleaned and not categories.subcategory_matches(client_id, category_id, cleaned):
        raise HTTPException(status_code=422, detail="The subcategory does not belong to the category.")
    return cleaned


def _validated_participants(db: Session, client_id: str, user_ids: list[str] | None) -> list[str]:
    """Keep only active people of the building; 422 when an id is foreign or unknown."""
    cleaned: list[str] = []
    for value in user_ids or []:
        item = (value or "").strip()
        if item and item not in cleaned:
            cleaned.append(item)
    access = SqlAccessRepository(db)
    for user_id in cleaned:
        user = access.get_user(user_id)
        if user is None or user.client_id != client_id or user.account_closed_at:
            raise HTTPException(status_code=422, detail="Related people must belong to the building.")
    return cleaned


def _topic_response(
    topic: TopicRecord,
    votes: list[TopicVoteRecord],
    opinions: list[TopicOpinionRecord] | None = None,
    attachments: list[TopicAttachmentRecord] | None = None,
    completion_attachments: list[TopicAttachmentRecord] | None = None,
    confirmations: list[TopicConfirmationRecord] | None = None,
    *,
    assignee_role_key: str | None = None,
    unread_opinion_count: int = 0,
    opinions_last_seen_at: str | None = None,
    assign_ready: bool = False,
    no_consensus: bool = False,
    consensus_ends_at: str | None = None,
    avatar_by_user: dict[str, str] | None = None,
    board_only: bool = False,
) -> TopicResponse:
    """Build a topic payload.

    ``board_only`` omits opinions, media, and Resultado evidence so GET /topics
    stays light; the full payload is loaded when opening one topic.
    """
    vote_avatars = None if board_only else avatar_by_user
    from app.domain.multifamily_topics import is_multifamily_topic_category

    category_id = topic.category_key
    # Residential Temas always carry a decision question; multifamily Temas never do.
    requires_voting = bool((topic.decision or "").strip()) or not is_multifamily_topic_category(
        category_id,
    )
    return TopicResponse(
        id=topic.id,
        title=topic.title,
        description=topic.description,
        category_key=topic.category_key,
        category_id=category_id,
        subcategory_id=topic.subcategory_id,
        created_by_user_id=topic.created_by_user_id,
        participant_user_ids=list(topic.participant_user_ids),
        attachment_name=topic.attachment_name,
        decision=topic.decision,
        status_id=topic.status_id,
        priority_id=topic.priority_id,
        requires_voting=requires_voting,
        assignee_user_id=topic.assignee_user_id,
        assignee_role_key=assignee_role_key,
        start_date=topic.start_date,
        due_date=topic.due_date,
        vote_type=topic.vote_type if topic.vote_type in {"yes_no", "custom"} else "yes_no",  # type: ignore[arg-type]
        vote_options=[
            {"id": option.id, "label": option.label} for option in topic.vote_options
        ],
        client_id=topic.client_id,
        voting_starts_at=topic.voting_starts_at,
        voting_ends_at=topic.voting_ends_at,
        status_entered_at=_api_instant(topic.status_entered_at or topic.created_at),
        created_at=_api_instant(topic.created_at),
        rejection_reason=topic.rejection_reason,
        votes=[_vote_response(vote, vote_avatars) for vote in votes],
        opinions=[] if board_only else _opinion_responses(opinions or [], avatar_by_user),
        attachments=(
            []
            if board_only
            else [_attachment_response(item) for item in (attachments or [])]
        ),
        completion_note=topic.completion_note,
        completion_submitted_at=_api_instant(topic.completion_submitted_at),
        completion_round=max(1, int(topic.completion_round or 1)),
        completion_rounds=[
            {
                "round_number": item.round_number,
                "note": item.note if not board_only else "",
                "submitted_at": _api_instant(item.submitted_at) or item.submitted_at,
                "closed_at": _api_instant(item.closed_at) or item.closed_at,
                "outcome": item.outcome if item.outcome in {"failed", "passed"} else "failed",
                "confirmations": (
                    []
                    if board_only
                    else [_confirmation_response(vote) for vote in item.confirmations]
                ),
                "attachments": (
                    []
                    if board_only
                    else [_attachment_response(file) for file in item.attachments]
                ),
            }
            for item in topic.completion_rounds
        ],
        completion_attachments=(
            []
            if board_only
            else [_attachment_response(item) for item in (completion_attachments or [])]
        ),
        confirmations=(
            []
            if board_only
            else [_confirmation_response(item) for item in (confirmations or [])]
        ),
        unread_opinion_count=unread_opinion_count,
        opinions_last_seen_at=_api_instant(opinions_last_seen_at),
        assign_ready=assign_ready,
        has_assign_ready_alert=assign_ready,
        no_consensus=no_consensus,
        consensus_ends_at=consensus_ends_at,
    )


def _build_topic_detail_response(
    service: TopicService,
    db: Session,
    topic: TopicRecord,
    *,
    actor: Actor,
    committee_size: int,
) -> TopicResponse:
    """Full topic payload for the detail modal (media, opinions, avatars)."""
    topic_id = topic.id
    votes = service.list_votes_for_topics([topic_id])
    opinions = service.list_opinions_for_topics([topic_id])
    attachments = service.list_attachments_for_topics([topic_id])
    completion_attachments = service.list_completion_attachments_for_topics([topic_id])
    confirmations = service.list_confirmations_for_topics([topic_id])
    assignee_roles = _assignee_role_map(db, [topic])
    reads = service.list_opinion_reads(actor.user_id, [topic_id])
    author_ids = {vote.author_id for vote in votes} | {opinion.author_id for opinion in opinions}
    avatar_by_user = _avatar_by_user_ids(db, author_ids)
    return _topic_response(
        topic,
        votes,
        opinions,
        attachments,
        completion_attachments,
        confirmations,
        assignee_role_key=(
            assignee_roles.get(topic.assignee_user_id) if topic.assignee_user_id else None
        ),
        unread_opinion_count=unread_opinion_count_for(
            opinions,
            actor_id=actor.user_id,
            last_seen_at=reads.get(topic_id),
        ),
        opinions_last_seen_at=reads.get(topic_id),
        assign_ready=is_assign_ready(topic, votes, committee_size),
        no_consensus=is_no_consensus(topic, votes, committee_size),
        consensus_ends_at=None,
        avatar_by_user=avatar_by_user,
        board_only=False,
    )


def _api_instant(value: str | None) -> str | None:
    """Mark a stored naive UTC instant so browsers do not treat it as local time."""
    if not value:
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z") or text.endswith("+00:00"):
        return text
    if "T" in text:
        zone = text[10:]
        if "+" in zone or (len(text) >= 6 and text[-3] == ":" and text[-6] in "+-"):
            return text
        return f"{text}Z"
    return text


def _parse_naive_utc(value: str | None) -> datetime | None:
    """Parse a stored ISO instant into a naive UTC datetime for comparisons."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def unread_opinion_count_for(
    opinions: list[TopicOpinionRecord],
    *,
    actor_id: str,
    last_seen_at: str | None,
) -> int:
    """Count opinions from other people written after the actor last opened the section."""
    seen = _parse_naive_utc(last_seen_at)
    total = 0
    for opinion in opinions:
        if opinion.author_id == actor_id:
            continue
        created = _parse_naive_utc(opinion.created_at)
        if seen is None or created is None or created > seen:
            total += 1
    return total


def _assignee_role_map(db: Session, topics: list[TopicRecord]) -> dict[str, str]:
    """Map assignee user ids to role keys for the listed topics."""
    ids = {topic.assignee_user_id for topic in topics if topic.assignee_user_id}
    if not ids:
        return {}
    access = SqlAccessRepository(db)
    roles = {role.id: role.name for role in access.list_roles()}
    out: dict[str, str] = {}
    for user in access.list_users():
        if user.id not in ids:
            continue
        role_name = roles.get(user.role_id, "")
        if role_name:
            out[user.id] = role_name
    return out


def _topics_for_open_period(
    service: TopicService,
    db: Session,
    *,
    client_id: str,
) -> list[TopicRecord]:
    """Return the building's topics (shared by committee and owner of the same client_id)."""
    return list_topics_for_building(service, SqlPeriodRepository(db), client_id=client_id)


def _publish_agreement_best_effort(
    db: Session,
    *,
    topic_id: str,
    client_id: str | None,
) -> None:
    """Publish the PDF agreement after a topic closes. Never undoes the close.

    Uses a SAVEPOINT so a PDF/DB failure cannot poison the request session
    (which would break GET /topics with PendingRollbackError).
    """
    try:
        from app.repositories.agreement_repository import SqlAgreementRepository
        from app.repositories.client_repository import SqlClientRepository
        from app.services.agreement_service import AgreementService

        with db.begin_nested():
            AgreementService(
                SqlAgreementRepository(db),
                SqlTopicRepository(db),
                SqlClientRepository(db),
                db,
            ).publish_from_topic(topic_id, client_id=client_id)
    except Exception:  # noqa: BLE001 — closing must stick even if the PDF fails
        logger.exception("Agreement publish failed for topic %s", topic_id)


@router.get("/topics/assignees", response_model=UserListResponse)
def list_topic_assignees(
    actor: Actor = Depends(require_permission("matters", "comment")),
    _: Actor = Depends(require_committee_member),
    db: Session = Depends(get_db),
) -> UserListResponse:
    """People a committee voter may assign when starting execution.

    Committee members do not get ``users.view`` (Usuarios), so this lean list is
    gated by matters.comment + committee membership instead.
    """
    if not actor.is_super_admin and not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    access = SqlAccessRepository(db)
    roles = {role.id: role for role in access.list_roles()}
    admin_id = None
    if actor.client_id:
        client = SqlClientRepository(db).get_client(actor.client_id)
        admin_id = None if client is None else client.admin_user_id
    items: list[UserResponse] = []
    for user in access.list_users():
        role = roles.get(user.role_id)
        if role is not None and role.system:
            continue
        if actor.is_super_admin or (actor.client_id and user.client_id == actor.client_id):
            items.append(
                UserResponse(
                    id=user.id,
                    full_name=user.full_name,
                    email=user.email,
                    role_id=user.role_id,
                    role_key=role.name if role is not None else "",
                    protected=bool(admin_id and user.id == admin_id),
                    client_id=user.client_id,
                    floor_number=user.floor_number,
                    apartment_number=user.apartment_number,
                    rut=user.rut or "",
                )
            )
    items.sort(key=lambda item: item.full_name.casefold())
    return UserListResponse(items=items)


@router.get("/topics/mention-people", response_model=UserListResponse)
def list_topic_mention_people(
    actor: Actor = Depends(require_permission("matters", "comment")),
    _: Actor = Depends(require_committee_member),
    db: Session = Depends(get_db),
) -> UserListResponse:
    """Committee members and the building client who can be @mentioned in opinions."""
    if not actor.is_super_admin and not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    from app.services.opinion_mention_people import list_opinion_mention_people

    roles = {role.id: role for role in SqlAccessRepository(db).list_roles()}
    items = [
        UserResponse(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            role_id=user.role_id,
            role_key=(roles[user.role_id].name if user.role_id in roles else ""),
            client_id=user.client_id,
        )
        for user in list_opinion_mention_people(db, actor.client_id)
    ]
    return UserListResponse(items=items)


@router.get("/topics", response_model=TopicListResponse)
def read_topics(
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> TopicListResponse:
    """Return open-period board cards without modal media (opinions, files, avatars)."""
    if not actor.client_id:
        return TopicListResponse(items=[])
    try:
        from app.services.recurring_topic_service import RecurringTopicService

        RecurringTopicService(db).generate_due()
    except Exception:
        logger.exception("Recurring topic generation failed while listing topics")
        try:
            db.rollback()
        except Exception:
            pass
    topics = _topics_for_open_period(service, db, client_id=actor.client_id)
    committee_size = SqlCommitteeRepository(db).count_voter_seats(actor.client_id)
    healed: list = []
    for topic in topics:
        try:
            next_topic = service.seal_failed_completion_if_needed(
                topic,
                committee_size=committee_size,
            )
        except Exception:
            logger.exception("Topic heal failed for %s", topic.id)
            try:
                db.rollback()
            except Exception:
                pass
            healed.append(topic)
            continue
        # PDF minutes are published on close / Acuerdos — not on every board poll.
        healed.append(next_topic)
    topics = healed
    topic_ids = [topic.id for topic in topics]
    votes = service.list_votes_for_topics(topic_ids)
    opinions = service.list_opinions_for_topics(topic_ids)
    by_topic: dict[str, list[TopicVoteRecord]] = {topic.id: [] for topic in topics}
    opinions_by_topic: dict[str, list[TopicOpinionRecord]] = {topic.id: [] for topic in topics}
    for vote in votes:
        by_topic.setdefault(vote.topic_id, []).append(vote)
    for opinion in opinions:
        opinions_by_topic.setdefault(opinion.topic_id, []).append(opinion)
    # Notify once when everyone voted without a majority, or vote hours ended without one.
    topics_repo = SqlTopicRepository(db)
    for topic in topics:
        topic_votes = by_topic.get(topic.id, [])
        if not is_no_consensus(topic, topic_votes, committee_size):
            continue
        if topic.no_consensus_notified_at:
            continue
        try:
            with db.begin_nested():
                notify_topic_no_consensus(
                    db,
                    topic=topic,
                    client_id=actor.client_id or topic.client_id,
                )
                notified_at = datetime.now(timezone.utc).isoformat()
                topics_repo.mark_no_consensus_notified(topic.id, notified_at)
        except Exception:  # noqa: BLE001 — board must load even if mail fails
            logger.exception("No-consensus notify failed for topic %s", topic.id)
    assignee_roles = _assignee_role_map(db, topics)
    reads = service.list_opinion_reads(actor.user_id, topic_ids)
    return TopicListResponse(
        items=[
            _topic_response(
                topic,
                by_topic.get(topic.id, []),
                assignee_role_key=(
                    assignee_roles.get(topic.assignee_user_id)
                    if topic.assignee_user_id
                    else None
                ),
                unread_opinion_count=unread_opinion_count_for(
                    opinions_by_topic.get(topic.id, []),
                    actor_id=actor.user_id,
                    last_seen_at=reads.get(topic.id),
                ),
                opinions_last_seen_at=reads.get(topic.id),
                assign_ready=is_assign_ready(
                    topic,
                    by_topic.get(topic.id, []),
                    committee_size,
                ),
                no_consensus=is_no_consensus(
                    topic,
                    by_topic.get(topic.id, []),
                    committee_size,
                ),
                consensus_ends_at=None,
                board_only=True,
            )
            for topic in topics
        ],
    )


@router.get("/topics/{topic_id}", response_model=TopicResponse)
def read_topic(
    topic_id: str,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> TopicResponse:
    """Return one topic with opinions, media, and avatars for the detail modal."""
    if not actor.client_id:
        raise HTTPException(status_code=403, detail="Forbidden.")
    topics = _topics_for_open_period(service, db, client_id=actor.client_id)
    topic = next((item for item in topics if item.id == topic_id), None)
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found.")
    committee_size = SqlCommitteeRepository(db).count_voter_seats(actor.client_id)
    try:
        topic = service.seal_failed_completion_if_needed(topic, committee_size=committee_size)
    except Exception:
        logger.exception("Topic heal failed for %s", topic_id)
        try:
            db.rollback()
        except Exception:
            pass
    if topic.status_id == CLOSED_STATUS_ID:
        try:
            _publish_agreement_best_effort(
                db,
                topic_id=topic.id,
                client_id=actor.client_id or topic.client_id,
            )
        except Exception:  # noqa: BLE001 — detail must still open
            logger.exception("Agreement heal publish crashed for %s", topic.id)
    return _build_topic_detail_response(
        service,
        db,
        topic,
        actor=actor,
        committee_size=committee_size,
    )


@router.post("/topics", response_model=TopicResponse, status_code=201)
def create_topic(
    body: CreateTopicRequest,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(require_permission("matters", "create")),
    _: Actor = Depends(require_committee_member),
    db: Session = Depends(get_db),
) -> TopicResponse:
    """Create a topic. Committee / Property Manager may create.

    Multifamily: no voting — title, description, attachments, category_id
    (price | expense | collection | rotation | maintenance). Lands in Esperando
    decisión and queues an Owner approval row; when the Owner creates it, the
    Tema lands in En ejecución already approved.
    """
    if not actor.client_id:
        raise HTTPException(status_code=422, detail="Building context is required.")
    from app.domain.multifamily_topics import is_multifamily_topic_category
    from app.domain.topics import DOING_STATUS_ID, WAITING_STATUS_ID
    from app.repositories.client_repository import SqlClientRepository
    from app.services.approval_service import ApprovalService, get_approval_service

    client = SqlClientRepository(db).get_client(actor.client_id)
    is_multifamily = bool(client and (client.client_type or "").casefold() == "multifamily")
    owner_created = bool(
        is_multifamily and client is not None and client.admin_user_id == actor.user_id
    )
    if body.is_recurring and is_multifamily:
        if body.recurrence_frequency not in {
            "daily",
            "weekly",
            "monthly",
            "bimonthly",
            "quarterly",
            "semiannual",
            "annual",
        }:
            raise HTTPException(status_code=422, detail="Choose how often the recurring topic is created.")
        if body.recurrence_frequency == "weekly" and body.recurrence_weekday is None:
            raise HTTPException(status_code=422, detail="Choose the weekday for the weekly recurring topic.")
    multifamily_category_id = ""
    subcategory_id: str | None = None
    participant_ids: list[str] = []
    if is_multifamily:
        participant_ids = _validated_participants(db, actor.client_id, body.participant_user_ids)
        category_id = (body.category_id or body.category_key or "").strip().casefold()
        subcategory_id = _validated_multifamily_category(
            db,
            actor.client_id,
            category_id,
            body.subcategory_id,
        )
        due_date = (body.due_date or "").strip() or None
        if due_date is not None:
            try:
                from datetime import date as date_cls

                date_cls.fromisoformat(due_date)
            except ValueError as error:
                raise HTTPException(
                    status_code=422,
                    detail="due_date must be a valid YYYY-MM-DD date.",
                ) from error
        category_key = category_id
        multifamily_category_id = category_id
        decision = ""
        requires_voting = False
        default_window_hours = None
        voting_starts_at = None
        voting_ends_at = None
        vote_type = "yes_no"
        vote_options: list = []
        priority_id = body.priority_id or 2
    else:
        due_date = (body.due_date or "").strip() or None
        category_key = (body.category_key or body.category_id or "").strip()
        if not category_key:
            raise HTTPException(status_code=422, detail="Category is required.")
        if category_key != "maintenance" and is_multifamily_topic_category(category_key):
            raise HTTPException(status_code=422, detail="Unknown residential category.")
        decision = (body.decision or "").strip()
        if not decision:
            raise HTTPException(status_code=422, detail="Decision question is required.")
        requires_voting = True
        priority_id = body.priority_id
        voting_starts_at = body.voting_starts_at
        voting_ends_at = body.voting_ends_at
        vote_type = body.vote_type
        vote_options = [item.model_dump() for item in body.vote_options]
        default_window_hours = ClientSettingsService(
            SqlClientSettingsRepository(db),
        ).hours_for_priority(actor.client_id, priority_id)

    open_period = PeriodService(SqlPeriodRepository(db)).ensure_current_month_open(actor.client_id)
    if open_period is None:
        raise HTTPException(status_code=409, detail="Period is not open.")
    try:
        topic = service.create_topic(
            body.title,
            body.description,
            category_key,
            body.attachment_name,
            decision,
            priority_id,
            period_id=open_period.id,
            attachments=[item.model_dump() for item in body.attachments],
            vote_type=vote_type,
            vote_options=vote_options,
            client_id=actor.client_id,
            voting_starts_at=voting_starts_at,
            voting_ends_at=voting_ends_at,
            default_window_hours=default_window_hours,
            requires_voting=requires_voting,
            status_id=(
                DOING_STATUS_ID if owner_created else WAITING_STATUS_ID
            )
            if is_multifamily
            else None,
            due_date=due_date,
            subcategory_id=subcategory_id,
            created_by_user_id=actor.user_id,
            participant_user_ids=participant_ids,
        )
    except InvalidVoteOptions as error:
        raise HTTPException(
            status_code=422,
            detail="Custom polls need at least two answer options.",
        ) from error
    except InvalidVotingWindow as error:
        raise HTTPException(
            status_code=422,
            detail="Voting window must have valid dates and end after it starts.",
        ) from error
    if is_multifamily and multifamily_category_id:
        approvals: ApprovalService = get_approval_service(db)
        approvals.create_for_topic(
            client_id=actor.client_id,
            topic_id=topic.id,
            category_id=multifamily_category_id,
            title=topic.title,
            description=topic.description,
            approved=owner_created,
        )
    stored = service.list_attachments_for_topics([topic.id])
    if is_multifamily and body.is_recurring:
        from app.services.recurring_topic_service import InvalidRecurrence, RecurringTopicService

        try:
            RecurringTopicService(db).create_from_topic(
                client_id=actor.client_id,
                source_topic_id=topic.id,
                title=topic.title,
                description=topic.description,
                category_id=multifamily_category_id,
                attachment_name=topic.attachment_name,
                attachments=[
                    {"kind": item.kind, "name": item.name, "url": item.url}
                    for item in stored
                ],
                due_date=topic.due_date,
                frequency=body.recurrence_frequency,
                weekday=body.recurrence_weekday,
                start_on=body.recurrence_start_on,
                created_by_user_id=actor.user_id,
            )
        except InvalidRecurrence as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    actor_user = SqlAccessRepository(db).get_user(actor.user_id)
    try:
        notify_topic_created(
            db,
            topic=topic,
            client_id=actor.client_id,
            actor_name=actor_user.full_name if actor_user else "",
            author_id=actor.user_id,
        )
    except Exception:  # noqa: BLE001 — never block creating a topic on notices
        pass
    if participant_ids:
        try:
            notify_topic_participants_added(
                db,
                topic=topic,
                client_id=actor.client_id,
                actor_name=actor_user.full_name if actor_user else "",
                user_ids=participant_ids,
                author_id=actor.user_id,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Participant notices failed for topic %s", topic.id)
    return _topic_response(topic, [], attachments=stored)


@router.patch("/topics/{topic_id}", response_model=TopicResponse)
def update_topic(
    topic_id: str,
    body: UpdateTopicRequest,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(require_permission("matters", "create")),
    _: Actor = Depends(require_committee_member),
    db: Session = Depends(get_db),
) -> TopicResponse:
    """Update the editable fields of one topic. Only committee members may edit.

    Multifamily edits return the Tema to Esperando decisión and re-queue Owner approval.
    """
    from app.domain.multifamily_topics import topic_is_multifamily
    from app.repositories.client_repository import SqlClientRepository
    from app.repositories.topic_repository import SqlTopicRepository
    from app.services.approval_service import InvalidApprovalCategory, get_approval_service

    previous = SqlTopicRepository(db).get_topic(topic_id)
    building = (
        SqlClientRepository(db).get_client(actor.client_id)
        if actor.client_id
        else None
    )
    building_type = ""
    if building is not None:
        building_type = building.client_type or building.client_type_id or ""
    is_multifamily = topic_is_multifamily(
        building_type,
        previous.category_key if previous is not None else None,
    )
    subcategory_id: str | None = None
    participant_ids: list[str] | None = None
    if is_multifamily:
        category_key = (body.category_id or body.category_key or "").strip().casefold()
        topic_client_id = actor.client_id or (previous.client_id if previous else None) or ""
        if body.participant_user_ids is not None:
            participant_ids = _validated_participants(db, topic_client_id, body.participant_user_ids)
        subcategory_id = _validated_multifamily_category(
            db,
            topic_client_id,
            category_key,
            body.subcategory_id,
        )
        if body.due_date is None and previous is not None:
            due_date = previous.due_date
        else:
            due_date = (body.due_date or "").strip() or None
        if due_date is not None:
            try:
                from datetime import date as date_cls

                date_cls.fromisoformat(due_date)
            except ValueError as error:
                raise HTTPException(
                    status_code=422,
                    detail="due_date must be a valid YYYY-MM-DD date.",
                ) from error
        decision = ""
        requires_voting = False
        vote_type = "yes_no"
        vote_options: list = []
        priority_id = body.priority_id or 2
    else:
        category_key = (body.category_key or body.category_id or "").strip()
        if not category_key:
            raise HTTPException(status_code=422, detail="Category is required.")
        decision = (body.decision or "").strip()
        if not decision:
            raise HTTPException(status_code=422, detail="Decision question is required.")
        due_date = (body.due_date or "").strip() or None
        requires_voting = True
        vote_type = body.vote_type
        vote_options = [item.model_dump() for item in body.vote_options]
        priority_id = body.priority_id

    try:
        topic = service.update_topic(
            topic_id,
            body.title,
            body.description,
            category_key,
            body.attachment_name,
            decision,
            priority_id,
            attachments=[item.model_dump() for item in body.attachments],
            vote_type=vote_type,
            vote_options=vote_options,
            due_date=due_date,
            requires_voting=requires_voting,
            subcategory_id=subcategory_id,
            participant_user_ids=participant_ids,
        )
    except TopicNotFound as error:
        raise HTTPException(status_code=404, detail="Topic not found.") from error
    except InvalidVoteOptions as error:
        raise HTTPException(
            status_code=422,
            detail="Custom polls need at least two answer options.",
        ) from error

    if is_multifamily and actor.client_id:
        try:
            get_approval_service(db).requeue_for_topic(
                client_id=actor.client_id,
                topic_id=topic.id,
                category_id=category_key,
                title=topic.title,
                description=topic.description,
            )
            topic = SqlTopicRepository(db).get_topic(topic.id) or topic
        except InvalidApprovalCategory as error:
            raise HTTPException(
                status_code=422,
                detail="Choose one of the building categories.",
            ) from error

    added_people = [
        user_id
        for user_id in (participant_ids or [])
        if previous is None or user_id not in previous.participant_user_ids
    ]
    if added_people:
        try:
            editor = SqlAccessRepository(db).get_user(actor.user_id)
            notify_topic_participants_added(
                db,
                topic=topic,
                client_id=actor.client_id or topic.client_id,
                actor_name=editor.full_name if editor else "",
                user_ids=added_people,
                author_id=actor.user_id,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Participant notices failed for topic %s", topic.id)
    votes = service.list_votes_for_topics([topic.id])
    opinions = service.list_opinions_for_topics([topic.id])
    stored = service.list_attachments_for_topics([topic.id])
    completion = service.list_completion_attachments_for_topics([topic.id])
    confirmations = service.list_confirmations_for_topics([topic.id])
    avatar_by_user = _avatar_by_user_ids(
        db,
        {vote.author_id for vote in votes} | {opinion.author_id for opinion in opinions},
    )
    return _topic_response(
        topic,
        votes,
        opinions,
        stored,
        completion,
        confirmations,
        avatar_by_user=avatar_by_user,
    )


@router.patch("/topics/{topic_id}/status", response_model=TopicResponse)
def move_topic(
    topic_id: str,
    body: MoveTopicRequest,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(require_permission("matters", "comment")),
    _: Actor = Depends(require_committee_member),
    db: Session = Depends(get_db),
) -> TopicResponse:
    """Move one topic. Going to execution requires a responsible person and due date.

    Any committee member (or the client owner) may assign execution once the vote majority
    is met, and may close when Resultado has a Sí majority. Other column moves still need
    ``matters.create``.
    """
    if body.status_id not in {DOING_STATUS_ID, CLOSED_STATUS_ID} and not PermissionPolicy().allows(
        actor.permissions,
        "matters",
        "create",
    ):
        raise HTTPException(status_code=403, detail="Forbidden.")
    from app.repositories.agreement_repository import SqlAgreementRepository
    from app.repositories.client_repository import SqlClientRepository
    from app.repositories.management_repository import SqlManagementRepository
    from app.repositories.notification_repository import SqlNotificationRepository
    from app.services.agreement_service import AgreementService
    from app.services.management_service import ManagementService
    from app.services.management_task_email import notify_management_task_assigned_email

    if body.status_id == DOING_STATUS_ID:
        if not body.assignee_user_id or not body.start_date or not body.due_date:
            raise HTTPException(
                status_code=422,
                detail="Assignee, start date, and due date are required to start execution.",
            )
        if body.due_date < body.start_date:
            raise HTTPException(
                status_code=422,
                detail="Due date cannot be before start date.",
            )
    committee_size = SqlCommitteeRepository(db).count_voter_seats(actor.client_id)
    previous = SqlTopicRepository(db).get_topic(topic_id)
    previous_status_id = previous.status_id if previous is not None else None
    try:
        topic = service.move_topic(topic_id, body.status_id, committee_size=committee_size)
    except TopicNotFound as error:
        raise HTTPException(status_code=404, detail="Topic not found.") from error
    except InvalidTopicStatus as error:
        raise HTTPException(status_code=422, detail="Invalid topic status.") from error
    except CompletionNotSubmitted as error:
        raise HTTPException(
            status_code=409,
            detail="Completion evidence is required before closing.",
        ) from error
    except CompletionQuorumNotMet as error:
        raise HTTPException(
            status_code=409,
            detail="At least 50% of the committee must confirm completion before closing.",
        ) from error
    except ExecutionQuorumNotMet as error:
        raise HTTPException(
            status_code=409,
            detail="At least 50% of the committee must approve before assigning execution.",
        ) from error

    if previous_status_id is not None and previous_status_id != topic.status_id:
        actor_user = SqlAccessRepository(db).get_user(actor.user_id)
        notify_topic_status_changed(
            db,
            topic=topic,
            previous_status_id=previous_status_id,
            client_id=actor.client_id,
            actor_name=actor_user.full_name if actor_user else "",
        )

    if body.status_id == CLOSED_STATUS_ID:
        AgreementService(
            SqlAgreementRepository(db),
            SqlTopicRepository(db),
            SqlClientRepository(db),
            db,
        ).publish_from_topic(topic_id, client_id=actor.client_id)
        # Linked Gestión work can move to Finalizadas once the topic closes.
        if actor.client_id:
            access = SqlAccessRepository(db)
            management = ManagementService(
                SqlManagementRepository(db),
                access=access,
                notifications=SqlNotificationRepository(db),
            )
            for item in management.list_tasks(client_id=actor.client_id):
                if item.topic_id == topic_id and item.status != "done":
                    management.set_status(item.id, "done")

    if body.status_id == DOING_STATUS_ID and body.assignee_user_id and body.start_date and body.due_date:
        SqlTopicRepository(db).save_topic_assignment(
            topic_id,
            body.assignee_user_id,
            body.due_date,
            start_date=body.start_date,
        )
        topic = next(item for item in service.list_topics() if item.id == topic_id)
        client = SqlClientRepository(db).get_client(actor.client_id) if actor.client_id else None
        access = SqlAccessRepository(db)
        assignee = access.get_user(body.assignee_user_id)
        assignee_role = access.get_role(assignee.role_id) if assignee else None
        assignee_role_name = (assignee_role.name if assignee_role else "").casefold()
        # Gestión card for the building owner, administrator, assistant, or caretaker.
        should_open_management = client is not None and (
            body.assignee_user_id == client.admin_user_id
            or assignee_role_name in {"administrator", "admin_assistant", "caretaker"}
        )
        if should_open_management:
            actor_user = access.get_user(actor.user_id)
            management = ManagementService(
                SqlManagementRepository(db),
                access=access,
                notifications=SqlNotificationRepository(db),
            )
            existing = next(
                (
                    item
                    for item in management.list_tasks(client_id=actor.client_id)
                    if item.topic_id == topic.id
                ),
                None,
            )
            if existing is None:
                topic_attachments = service.list_attachments_for_topics([topic.id])
                created_task = management.create_task(
                    subject=topic.title,
                    body=topic.description or topic.decision,
                    created_by_user_id=actor.user_id,
                    created_by_name=actor_user.full_name if actor_user else "",
                    client_id=actor.client_id,
                    client_name=client.name,
                    from_staff=False,
                    priority_id=topic.priority_id,
                    due_date=body.due_date,
                    assignee_user_id=body.assignee_user_id,
                    topic_id=topic.id,
                    attachments=[
                        {"kind": item.kind, "name": item.name, "url": item.url}
                        for item in topic_attachments
                    ]
                    or None,
                )
                # Email every approved workspace administrator, home assistants, and the assignee.
                emailed: set[str] = set()
                for admin in management.list_building_administrators(actor.client_id):
                    if admin.status != "approved" or not admin.email or admin.email in emailed:
                        continue
                    emailed.add(admin.email)
                    notify_management_task_assigned_email(
                        db,
                        to_email=admin.email,
                        to_name=admin.full_name,
                        building_name=client.name,
                        subject=created_task.subject,
                        body=topic.description or topic.decision,
                        actor_name=actor_user.full_name if actor_user else "",
                    )
                roles_by_id = {role.id: role for role in access.list_roles()}
                for building_user in access.list_users():
                    if building_user.client_id != actor.client_id or not building_user.email:
                        continue
                    role = roles_by_id.get(building_user.role_id)
                    if role is None or role.name.casefold() != "admin_assistant":
                        continue
                    email = building_user.email.strip()
                    if not email or email in emailed:
                        continue
                    emailed.add(email)
                    notify_management_task_assigned_email(
                        db,
                        to_email=email,
                        to_name=building_user.full_name,
                        building_name=client.name,
                        subject=created_task.subject,
                        body=topic.description or topic.decision,
                        actor_name=actor_user.full_name if actor_user else "",
                    )
                if assignee is not None and assignee.email and assignee.email not in emailed:
                    notify_management_task_assigned_email(
                        db,
                        to_email=assignee.email,
                        to_name=assignee.full_name,
                        building_name=client.name,
                        subject=created_task.subject,
                        body=topic.description or topic.decision,
                        actor_name=actor_user.full_name if actor_user else "",
                    )

    votes = service.list_votes_for_topics([topic_id])
    opinions = service.list_opinions_for_topics([topic_id])
    refreshed = next((item for item in service.list_topics() if item.id == topic_id), topic)
    completion = service.list_completion_attachments_for_topics([topic_id])
    confirmations = service.list_confirmations_for_topics([topic_id])
    avatar_by_user = _avatar_by_user_ids(
        db,
        {vote.author_id for vote in votes} | {opinion.author_id for opinion in opinions},
    )
    return _topic_response(
        refreshed,
        votes,
        opinions,
        completion_attachments=completion,
        confirmations=confirmations,
        avatar_by_user=avatar_by_user,
    )


@router.delete("/topics/{topic_id}", status_code=204, response_class=Response)
def delete_topic(
    topic_id: str,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(require_permission("matters", "create")),
    _: Actor = Depends(require_committee_member),
    db: Session = Depends(get_db),
) -> Response:
    """Passively archive one topic and notify the client and committee.

    Residential: only Abiertos. Multifamily (Owner / Property Manager): any status.
    """
    from app.domain.multifamily_topics import topic_is_multifamily

    topic = SqlTopicRepository(db).get_topic(topic_id)
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found.") from None
    building = SqlClientRepository(db).get_client(topic.client_id) if topic.client_id else None
    building_type = ""
    if building is not None:
        building_type = building.client_type or building.client_type_id or ""
    is_multifamily = topic_is_multifamily(building_type, topic.category_key)
    if not is_multifamily and topic.status_id != OPEN_STATUS_ID:
        raise HTTPException(
            status_code=409,
            detail="Only topics in Abiertos can be deleted.",
        )
    if is_multifamily and not can_delete_multifamily_topic(
        topic,
        actor_user_id=actor.user_id,
        owner_user_id=building.admin_user_id if building is not None else None,
    ):
        raise HTTPException(
            status_code=403,
            detail="Only the owner can delete topics created by someone else.",
        )
    access = SqlAccessRepository(db)
    user = access.get_user(actor.user_id)
    actor_name = user.full_name if user is not None else "Alguien del comité"
    try:
        service.delete_topic(topic_id)
    except TopicNotFound as error:
        raise HTTPException(status_code=404, detail="Topic not found.") from error
    # Multifamily Owner home / Aprobaciones must not keep a ghost for a deleted Tema.
    from app.repositories.approval_repository import SqlApprovalRepository

    SqlApprovalRepository(db).delete_for_topic(topic_id)
    notify_topic_deleted(
        db,
        topic=topic,
        client_id=actor.client_id or topic.client_id,
        actor_name=actor_name,
    )
    return Response(status_code=204)


@router.post("/topics/{topic_id}/votes", response_model=CastVoteResponse)
def cast_vote(
    topic_id: str,
    body: CastVoteRequest,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(require_permission("matters", "comment")),
    _: Actor = Depends(require_committee_member),
    db: Session = Depends(get_db),
) -> CastVoteResponse:
    """Store or update the actor's vote while the topic is open or waiting."""
    if not is_listed_committee_member(db, actor.user_id):
        raise HTTPException(status_code=403, detail="Only committee voters may vote.")
    access = SqlAccessRepository(db)
    user = next((item for item in access.list_users() if item.id == actor.user_id), None)
    if user is None:
        raise HTTPException(status_code=503, detail="Current user is not available.")
    previous = SqlTopicRepository(db).get_topic(topic_id)
    if previous is not None:
        from app.domain.multifamily_topics import topic_is_multifamily
        from app.repositories.client_repository import SqlClientRepository

        building = (
            SqlClientRepository(db).get_client(previous.client_id)
            if previous.client_id
            else None
        )
        building_type = ""
        if building is not None:
            building_type = building.client_type or building.client_type_id or ""
        if topic_is_multifamily(building_type, previous.category_key):
            raise HTTPException(
                status_code=422,
                detail="Multifamily topics do not use voting.",
            )
    member_count = SqlCommitteeRepository(db).count_voter_seats(actor.client_id)
    settings_service = ClientSettingsService(SqlClientSettingsRepository(db))
    previous_status_id = previous.status_id if previous is not None else None
    reopen_hours = None
    if previous is not None and actor.client_id:
        reopen_hours = settings_service.hours_for_priority(actor.client_id, previous.priority_id)
    votes_before = service.list_votes_for_topics([topic_id]) if previous is not None else []
    quorum_before = previous is not None and execution_quorum_met(
        winning_vote_count(previous, votes_before),
        member_count,
    )
    try:
        topic, vote = service.cast_vote(
            topic_id,
            author_id=actor.user_id,
            author_name=user.full_name,
            choice=body.choice,
            committee_size=member_count,
            reopen_window_hours=reopen_hours,
        )
    except TopicNotFound as error:
        raise HTTPException(status_code=404, detail="Topic not found.") from error
    except InvalidVoteChoice as error:
        raise HTTPException(status_code=422, detail="Invalid vote choice for this poll.") from error
    except VoteAlreadyCast as error:
        raise HTTPException(status_code=409, detail="Vote already cast.") from error
    except VotingWindowClosed as error:
        detail = (
            "Voting has not started yet."
            if error.reason == "not_started"
            else "Voting has ended."
        )
        raise HTTPException(status_code=409, detail=detail) from error
    # Open -> Waiting after a vote is silent; the committee only hears when the vote majority
    # is reached (assign-ready email + bell).
    if (
        previous_status_id is not None
        and previous_status_id != topic.status_id
        and not (previous_status_id == OPEN_STATUS_ID and topic.status_id == WAITING_STATUS_ID)
    ):
        notify_topic_status_changed(
            db,
            topic=topic,
            previous_status_id=previous_status_id,
            client_id=actor.client_id,
            actor_name=user.full_name,
        )
    votes_after = [item for item in votes_before if item.author_id != vote.author_id] + [vote]
    if not quorum_before and is_assign_ready(topic, votes_after, member_count):
        notify_topic_assign_ready(
            db,
            topic=topic,
            client_id=actor.client_id or topic.client_id,
            actor_name=user.full_name,
        )
    elif is_no_consensus(topic, votes_after, member_count) and not topic.no_consensus_notified_at:
        try:
            notify_topic_no_consensus(
                db,
                topic=topic,
                client_id=actor.client_id or topic.client_id,
                actor_name=user.full_name,
            )
            SqlTopicRepository(db).mark_no_consensus_notified(
                topic.id,
                datetime.now(timezone.utc).isoformat(),
            )
        except Exception:  # noqa: BLE001 — vote must succeed even if mail fails
            logger.exception("No-consensus notify failed after vote on %s", topic.id)
    return CastVoteResponse(
        topic_id=topic.id,
        status_id=topic.status_id,
        vote=_vote_response(vote, _avatar_by_user_ids(db, {vote.author_id})),
    )


@router.post("/topics/{topic_id}/opinions", response_model=UpsertOpinionResponse)
def upsert_opinion(
    topic_id: str,
    body: UpsertOpinionRequest,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(require_permission("matters", "comment")),
    _: Actor = Depends(require_committee_member),
    db: Session = Depends(get_db),
) -> UpsertOpinionResponse:
    """Append an opinion message. Listed voters and the client may write many."""
    access = SqlAccessRepository(db)
    user = next((item for item in access.list_users() if item.id == actor.user_id), None)
    if user is None:
        raise HTTPException(status_code=503, detail="Current user is not available.")
    prior_opinions = service.list_opinions_for_topics([topic_id])
    is_first_opinion = len(prior_opinions) == 0
    try:
        opinion = service.create_opinion(
            topic_id,
            author_id=actor.user_id,
            author_name=user.full_name,
            body=body.body,
            reply_to_opinion_id=body.reply_to_opinion_id,
            audio_url=body.audio_url,
            audio_duration_ms=body.audio_duration_ms,
        )
    except TopicNotFound as error:
        raise HTTPException(status_code=404, detail="Topic not found.") from error
    except InvalidTopicStatus as error:
        raise HTTPException(status_code=409, detail="Closed topics are read-only for opinions.") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    try:
        topic = SqlTopicRepository(db).get_topic(topic_id)
        if topic is not None:
            notify_topic_opinion(
                db,
                topic=topic,
                author_id=actor.user_id,
                author_name=user.full_name,
                client_id=actor.client_id or topic.client_id,
                send_email=is_first_opinion,
                opinion_body=opinion.body,
            )
    except Exception:  # noqa: BLE001 — never block writing an opinion on notices
        pass
    by_id = {item.id: item for item in [*prior_opinions, opinion]}
    return UpsertOpinionResponse(
        topic_id=topic_id,
        opinion=_opinion_response(
            opinion,
            by_id=by_id,
            avatars=_avatar_by_user_ids(db, {opinion.author_id}),
        ),
    )


@router.post("/topics/{topic_id}/opinions/seen", response_model=SeenOpinionsResponse)
def mark_opinions_seen(
    topic_id: str,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(require_permission("matters", "comment")),
    _: Actor = Depends(require_committee_member),
    __: None = Depends(forbid_impersonating),
) -> SeenOpinionsResponse:
    """Mark every current opinion of one topic as seen for the signed-in person."""
    try:
        seen_at = service.mark_opinions_seen(topic_id, actor.user_id)
    except TopicNotFound as error:
        raise HTTPException(status_code=404, detail="Topic not found.") from error
    return SeenOpinionsResponse(topic_id=topic_id, last_seen_at=seen_at)


@router.delete("/topics/{topic_id}/opinions/{opinion_id}", status_code=204, response_class=Response)
def delete_opinion(
    topic_id: str,
    opinion_id: str,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(require_permission("matters", "comment")),
    _: Actor = Depends(require_committee_member),
) -> Response:
    """Delete one opinion written by the signed-in person."""
    try:
        service.delete_opinion(topic_id, opinion_id, actor.user_id)
    except TopicNotFound as error:
        raise HTTPException(status_code=404, detail="Opinion not found.") from error
    except InvalidTopicStatus as error:
        raise HTTPException(status_code=409, detail="Closed topics are read-only for opinions.") from error
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    return Response(status_code=204)


@router.post("/topics/{topic_id}/completion", response_model=SubmitCompletionResponse)
def submit_completion(
    topic_id: str,
    body: SubmitCompletionRequest,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(require_permission("matters", "create")),
    _: Actor = Depends(require_committee_member),
    db: Session = Depends(get_db),
) -> SubmitCompletionResponse:
    """Store the solution note and evidence for a topic in execution.

    Only the assigned person may submit Culminación from Temas. Other committee
    members still confirm Resultado separately.
    """
    topics = SqlTopicRepository(db)
    current = topics.get_topic(topic_id)
    building = SqlClientRepository(db).get_client(actor.client_id) if actor.client_id else None
    from app.domain.multifamily_topics import topic_is_multifamily

    is_multifamily = topic_is_multifamily(
        (building.client_type or building.client_type_id) if building else None,
        current.category_key if current else None,
    )
    if current is not None and is_multifamily:
        access = SqlAccessRepository(db)
        actor_user = access.get_user(actor.user_id)
        actor_role = access.get_role(actor_user.role_id) if actor_user else None
        actor_role_name = (actor_role.name if actor_role else "").casefold()
        if actor_role_name not in {"property_manager", "owner", "client"}:
            raise HTTPException(
                status_code=403,
                detail="Only the Property Manager or Owner can submit Resultado for this topic.",
            )
    elif current is not None:
        if not current.assignee_user_id or current.assignee_user_id != actor.user_id:
            raise HTTPException(
                status_code=403,
                detail="Only the assigned person can submit completion for this topic.",
            )
        access = SqlAccessRepository(db)
        assignee = access.get_user(current.assignee_user_id)
        role = access.get_role(assignee.role_id) if assignee else None
        role_name = (role.name if role else "").casefold()
        if role_name not in {"committee", "client"}:
            raise HTTPException(
                status_code=409,
                detail="When the assignee is not the client or committee, completion must be submitted from Gestión.",
            )
    try:
        topic = service.submit_completion(
            topic_id,
            note=body.note,
            attachments=[item.model_dump() for item in body.attachments],
        )
    except TopicNotFound as error:
        raise HTTPException(status_code=404, detail="Topic not found.") from error
    except InvalidTopicStatus as error:
        raise HTTPException(
            status_code=409,
            detail="Completion can only be submitted while the topic is in execution.",
        ) from error
    except CompletionAlreadySubmitted as error:
        raise HTTPException(status_code=409, detail="Completion already submitted.") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if is_multifamily:
        topics.save_topic_status(topic.id, CLOSED_STATUS_ID)
        closed = topics.get_topic(topic.id)
        if closed is not None:
            topic = closed
    completion = service.list_completion_attachments_for_topics([topic.id])
    confirmations = service.list_confirmations_for_topics([topic.id])
    votes = service.list_votes_for_topics([topic.id])
    opinions = service.list_opinions_for_topics([topic.id])
    avatar_by_user = _avatar_by_user_ids(
        db,
        {vote.author_id for vote in votes} | {opinion.author_id for opinion in opinions},
    )
    return SubmitCompletionResponse(
        topic=_topic_response(
            topic,
            votes,
            opinions,
            completion_attachments=completion,
            confirmations=confirmations,
            avatar_by_user=avatar_by_user,
        ),
    )


@router.post("/topics/{topic_id}/confirmations", response_model=ConfirmCompletionResponse)
def confirm_completion(
    topic_id: str,
    body: ConfirmCompletionRequest,
    service: TopicService = Depends(get_topic_service),
    actor: Actor = Depends(require_permission("matters", "comment")),
    _: Actor = Depends(require_committee_member),
    db: Session = Depends(get_db),
) -> ConfirmCompletionResponse:
    """Record a committee Resultado vote (resolved yes/no)."""
    if not is_listed_committee_member(db, actor.user_id):
        raise HTTPException(status_code=403, detail="Only committee voters may confirm.")
    access = SqlAccessRepository(db)
    user = next((item for item in access.list_users() if item.id == actor.user_id), None)
    if user is None:
        raise HTTPException(status_code=503, detail="Current user is not available.")
    committee_size = SqlCommitteeRepository(db).count_voter_seats(actor.client_id)
    try:
        topic, confirmation = service.confirm_completion(
            topic_id,
            author_id=actor.user_id,
            author_name=user.full_name,
            choice=body.choice,
            reason=body.reason,
            committee_size=committee_size,
        )
    except TopicNotFound as error:
        raise HTTPException(status_code=404, detail="Topic not found.") from error
    except InvalidTopicStatus as error:
        raise HTTPException(
            status_code=409,
            detail="Completion can only be confirmed while the topic is in execution.",
        ) from error
    except CompletionNotSubmitted as error:
        raise HTTPException(
            status_code=409,
            detail="Completion evidence is required before confirming.",
        ) from error
    except ConfirmationAlreadyCast as error:
        raise HTTPException(status_code=409, detail="Completion already confirmed.") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    notify_topic_resultado_vote(
        db,
        topic=topic,
        confirmation=confirmation,
        client_id=actor.client_id or topic.client_id,
        actor_name=user.full_name,
    )
    if topic.status_id == CLOSED_STATUS_ID:
        building_id = actor.client_id or topic.client_id
        _publish_agreement_best_effort(
            db,
            topic_id=topic_id,
            client_id=building_id,
        )
        try:
            from app.repositories.management_repository import SqlManagementRepository
            from app.repositories.notification_repository import SqlNotificationRepository
            from app.services.management_service import ManagementService

            if building_id:
                access_repo = SqlAccessRepository(db)
                management = ManagementService(
                    SqlManagementRepository(db),
                    access=access_repo,
                    notifications=SqlNotificationRepository(db),
                )
                for item in management.list_tasks(client_id=building_id):
                    if item.topic_id == topic_id and item.status != "done":
                        management.set_status(item.id, "done")
        except Exception:  # noqa: BLE001 — topic already closed
            logger.exception("Gestión done-sync failed for topic %s", topic_id)
        try:
            notify_topic_status_changed(
                db,
                topic=topic,
                previous_status_id=DOING_STATUS_ID,
                client_id=building_id,
                actor_name=user.full_name,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Close status email failed for topic %s", topic_id)
    completion = service.list_completion_attachments_for_topics([topic_id])
    confirmations = service.list_confirmations_for_topics([topic_id])
    votes = service.list_votes_for_topics([topic_id])
    opinions = service.list_opinions_for_topics([topic_id])
    avatar_by_user = _avatar_by_user_ids(
        db,
        {vote.author_id for vote in votes} | {opinion.author_id for opinion in opinions},
    )
    return ConfirmCompletionResponse(
        topic_id=topic_id,
        confirmation=_confirmation_response(confirmation),
        topic=_topic_response(
            topic,
            votes,
            opinions,
            [],
            completion,
            confirmations,
            avatar_by_user=avatar_by_user,
        ),
    )
