"""Unit tests for building legal cases and counsel workflow."""

from app.domain.legal import (
    LegalCaseAttachmentRecord,
    LegalCaseMessageRecord,
    LegalCaseNotFound,
    LegalCaseRecord,
)
from app.services.legal_service import LegalService


class _MemoryLegalRepository:
    def __init__(self) -> None:
        self.cases: dict[str, LegalCaseRecord] = {}
        self.attachments: dict[str, list[LegalCaseAttachmentRecord]] = {}
        self.messages: dict[str, list[LegalCaseMessageRecord]] = {}

    def list_cases(
        self,
        client_id: str,
        *,
        created_by_user_id: str | None = None,
    ) -> list[LegalCaseRecord]:
        rows = [item for item in self.cases.values() if item.client_id == client_id]
        if created_by_user_id:
            rows = [item for item in rows if item.created_by_user_id == created_by_user_id]
        return rows

    def get_case(self, case_id: str) -> LegalCaseRecord | None:
        return self.cases.get(case_id)

    def create_case(self, case: LegalCaseRecord) -> LegalCaseRecord:
        self.cases[case.id] = case
        return case

    def update_case(self, case: LegalCaseRecord) -> LegalCaseRecord:
        self.cases[case.id] = case
        return case

    def delete_case(self, case_id: str) -> None:
        self.cases.pop(case_id, None)
        self.attachments.pop(case_id, None)
        self.messages.pop(case_id, None)

    def list_attachments_for_cases(self, case_ids: list[str]) -> list[LegalCaseAttachmentRecord]:
        rows: list[LegalCaseAttachmentRecord] = []
        for case_id in case_ids:
            rows.extend(
                item for item in self.attachments.get(case_id, []) if item.message_id is None
            )
        return rows

    def replace_attachments(
        self,
        case_id: str,
        attachments: list[LegalCaseAttachmentRecord],
    ) -> None:
        kept = [item for item in self.attachments.get(case_id, []) if item.message_id is not None]
        self.attachments[case_id] = kept + attachments

    def list_messages(self, case_id: str) -> list[LegalCaseMessageRecord]:
        return list(self.messages.get(case_id, []))

    def add_message(self, message: LegalCaseMessageRecord) -> LegalCaseMessageRecord:
        self.messages.setdefault(message.case_id, []).append(message)
        if message.attachments:
            self.attachments.setdefault(message.case_id, []).extend(message.attachments)
        return message


def test_create_open_and_message_without_status() -> None:
    service = LegalService(_MemoryLegalRepository())
    created = service.create_case(
        client_id="c1",
        created_by_user_id="u1",
        title="Contrato",
        description="Revisión",
    )
    opened = service.open_case(created.id, client_id="c1")
    assert opened.id == created.id

    case, message = service.add_message(
        created.id,
        client_id="c1",
        author_user_id="legal-1",
        author_name="Legal",
        body="Estamos revisando.",
        from_legal=True,
    )
    assert case.id == created.id
    assert message.body == "Estamos revisando."


def test_client_and_legal_can_exchange_messages_with_attachments() -> None:
    service = LegalService(_MemoryLegalRepository())
    created = service.create_case(
        client_id="c1",
        created_by_user_id="u1",
        title="Consulta gratuita",
        description="ruidos molestos",
    )
    _, client_message = service.add_message(
        created.id,
        client_id="c1",
        author_user_id="u1",
        author_name="Cliente",
        body="Adjunto el audio",
        from_legal=False,
        attachments=[{"kind": "file", "name": "audio.mp3", "url": "data:audio/mpeg;base64,xx"}],
    )
    assert client_message.from_legal is False
    assert len(client_message.attachments) == 1
    assert client_message.attachments[0].name == "audio.mp3"

    _, legal_message = service.add_message(
        created.id,
        client_id="c1",
        author_user_id="legal-1",
        author_name="Legal",
        body="Recibido, revisamos el caso.",
        from_legal=True,
        attachments=[{"kind": "file", "name": "respuesta.pdf", "url": "data:application/pdf;base64,yy"}],
    )
    assert legal_message.from_legal is True
    thread = service.list_messages(created.id, client_id="c1")
    assert len(thread) == 2
    assert thread[0].attachments[0].message_id == client_message.id


def test_message_can_be_voice_only() -> None:
    service = LegalService(_MemoryLegalRepository())
    created = service.create_case(
        client_id="c1",
        created_by_user_id="u1",
        title="Consulta",
        description="Hola",
    )
    _, message = service.add_message(
        created.id,
        client_id="c1",
        author_user_id="u1",
        author_name="Cliente",
        body="",
        from_legal=False,
        audio_url="data:audio/webm;base64,xx",
        audio_duration_ms=1200,
    )
    assert message.audio_url is not None
    assert message.audio_duration_ms == 1200


def test_message_requires_body_or_attachments() -> None:
    service = LegalService(_MemoryLegalRepository())
    created = service.create_case(
        client_id="c1",
        created_by_user_id="u1",
        title="Caso",
        description="Detalle",
    )
    try:
        service.add_message(
            created.id,
            client_id="c1",
            author_user_id="u1",
            author_name="Cliente",
            body="   ",
            from_legal=False,
            attachments=[],
        )
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_update_and_delete_require_same_building() -> None:
    service = LegalService(_MemoryLegalRepository())
    created = service.create_case(
        client_id="c1",
        created_by_user_id="u1",
        title="Caso",
        description="Detalle",
    )
    try:
        service.update_case(created.id, client_id="other", title="X", description="Y")
        raise AssertionError("expected LegalCaseNotFound")
    except LegalCaseNotFound:
        pass
    try:
        service.delete_case(created.id, client_id="other")
        raise AssertionError("expected LegalCaseNotFound")
    except LegalCaseNotFound:
        pass


def test_list_cases_can_filter_to_author_and_access_rules() -> None:
    service = LegalService(_MemoryLegalRepository())
    mine = service.create_case(
        client_id="c1",
        created_by_user_id="u1",
        title="Mia",
        description="Solo yo",
    )
    service.create_case(
        client_id="c1",
        created_by_user_id="u2",
        title="Ajena",
        description="De otro",
    )

    all_cases = service.list_cases("c1")
    assert len(all_cases) == 2

    own_cases = service.list_cases("c1", created_by_user_id="u1")
    assert [item.id for item in own_cases] == [mine.id]

    assert service.can_access_case(mine, actor_user_id="u1", is_legal_counsel=False) is True
    assert service.can_access_case(mine, actor_user_id="u2", is_legal_counsel=False) is False
    assert service.can_access_case(mine, actor_user_id="legal-1", is_legal_counsel=True) is True
