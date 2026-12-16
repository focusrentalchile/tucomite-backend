"""Persistence for multifamily approvals."""

from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.approvals import ApprovalRecord
from app.models.approvals import ApprovalModel


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc).isoformat(timespec="seconds")
    return value.isoformat(timespec="seconds")


class ApprovalRepository(Protocol):
    """Port used by ApprovalService."""

    def list_for_client(self, client_id: str) -> list[ApprovalRecord]: ...


class SqlApprovalRepository:
    """SQLAlchemy adapter for approvals."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_client(self, client_id: str) -> list[ApprovalRecord]:
        rows = self._session.scalars(
            select(ApprovalModel)
            .where(ApprovalModel.client_id == client_id)
            .order_by(ApprovalModel.created_at.desc()),
        ).all()
        return [self._to_record(row) for row in rows]

    def _to_record(self, row: ApprovalModel) -> ApprovalRecord:
        return ApprovalRecord(
            approval_id=row.approval_id,
            client_id=row.client_id,
            category_id=row.category_id,
            title=row.title,
            description=row.description or "",
            created_at=_iso(row.created_at) or "",
            updated_at=_iso(row.updated_at) or "",
        )
