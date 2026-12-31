"""Persistence for multifamily approvals."""

from datetime import datetime, timezone
from typing import Protocol
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.approvals import (
    APPROVAL_STATUS_PENDING,
    ApprovalRecord,
)
from app.models.approvals import ApprovalModel
from app.models.topics import TopicModel


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc).isoformat(timespec="seconds")
    return value.isoformat(timespec="seconds")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ApprovalRepository(Protocol):
    """Port used by ApprovalService."""

    def list_for_client(self, client_id: str) -> list[ApprovalRecord]: ...

    def get(self, approval_id: str) -> ApprovalRecord | None: ...

    def get_latest_for_topic(self, topic_id: str) -> ApprovalRecord | None: ...

    def add(self, record: ApprovalRecord) -> ApprovalRecord: ...

    def save(self, record: ApprovalRecord) -> ApprovalRecord: ...

    def delete_for_topic(self, topic_id: str) -> int: ...


class SqlApprovalRepository:
    """SQLAlchemy adapter for approvals."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_client(self, client_id: str) -> list[ApprovalRecord]:
        """List approvals for a building, hiding ones whose Tema was deleted."""
        rows = list(
            self._session.scalars(
                select(ApprovalModel)
                .where(ApprovalModel.client_id == client_id)
                .order_by(ApprovalModel.created_at.desc()),
            ).all(),
        )
        if not rows:
            return []
        topic_ids = [row.topic_id for row in rows if row.topic_id]
        deleted_topic_ids: set[str] = set()
        if topic_ids:
            # Separate query (not outerjoin): avoids MySQL/SQLAlchemy 500s seen on prod list.
            try:
                deleted_topic_ids = set(
                    self._session.scalars(
                        select(TopicModel.id).where(
                            TopicModel.id.in_(topic_ids),
                            TopicModel.deleted_at.is_not(None),
                        ),
                    ).all(),
                )
            except Exception:
                deleted_topic_ids = set()
        return [
            self._to_record(row)
            for row in rows
            if not row.topic_id or row.topic_id not in deleted_topic_ids
        ]

    def get(self, approval_id: str) -> ApprovalRecord | None:
        row = self._session.get(ApprovalModel, approval_id)
        return self._to_record(row) if row is not None else None

    def get_latest_for_topic(self, topic_id: str) -> ApprovalRecord | None:
        cleaned = topic_id.strip()
        if not cleaned:
            return None
        row = self._session.scalars(
            select(ApprovalModel)
            .where(ApprovalModel.topic_id == cleaned)
            .order_by(ApprovalModel.created_at.desc())
            .limit(1),
        ).first()
        return self._to_record(row) if row is not None else None

    def add(self, record: ApprovalRecord) -> ApprovalRecord:
        now = _now()
        approval_id = record.approval_id or str(uuid.uuid4())
        row = ApprovalModel(
            approval_id=approval_id,
            client_id=record.client_id,
            category_id=record.category_id,
            title=record.title,
            description=record.description or "",
            status=record.status or APPROVAL_STATUS_PENDING,
            topic_id=record.topic_id,
            rejection_reason=record.rejection_reason,
            created_at=now,
            updated_at=now,
        )
        self._session.add(row)
        self._session.flush()
        return self._to_record(row)

    def save(self, record: ApprovalRecord) -> ApprovalRecord:
        row = self._session.get(ApprovalModel, record.approval_id)
        if row is None:
            return self.add(record)
        row.client_id = record.client_id
        row.category_id = record.category_id
        row.title = record.title
        row.description = record.description or ""
        row.status = record.status or APPROVAL_STATUS_PENDING
        row.topic_id = record.topic_id
        row.rejection_reason = record.rejection_reason
        row.updated_at = _now()
        self._session.flush()
        return self._to_record(row)

    def delete_for_topic(self, topic_id: str) -> int:
        """Remove every approval linked to a deleted Tema."""
        cleaned = (topic_id or "").strip()
        if not cleaned:
            return 0
        result = self._session.execute(
            delete(ApprovalModel).where(ApprovalModel.topic_id == cleaned),
        )
        self._session.flush()
        return int(result.rowcount or 0)

    def _to_record(self, row: ApprovalModel) -> ApprovalRecord:
        return ApprovalRecord(
            approval_id=row.approval_id,
            client_id=row.client_id,
            category_id=row.category_id,
            title=row.title,
            description=row.description or "",
            created_at=_iso(row.created_at) or "",
            updated_at=_iso(row.updated_at) or "",
            status=getattr(row, "status", None) or APPROVAL_STATUS_PENDING,
            topic_id=getattr(row, "topic_id", None),
            rejection_reason=getattr(row, "rejection_reason", None),
        )
