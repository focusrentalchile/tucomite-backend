"""Create, list, update, and work building legal cases."""

from datetime import datetime, timezone
from uuid import uuid4

from app.domain.legal import (
    LegalCaseAttachmentRecord,
    LegalCaseInboxState,
    LegalCaseMessageRecord,
    LegalCaseNotFound,
    LegalCaseRecord,
)
from app.repositories.legal_repository import LegalRepository

ATTACHMENT_KINDS = frozenset({"image", "video", "file"})


def _parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


class LegalService:
    """Application rules for legal cases scoped to one building."""

    def __init__(self, repository: LegalRepository) -> None:
        self._repository = repository

    def list_cases(
        self,
        client_id: str,
        *,
        created_by_user_id: str | None = None,
    ) -> list[LegalCaseRecord]:
        """Return building cases, or only one author's when created_by_user_id is set."""
        return self._repository.list_cases(client_id, created_by_user_id=created_by_user_id)

    def list_all_cases(self) -> list[LegalCaseRecord]:
        """Return every legal case across all buildings (platform counsel inbox)."""
        return self._repository.list_all_cases()

    def list_attachments_for_cases(self, case_ids: list[str]) -> list[LegalCaseAttachmentRecord]:
        """Return case-level attachments for the given cases."""
        return self._repository.list_attachments_for_cases(case_ids)

    def inbox_states_for(
        self,
        cases: list[LegalCaseRecord],
        *,
        user_id: str,
        viewer_is_legal: bool,
    ) -> dict[str, LegalCaseInboxState]:
        """Build unread/activity fields for the signed-in viewer."""
        case_ids = [case.id for case in cases]
        latest = self._repository.list_latest_messages(case_ids)
        seen = self._repository.list_last_seen_at(user_id, case_ids)
        out: dict[str, LegalCaseInboxState] = {}
        for case in cases:
            message = latest.get(case.id)
            last_activity_at = message.created_at if message is not None else case.created_at
            if message is None:
                preview = ""
            elif message.body.strip():
                preview = message.body.strip()
            elif message.audio_url:
                preview = "Nota de voz"
            else:
                preview = ""
            if viewer_is_legal:
                from_other_side = message is None or not message.from_legal
            else:
                from_other_side = message is not None and message.from_legal
            last_seen = seen.get(case.id)
            if not from_other_side:
                has_unread = False
            elif last_seen is None:
                has_unread = True
            else:
                activity = _parse_utc(last_activity_at)
                seen_at = _parse_utc(last_seen)
                has_unread = activity is not None and seen_at is not None and activity > seen_at
            out[case.id] = LegalCaseInboxState(
                has_unread=has_unread,
                last_activity_at=last_activity_at,
                last_message_preview=preview[:180],
            )
        return out

    def mark_case_seen(self, case_id: str, user_id: str) -> str:
        """Mark one case thread as read for the viewer."""
        return self._repository.mark_case_seen(user_id, case_id)

    def list_messages(
        self,
        case_id: str,
        *,
        client_id: str | None = None,
    ) -> list[LegalCaseMessageRecord]:
        """Return the message thread for one case (building-scoped unless counsel omits client_id)."""
        current = self._require_case(case_id, client_id)
        return self._repository.list_messages(current.id)

    def create_case(
        self,
        *,
        client_id: str,
        created_by_user_id: str,
        title: str,
        description: str,
        attachments: list[dict[str, str]] | None = None,
    ) -> LegalCaseRecord:
        """Store a new legal case."""
        case_id = str(uuid4())
        record = self._repository.create_case(
            LegalCaseRecord(
                id=case_id,
                client_id=client_id,
                title=title.strip(),
                description=description.strip(),
                created_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                created_by_user_id=created_by_user_id,
            ),
        )
        self._repository.replace_attachments(case_id, self._normalize_attachments(case_id, attachments))
        return record

    def update_case(
        self,
        case_id: str,
        *,
        client_id: str | None = None,
        title: str,
        description: str,
        attachments: list[dict[str, str]] | None = None,
    ) -> LegalCaseRecord:
        """Update title/description for one case (building-scoped unless counsel omits client_id)."""
        current = self._require_case(case_id, client_id)
        updated = self._repository.update_case(
            LegalCaseRecord(
                id=current.id,
                client_id=current.client_id,
                title=title.strip(),
                description=description.strip(),
                created_at=current.created_at,
                created_by_user_id=current.created_by_user_id,
            ),
        )
        if attachments is not None:
            self._repository.replace_attachments(
                case_id,
                self._normalize_attachments(case_id, attachments),
            )
        return updated

    def open_case(
        self,
        case_id: str,
        *,
        client_id: str | None = None,
        viewer_user_id: str | None = None,
    ) -> LegalCaseRecord:
        """Return one case and mark it seen for the viewer when provided."""
        current = self._require_case(case_id, client_id)
        if viewer_user_id:
            self._repository.mark_case_seen(viewer_user_id, current.id)
        return current

    def add_message(
        self,
        case_id: str,
        *,
        client_id: str | None = None,
        author_user_id: str,
        author_name: str,
        body: str,
        from_legal: bool,
        attachments: list[dict[str, str]] | None = None,
        audio_url: str | None = None,
        audio_duration_ms: int | None = None,
    ) -> tuple[LegalCaseRecord, LegalCaseMessageRecord]:
        """Post a message (with optional files or voice note) on a legal case thread."""
        current = self._require_case(case_id, client_id)
        cleaned = body.strip()
        files = self._normalize_attachments(current.id, attachments, message_id=None)
        audio = (audio_url or "").strip() or None
        duration = audio_duration_ms if audio and audio_duration_ms and audio_duration_ms > 0 else None
        if not cleaned and not files and not audio:
            raise ValueError("Message body, attachments, or voice note are required.")
        message_id = str(uuid4())
        message_attachments = tuple(
            LegalCaseAttachmentRecord(
                id=item.id,
                case_id=current.id,
                kind=item.kind,
                name=item.name,
                url=item.url,
                message_id=message_id,
            )
            for item in files
        )
        message = self._repository.add_message(
            LegalCaseMessageRecord(
                id=message_id,
                case_id=current.id,
                author_user_id=author_user_id,
                author_name=author_name.strip(),
                body=cleaned,
                from_legal=from_legal,
                created_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                attachments=message_attachments,
                audio_url=audio,
                audio_duration_ms=duration,
            ),
        )
        return current, message

    def delete_case(self, case_id: str, *, client_id: str | None = None) -> None:
        """Delete one case (building-scoped unless counsel omits client_id)."""
        current = self._require_case(case_id, client_id)
        self._repository.delete_case(current.id)

    def _require_case(self, case_id: str, client_id: str | None = None) -> LegalCaseRecord:
        current = self._repository.get_case(case_id)
        if current is None:
            raise LegalCaseNotFound(case_id)
        if client_id is not None and current.client_id != client_id:
            raise LegalCaseNotFound(case_id)
        return current

    def _normalize_attachments(
        self,
        case_id: str,
        attachments: list[dict[str, str]] | None,
        *,
        message_id: str | None = None,
    ) -> list[LegalCaseAttachmentRecord]:
        if not attachments:
            return []
        rows: list[LegalCaseAttachmentRecord] = []
        for item in attachments:
            kind = (item.get("kind") or "file").strip().lower()
            if kind not in ATTACHMENT_KINDS:
                kind = "file"
            name = (item.get("name") or "").strip()
            url = (item.get("url") or "").strip()
            if not name or not url:
                continue
            rows.append(
                LegalCaseAttachmentRecord(
                    id=str(uuid4()),
                    case_id=case_id,
                    kind=kind,
                    name=name,
                    url=url,
                    message_id=message_id,
                ),
            )
        return rows
