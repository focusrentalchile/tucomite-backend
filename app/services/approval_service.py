"""Multifamily approvals: list, create from Temas, owner decide."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.domain.approvals import (
    APPROVAL_STATUS_APPROVED,
    APPROVAL_STATUS_PENDING,
    APPROVAL_STATUS_REJECTED,
    ApprovalRecord,
)
from app.domain.multifamily_topics import is_multifamily_topic_category
from app.domain.topics import CLOSED_STATUS_ID, DOING_STATUS_ID, WAITING_STATUS_ID
from app.repositories.approval_repository import ApprovalRepository, SqlApprovalRepository
from app.repositories.topic_repository import TopicRepository
from app.services.topic_service import TopicService


class ApprovalNotFound(Exception):
    """Raised when an approval id is unknown."""


class ApprovalAlreadyDecided(Exception):
    """Raised when approve/reject runs on a non-pending row."""


class InvalidRejectionReason(Exception):
    """Raised when reject is called without a reason."""


class InvalidApprovalCategory(Exception):
    """Raised when category_id is not in the multifamily catalog."""


class ApprovalService:
    """Approval use cases for the multifamily owner and Property Manager Temas."""

    def __init__(
        self,
        repository: ApprovalRepository,
        *,
        topics: TopicService | None = None,
        topic_repository: TopicRepository | None = None,
    ) -> None:
        self._repository = repository
        self._topics = topics
        self._topic_repository = topic_repository

    def list_for_client(self, client_id: str) -> list[ApprovalRecord]:
        """Return approvals for one building, newest first."""
        cleaned = client_id.strip()
        if not cleaned:
            return []
        return self._repository.list_for_client(cleaned)

    def create_for_topic(
        self,
        *,
        client_id: str,
        topic_id: str,
        category_id: str,
        title: str,
        description: str,
        approved: bool = False,
    ) -> ApprovalRecord:
        """Queue owner approval for a multifamily Tema (no voting).

        With ``approved=True`` (the Owner created the Tema) the row is born
        accepted instead of pending.
        """
        cleaned_category = category_id.strip().casefold()
        if not is_multifamily_topic_category(cleaned_category):
            raise InvalidApprovalCategory()
        return self._repository.add(
            ApprovalRecord(
                approval_id=str(uuid.uuid4()),
                client_id=client_id.strip(),
                category_id=cleaned_category,
                title=title.strip()[:200],
                description=(description or "").strip(),
                created_at="",
                updated_at="",
                status=APPROVAL_STATUS_APPROVED if approved else APPROVAL_STATUS_PENDING,
                topic_id=topic_id.strip(),
            ),
        )

    def requeue_for_topic(
        self,
        *,
        client_id: str,
        topic_id: str,
        category_id: str,
        title: str,
        description: str,
    ) -> ApprovalRecord:
        """After a Tema edit: keep or create a pending owner approval and move to Esperando decisión."""
        cleaned_category = category_id.strip().casefold()
        if not is_multifamily_topic_category(cleaned_category):
            raise InvalidApprovalCategory()
        cleaned_topic = topic_id.strip()
        cleaned_client = client_id.strip()
        latest = self._repository.get_latest_for_topic(cleaned_topic)
        if latest is not None and latest.client_id == cleaned_client and latest.status == APPROVAL_STATUS_PENDING:
            updated = ApprovalRecord(
                approval_id=latest.approval_id,
                client_id=cleaned_client,
                category_id=cleaned_category,
                title=title.strip()[:200],
                description=(description or "").strip(),
                created_at=latest.created_at,
                updated_at=latest.updated_at,
                status=APPROVAL_STATUS_PENDING,
                topic_id=cleaned_topic,
                rejection_reason=None,
            )
            saved = self._repository.save(updated)
        else:
            saved = self.create_for_topic(
                client_id=cleaned_client,
                topic_id=cleaned_topic,
                category_id=cleaned_category,
                title=title,
                description=description,
            )
        if self._topic_repository is not None:
            topic = self._topic_repository.get_topic(cleaned_topic)
            if topic is not None and topic.status_id != WAITING_STATUS_ID:
                self._topic_repository.save_topic_status(cleaned_topic, WAITING_STATUS_ID)
            if hasattr(self._topic_repository, "save_topic_rejection"):
                self._topic_repository.save_topic_rejection(cleaned_topic, None)
        return saved

    def approve(self, approval_id: str, *, client_id: str) -> ApprovalRecord:
        """Owner accepts: approval approved and linked topic returns to Abiertos."""
        return self._decide(approval_id, client_id=client_id, status=APPROVAL_STATUS_APPROVED)

    def reject(self, approval_id: str, *, client_id: str, reason: str) -> ApprovalRecord:
        """Owner rejects: approval rejected, reason stored, linked topic closes."""
        cleaned = (reason or "").strip()
        if not cleaned:
            raise InvalidRejectionReason()
        return self._decide(
            approval_id,
            client_id=client_id,
            status=APPROVAL_STATUS_REJECTED,
            rejection_reason=cleaned[:500],
        )

    def _decide(
        self,
        approval_id: str,
        *,
        client_id: str,
        status: str,
        rejection_reason: str | None = None,
    ) -> ApprovalRecord:
        current = self._repository.get(approval_id)
        if current is None or current.client_id != client_id:
            raise ApprovalNotFound()
        if current.status != APPROVAL_STATUS_PENDING:
            raise ApprovalAlreadyDecided()
        updated = ApprovalRecord(
            approval_id=current.approval_id,
            client_id=current.client_id,
            category_id=current.category_id,
            title=current.title,
            description=current.description,
            created_at=current.created_at,
            updated_at=current.updated_at,
            status=status,
            topic_id=current.topic_id,
            rejection_reason=rejection_reason if status == APPROVAL_STATUS_REJECTED else None,
        )
        saved = self._repository.save(updated)
        if current.topic_id and self._topic_repository is not None:
            topic = self._topic_repository.get_topic(current.topic_id)
            if topic is not None and topic.status_id == WAITING_STATUS_ID:
                # Multifamily has no Abiertos column: approve → En ejecución, reject → Cerrados.
                next_status = (
                    DOING_STATUS_ID if status == APPROVAL_STATUS_APPROVED else CLOSED_STATUS_ID
                )
                self._topic_repository.save_topic_status(current.topic_id, next_status)
                if hasattr(self._topic_repository, "save_topic_rejection"):
                    self._topic_repository.save_topic_rejection(
                        current.topic_id,
                        rejection_reason if status == APPROVAL_STATUS_REJECTED else None,
                    )
        return saved


def get_approval_service(db: Session) -> ApprovalService:
    """Factory used by FastAPI dependencies."""
    from app.repositories.topic_repository import SqlTopicRepository
    from app.services.topic_service import TopicService

    topics_repo = SqlTopicRepository(db)
    return ApprovalService(
        SqlApprovalRepository(db),
        topics=TopicService(topics_repo),
        topic_repository=topics_repo,
    )
