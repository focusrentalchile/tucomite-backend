"""List multifamily approvals for the signed-in building."""

from sqlalchemy.orm import Session

from app.domain.approvals import ApprovalRecord
from app.repositories.approval_repository import ApprovalRepository, SqlApprovalRepository


class ApprovalService:
    """Approval list use cases for the multifamily owner."""

    def __init__(self, repository: ApprovalRepository) -> None:
        self._repository = repository

    def list_for_client(self, client_id: str) -> list[ApprovalRecord]:
        """Return approvals for one building, newest first."""
        cleaned = client_id.strip()
        if not cleaned:
            return []
        return self._repository.list_for_client(cleaned)


def get_approval_service(db: Session) -> ApprovalService:
    """Factory used by FastAPI dependencies."""
    return ApprovalService(SqlApprovalRepository(db))
