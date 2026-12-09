"""Unit tests for legal inbox unread state."""

from app.domain.legal import LegalCaseMessageRecord, LegalCaseRecord
from app.services.legal_service import LegalService


class FakeLegalRepository:
    def __init__(self) -> None:
        self.latest: dict[str, LegalCaseMessageRecord] = {}
        self.seen: dict[str, str] = {}
        self.marked: list[tuple[str, str]] = []

    def list_latest_messages(self, case_ids: list[str]) -> dict[str, LegalCaseMessageRecord]:
        return {case_id: self.latest[case_id] for case_id in case_ids if case_id in self.latest}

    def list_last_seen_at(self, user_id: str, case_ids: list[str]) -> dict[str, str]:
        _ = user_id
        return {case_id: self.seen[case_id] for case_id in case_ids if case_id in self.seen}

    def mark_case_seen(self, user_id: str, case_id: str) -> str:
        self.marked.append((user_id, case_id))
        self.seen[case_id] = "2026-11-06T12:00:00Z"
        return self.seen[case_id]


def _case(case_id: str = "c1") -> LegalCaseRecord:
    return LegalCaseRecord(
        id=case_id,
        client_id="client-1",
        title="Consulta",
        description="Detalle",
        created_at="2026-11-01T10:00:00Z",
        created_by_user_id="u-client",
    )


def _message(*, from_legal: bool, created_at: str) -> LegalCaseMessageRecord:
    return LegalCaseMessageRecord(
        id="m1",
        case_id="c1",
        author_user_id="u-legal" if from_legal else "u-client",
        author_name="Abogada",
        body="Respuesta legal",
        from_legal=from_legal,
        created_at=created_at,
    )


def test_client_sees_unread_when_legal_replies() -> None:
    repo = FakeLegalRepository()
    repo.latest["c1"] = _message(from_legal=True, created_at="2026-11-05T12:00:00Z")
    service = LegalService(repo)  # type: ignore[arg-type]

    states = service.inbox_states_for([_case()], user_id="u-client", viewer_is_legal=False)
    assert states["c1"].has_unread is True
    assert states["c1"].last_message_preview == "Respuesta legal"


def test_client_clears_unread_after_seen() -> None:
    repo = FakeLegalRepository()
    repo.latest["c1"] = _message(from_legal=True, created_at="2026-11-05T12:00:00Z")
    repo.seen["c1"] = "2026-11-06T12:00:00Z"
    service = LegalService(repo)  # type: ignore[arg-type]

    states = service.inbox_states_for([_case()], user_id="u-client", viewer_is_legal=False)
    assert states["c1"].has_unread is False


def test_counsel_sees_unread_on_new_case_without_messages() -> None:
    repo = FakeLegalRepository()
    service = LegalService(repo)  # type: ignore[arg-type]

    states = service.inbox_states_for([_case()], user_id="u-legal", viewer_is_legal=True)
    assert states["c1"].has_unread is True
