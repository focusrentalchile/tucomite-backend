"""Persistence for approval categories."""

from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.approvals import ApprovalCategoryRecord
from app.models.approval_categories import (
    DEFAULT_APPROVAL_CATEGORIES,
    ApprovalCategoryModel,
)


class ApprovalCategoryRepository(Protocol):
    """Port for the approval category catalog."""

    def ensure_default_categories(self) -> None: ...

    def list_categories(self) -> list[ApprovalCategoryRecord]: ...


class SqlApprovalCategoryRepository:
    """SQLAlchemy adapter for approval_categories."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def ensure_default_categories(self) -> None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        existing = {
            row.category_id: row
            for row in self._session.scalars(select(ApprovalCategoryModel)).all()
        }
        for category_id, category_key in DEFAULT_APPROVAL_CATEGORIES:
            row = existing.get(category_id)
            if row is None:
                self._session.add(
                    ApprovalCategoryModel(
                        category_id=category_id,
                        category=category_key,
                        created_at=now,
                        updated_at=now,
                    ),
                )
            elif row.category != category_key:
                row.category = category_key
                row.updated_at = now
        self._session.flush()

    def list_categories(self) -> list[ApprovalCategoryRecord]:
        self.ensure_default_categories()
        rows = self._session.scalars(
            select(ApprovalCategoryModel).order_by(ApprovalCategoryModel.category.asc()),
        ).all()
        return [
            ApprovalCategoryRecord(category_id=row.category_id, category=row.category)
            for row in rows
        ]
