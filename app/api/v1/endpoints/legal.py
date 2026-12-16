"""Legal case endpoints for committee, building owners, and platform legal counsel."""

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import Actor, get_db, is_impersonating, require_permission
from app.domain.legal import (
    LegalCaseAttachmentRecord,
    LegalCaseInboxState,
    LegalCaseMessageRecord,
    LegalCaseNotFound,
    LegalCaseRecord,
)
from app.domain.notifications import NotificationRecord
from app.repositories.access_repository import SqlAccessRepository
from app.repositories.legal_repository import SqlLegalRepository
from app.repositories.notification_repository import SqlNotificationRepository
from app.schemas.legal import (
    CreateLegalCaseMessageRequest,
    CreateLegalCaseRequest,
    LegalCaseAttachmentResponse,
    LegalCaseListResponse,
    LegalCaseMessageResponse,
    LegalCaseResponse,
    UpdateLegalCaseRequest,
)
from app.services.legal_notification_email import send_legal_inbox_email
from app.services.legal_service import LegalService

router = APIRouter(tags=["legal"])


def _attachment(item: LegalCaseAttachmentRecord) -> LegalCaseAttachmentResponse:
    kind = item.kind if item.kind in {"image", "video", "file"} else "file"
    return LegalCaseAttachmentResponse(id=item.id, kind=kind, name=item.name, url=item.url)  # type: ignore[arg-type]


def _message(item: LegalCaseMessageRecord) -> LegalCaseMessageResponse:
    return LegalCaseMessageResponse(
        id=item.id,
        author_user_id=item.author_user_id,
        author_name=item.author_name,
        body=item.body,
        from_legal=item.from_legal,
        created_at=item.created_at,
        attachments=[_attachment(file) for file in item.attachments],
        audio_url=item.audio_url,
        audio_duration_ms=item.audio_duration_ms,
    )


def _case_response(
    case: LegalCaseRecord,
    attachments: list[LegalCaseAttachmentRecord],
    messages: list[LegalCaseMessageRecord] | None = None,
    *,
    inbox: LegalCaseInboxState | None = None,
) -> LegalCaseResponse:
    return LegalCaseResponse(
        id=case.id,
        title=case.title,
        description=case.description,
        created_at=case.created_at,
        attachments=[_attachment(item) for item in attachments],
        messages=[_message(item) for item in (messages or [])],
        has_unread=inbox.has_unread if inbox else False,
        last_activity_at=inbox.last_activity_at if inbox else case.created_at,
        last_message_preview=inbox.last_message_preview if inbox else "",
    )


def _service(db: Session) -> LegalService:
    return LegalService(SqlLegalRepository(db))


def _actor_is_legal_counsel(actor: Actor) -> bool:
    """Platform legal counsel is not tied to one building."""
    return "legal.reply" in actor.permissions


def _case_scope_client_id(actor: Actor) -> str | None:
    """Building users are scoped to their client; counsel may open any case."""
    if _actor_is_legal_counsel(actor):
        return None
    return actor.client_id


def _notify(
    db: Session,
    *,
    user_id: str,
    kind: str,
    title: str,
    body: str,
) -> None:
    notifications = SqlNotificationRepository(db)
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    notifications.add(
        NotificationRecord(
            id=str(uuid4()),
            user_id=user_id,
            kind=kind,
            title=title,
            body=body,
            created_at=now,
            read_at=None,
        ),
    )


def _notify_legal_counsel(db: Session, *, case: LegalCaseRecord) -> None:
    """In-app notice to every legal user, plus email to the configured inbox."""
    access = SqlAccessRepository(db)
    roles = {role.name: role.id for role in access.list_roles()}
    legal_role_id = roles.get("legal")
    if legal_role_id:
        for user in access.list_users():
            if user.role_id != legal_role_id:
                continue
            _notify(
                db,
                user_id=user.id,
                kind="legal_case_created",
                title="Nueva cotización de asesoría legal",
                body=f"Se solicitó «{case.title}». Revísalo en Mensajes.",
            )
    send_legal_inbox_email(
        db,
        case=case,
        subject=f"Nueva consulta legal: {case.title}",
        intro="Hay una nueva solicitud de asesoría legal en Tu Comité.",
        detail=case.description or case.title,
    )


def _notify_message_recipients(
    db: Session,
    *,
    case: LegalCaseRecord,
    from_legal: bool,
    author_user_id: str,
    message_body: str = "",
) -> None:
    """Notify the other side: bell for the client, bell + email for legal."""
    access = SqlAccessRepository(db)
    if from_legal:
        if case.created_by_user_id and case.created_by_user_id != author_user_id:
            _notify(
                db,
                user_id=case.created_by_user_id,
                kind="legal_case_message",
                title="Respuesta del equipo legal",
                body=f"Hay un nuevo mensaje en «{case.title}».",
            )
        return
    roles = {role.name: role.id for role in access.list_roles()}
    legal_role_id = roles.get("legal")
    if legal_role_id:
        for user in access.list_users():
            if user.role_id != legal_role_id:
                continue
            if user.id == author_user_id:
                continue
            _notify(
                db,
                user_id=user.id,
                kind="legal_case_message",
                title="Nuevo mensaje en consulta legal",
                body=f"Hay un nuevo mensaje en «{case.title}».",
            )
    send_legal_inbox_email(
        db,
        case=case,
        subject=f"Nuevo mensaje legal: {case.title}",
        intro="Alguien escribió en una consulta legal de Tu Comité.",
        detail=message_body.strip() or case.description or case.title,
    )


@router.get("/legal-cases", response_model=LegalCaseListResponse)
def read_legal_cases(
    actor: Actor = Depends(require_permission("legal", "view")),
    db: Session = Depends(get_db),
) -> LegalCaseListResponse:
    """Counsel: every case across buildings. Building users: only their building."""
    service = _service(db)
    viewer_is_legal = _actor_is_legal_counsel(actor)
    if viewer_is_legal:
        cases = service.list_all_cases()
    else:
        if not actor.client_id:
            return LegalCaseListResponse(items=[])
        cases = service.list_cases(actor.client_id)
    by_case: dict[str, list[LegalCaseAttachmentRecord]] = {case.id: [] for case in cases}
    for item in service.list_attachments_for_cases([case.id for case in cases]):
        by_case.setdefault(item.case_id, []).append(item)
    inbox = service.inbox_states_for(
        cases,
        user_id=actor.user_id,
        viewer_is_legal=viewer_is_legal,
    )
    items = [
        _case_response(case, by_case.get(case.id, []), inbox=inbox.get(case.id))
        for case in cases
    ]
    items.sort(
        key=lambda item: (
            0 if item.has_unread else 1,
            -(
                datetime.fromisoformat((item.last_activity_at or item.created_at).replace("Z", "+00:00"))
                .timestamp()
            ),
        ),
    )
    return LegalCaseListResponse(items=items)


@router.post("/legal-cases", response_model=LegalCaseResponse, status_code=201)
def create_legal_case(
    body: CreateLegalCaseRequest,
    request: Request,
    actor: Actor = Depends(require_permission("legal", "view")),
    db: Session = Depends(get_db),
) -> LegalCaseResponse:
    """Create a legal case with optional attachments (client / committee)."""
    if not actor.client_id:
        raise HTTPException(status_code=422, detail="Building context is required.")
    if _actor_is_legal_counsel(actor):
        raise HTTPException(status_code=403, detail="Forbidden.")
    service = _service(db)
    case = service.create_case(
        client_id=actor.client_id,
        created_by_user_id=actor.user_id,
        title=body.title,
        description=body.description,
        attachments=[item.model_dump() for item in body.attachments],
    )
    _notify_legal_counsel(db, case=case)
    if not is_impersonating(request):
        service.mark_case_seen(case.id, actor.user_id)
    stored = service.list_attachments_for_cases([case.id])
    return _case_response(case, stored)


@router.patch("/legal-cases/{case_id}", response_model=LegalCaseResponse)
def update_legal_case(
    case_id: str,
    body: UpdateLegalCaseRequest,
    actor: Actor = Depends(require_permission("legal", "view")),
    db: Session = Depends(get_db),
) -> LegalCaseResponse:
    """Update a legal case (building-scoped for clients; any case for counsel)."""
    scope = _case_scope_client_id(actor)
    if scope is None and not _actor_is_legal_counsel(actor):
        raise HTTPException(status_code=422, detail="Building context is required.")
    service = _service(db)
    try:
        case = service.update_case(
            case_id,
            client_id=scope,
            title=body.title,
            description=body.description,
            attachments=[item.model_dump() for item in body.attachments],
        )
    except LegalCaseNotFound as error:
        raise HTTPException(status_code=404, detail="Legal case not found.") from error
    stored = service.list_attachments_for_cases([case.id])
    return _case_response(case, stored)


@router.post("/legal-cases/{case_id}/open", response_model=LegalCaseResponse)
def open_legal_case(
    case_id: str,
    request: Request,
    actor: Actor = Depends(require_permission("legal", "view")),
    db: Session = Depends(get_db),
) -> LegalCaseResponse:
    """Open a case ticket and return its message thread."""
    scope = _case_scope_client_id(actor)
    if scope is None and not _actor_is_legal_counsel(actor):
        raise HTTPException(status_code=422, detail="Building context is required.")
    service = _service(db)
    try:
        case = service.open_case(
            case_id,
            client_id=scope,
            # Ghost sessions must not clear unread badges for the real person.
            viewer_user_id=None if is_impersonating(request) else actor.user_id,
        )
        messages = service.list_messages(case_id, client_id=scope)
    except LegalCaseNotFound as error:
        raise HTTPException(status_code=404, detail="Legal case not found.") from error
    stored = service.list_attachments_for_cases([case.id])
    return _case_response(case, stored, messages)


@router.get("/legal-cases/{case_id}/messages", response_model=list[LegalCaseMessageResponse])
def read_legal_case_messages(
    case_id: str,
    actor: Actor = Depends(require_permission("legal", "view")),
    db: Session = Depends(get_db),
) -> list[LegalCaseMessageResponse]:
    """Return the message thread for one case."""
    scope = _case_scope_client_id(actor)
    if scope is None and not _actor_is_legal_counsel(actor):
        raise HTTPException(status_code=422, detail="Building context is required.")
    service = _service(db)
    try:
        messages = service.list_messages(case_id, client_id=scope)
    except LegalCaseNotFound as error:
        raise HTTPException(status_code=404, detail="Legal case not found.") from error
    return [_message(item) for item in messages]


@router.post(
    "/legal-cases/{case_id}/messages",
    response_model=LegalCaseResponse,
    status_code=201,
)
def create_legal_case_message(
    case_id: str,
    body: CreateLegalCaseMessageRequest,
    request: Request,
    actor: Actor = Depends(require_permission("legal", "view")),
    db: Session = Depends(get_db),
) -> LegalCaseResponse:
    """Post a ticket message from the client/committee or legal counsel."""
    scope = _case_scope_client_id(actor)
    if scope is None and not _actor_is_legal_counsel(actor):
        raise HTTPException(status_code=422, detail="Building context is required.")
    access = SqlAccessRepository(db)
    user = access.get_user(actor.user_id)
    service = _service(db)
    from_legal = _actor_is_legal_counsel(actor)
    try:
        case, _ = service.add_message(
            case_id,
            client_id=scope,
            author_user_id=actor.user_id,
            author_name=user.full_name if user else "",
            body=body.body,
            from_legal=from_legal,
            attachments=[item.model_dump() for item in body.attachments],
            audio_url=body.audio_url,
            audio_duration_ms=body.audio_duration_ms,
        )
        messages = service.list_messages(case_id, client_id=scope)
        if not is_impersonating(request):
            service.mark_case_seen(case.id, actor.user_id)
    except LegalCaseNotFound as error:
        raise HTTPException(status_code=404, detail="Legal case not found.") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    _notify_message_recipients(
        db,
        case=case,
        from_legal=from_legal,
        author_user_id=actor.user_id,
        message_body=body.body,
    )
    stored = service.list_attachments_for_cases([case.id])
    return _case_response(case, stored, messages)


@router.delete("/legal-cases/{case_id}", status_code=204, response_class=Response)
def delete_legal_case(
    case_id: str,
    actor: Actor = Depends(require_permission("legal", "view")),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a legal case (building-scoped for clients; any case for counsel)."""
    scope = _case_scope_client_id(actor)
    if scope is None and not _actor_is_legal_counsel(actor):
        raise HTTPException(status_code=422, detail="Building context is required.")
    service = _service(db)
    try:
        service.delete_case(case_id, client_id=scope)
    except LegalCaseNotFound as error:
        raise HTTPException(status_code=404, detail="Legal case not found.") from error
    return Response(status_code=204)

