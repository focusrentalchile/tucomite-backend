"""Legal cases for a building (client / committee create; legal counsel works them)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class LegalCaseAttachmentRecord:
    """One file attached to a legal case or to a message in its thread."""

    id: str
    case_id: str
    kind: str
    name: str
    url: str
    message_id: str | None = None


@dataclass(frozen=True)
class LegalCaseMessageRecord:
    """One message on a legal case thread."""

    id: str
    case_id: str
    author_user_id: str
    author_name: str
    body: str
    from_legal: bool
    created_at: str
    attachments: tuple[LegalCaseAttachmentRecord, ...] = ()
    audio_url: str | None = None
    audio_duration_ms: int | None = None


@dataclass(frozen=True)
class LegalCaseRecord:
    """A legal case owned by one building."""

    id: str
    client_id: str
    title: str
    description: str
    created_at: str
    created_by_user_id: str


@dataclass(frozen=True)
class LegalCaseInboxState:
    """Inbox fields for one case relative to the signed-in viewer."""

    has_unread: bool
    last_activity_at: str
    last_message_preview: str


class LegalCaseNotFound(Exception):
    """Raised when a legal case id does not exist for the building."""
