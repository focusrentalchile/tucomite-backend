"""Owner approval for multifamily Temas (no voting)."""

from __future__ import annotations

from dataclasses import replace

from app.domain.approvals import (
    APPROVAL_STATUS_APPROVED,
    APPROVAL_STATUS_PENDING,
    APPROVAL_STATUS_REJECTED,
    ApprovalRecord,
)
from app.domain.topics import DOING_STATUS_ID, WAITING_STATUS_ID, TopicRecord
from app.services.approval_service import ApprovalService


class MemoryApprovals:
    def __init__(self) -> None:
        self.rows: dict[str, ApprovalRecord] = {}

    def list_for_client(self, client_id: str) -> list[ApprovalRecord]:
        return [row for row in self.rows.values() if row.client_id == client_id]

    def get(self, approval_id: str) -> ApprovalRecord | None:
        return self.rows.get(approval_id)

    def get_latest_for_topic(self, topic_id: str) -> ApprovalRecord | None:
        matches = [row for row in self.rows.values() if row.topic_id == topic_id]
        return matches[-1] if matches else None

    def add(self, record: ApprovalRecord) -> ApprovalRecord:
        self.rows[record.approval_id] = record
        return record

    def save(self, record: ApprovalRecord) -> ApprovalRecord:
        self.rows[record.approval_id] = record
        return record

    def delete_for_topic(self, topic_id: str) -> int:
        before = len(self.rows)
        self.rows = {
            key: row for key, row in self.rows.items() if row.topic_id != topic_id
        }
        return before - len(self.rows)


class MemoryTopics:
    def __init__(self) -> None:
        self.topics: dict[str, TopicRecord] = {}

    def get_topic(self, topic_id: str) -> TopicRecord | None:
        return self.topics.get(topic_id)

    def save_topic_status(self, topic_id: str, status_id: int) -> None:
        current = self.topics[topic_id]
        self.topics[topic_id] = replace(current, status_id=status_id)

    def save_topic_rejection(self, topic_id: str, reason: str | None) -> None:
        current = self.topics[topic_id]
        self.topics[topic_id] = replace(current, rejection_reason=reason)

    def add_topic(self, topic: TopicRecord) -> None:
        self.topics[topic.id] = topic

    def replace_attachments(self, *_args, **_kwargs) -> None:
        return None


def _waiting_topic(topic_id: str = "topic-1") -> TopicRecord:
    return TopicRecord(
        id=topic_id,
        title="Gasto aseo",
        description="Sube el ítem.",
        category_key="expense",
        attachment_name="",
        decision="",
        status_id=WAITING_STATUS_ID,
        priority_id=2,
    )


def test_create_for_topic_queues_pending_owner_approval() -> None:
    approvals = MemoryApprovals()
    service = ApprovalService(approvals)
    created = service.create_for_topic(
        client_id="client-1",
        topic_id="topic-1",
        category_id="expense",
        title="Gasto aseo",
        description="Sube el ítem.",
    )
    assert created.status == APPROVAL_STATUS_PENDING
    assert created.topic_id == "topic-1"
    assert created.category_id == "expense"


def test_create_for_topic_with_approved_flag_is_born_accepted() -> None:
    approvals = MemoryApprovals()
    service = ApprovalService(approvals)
    created = service.create_for_topic(
        client_id="client-1",
        topic_id="topic-9",
        category_id="maintenance",
        title="Mantención",
        description="Creado por el propietario.",
        approved=True,
    )
    assert created.status == APPROVAL_STATUS_APPROVED
    assert created.topic_id == "topic-9"


def test_owner_approve_moves_topic_to_doing() -> None:
    approvals = MemoryApprovals()
    topics = MemoryTopics()
    topics.add_topic(_waiting_topic())
    service = ApprovalService(approvals, topic_repository=topics)  # type: ignore[arg-type]
    pending = service.create_for_topic(
        client_id="client-1",
        topic_id="topic-1",
        category_id="price",
        title="Precio parking",
        description="Nuevo valor.",
    )
    decided = service.approve(pending.approval_id, client_id="client-1")
    assert decided.status == APPROVAL_STATUS_APPROVED
    assert topics.get_topic("topic-1").status_id == DOING_STATUS_ID


def test_owner_reject_closes_topic() -> None:
    approvals = MemoryApprovals()
    topics = MemoryTopics()
    topics.add_topic(_waiting_topic("topic-2"))
    service = ApprovalService(approvals, topic_repository=topics)  # type: ignore[arg-type]
    pending = service.create_for_topic(
        client_id="client-1",
        topic_id="topic-2",
        category_id="collection",
        title="Cobranza",
        description="Morosos.",
    )
    decided = service.reject(pending.approval_id, client_id="client-1", reason="Falta cotización.")
    assert decided.status == APPROVAL_STATUS_REJECTED
    assert decided.rejection_reason == "Falta cotización."
    assert topics.get_topic("topic-2").status_id == 4
    assert topics.get_topic("topic-2").rejection_reason == "Falta cotización."


def test_owner_reject_requires_reason() -> None:
    from app.services.approval_service import InvalidRejectionReason

    approvals = MemoryApprovals()
    topics = MemoryTopics()
    topics.add_topic(_waiting_topic("topic-reason"))
    service = ApprovalService(approvals, topic_repository=topics)  # type: ignore[arg-type]
    pending = service.create_for_topic(
        client_id="client-1",
        topic_id="topic-reason",
        category_id="expense",
        title="Gasto",
        description="Sin motivo.",
    )
    try:
        service.reject(pending.approval_id, client_id="client-1", reason="  ")
        raise AssertionError("reject should require a reason")
    except InvalidRejectionReason:
        pass
    assert approvals.get(pending.approval_id).status == APPROVAL_STATUS_PENDING


def test_delete_for_topic_removes_linked_approvals() -> None:
    approvals = MemoryApprovals()
    service = ApprovalService(approvals)
    service.create_for_topic(
        client_id="client-1",
        topic_id="topic-gone",
        category_id="expense",
        title="Borrar",
        description="Debe desaparecer.",
    )
    service.create_for_topic(
        client_id="client-1",
        topic_id="topic-keep",
        category_id="price",
        title="Queda",
        description="Sigue pendiente.",
    )
    removed = approvals.delete_for_topic("topic-gone")
    assert removed == 1
    remaining = approvals.list_for_client("client-1")
    assert len(remaining) == 1
    assert remaining[0].topic_id == "topic-keep"


def test_requeue_after_edit_moves_approved_topic_back_to_waiting() -> None:
    approvals = MemoryApprovals()
    topics = MemoryTopics()
    topics.add_topic(
        replace(_waiting_topic("topic-3"), status_id=DOING_STATUS_ID),
    )
    service = ApprovalService(approvals, topic_repository=topics)  # type: ignore[arg-type]
    first = service.create_for_topic(
        client_id="client-1",
        topic_id="topic-3",
        category_id="expense",
        title="Bomba",
        description="Cotización A",
    )
    service.approve(first.approval_id, client_id="client-1")
    assert topics.get_topic("topic-3").status_id == DOING_STATUS_ID

    requeued = service.requeue_for_topic(
        client_id="client-1",
        topic_id="topic-3",
        category_id="expense",
        title="Bomba editada",
        description="Cotización B",
    )
    assert requeued.status == APPROVAL_STATUS_PENDING
    assert requeued.title == "Bomba editada"
    assert topics.get_topic("topic-3").status_id == WAITING_STATUS_ID
