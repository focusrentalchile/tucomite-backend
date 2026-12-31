"""Domain records for multifamily owner approvals."""

from dataclasses import dataclass

APPROVAL_STATUS_PENDING = "pending"
APPROVAL_STATUS_APPROVED = "approved"
APPROVAL_STATUS_REJECTED = "rejected"
APPROVAL_STATUSES = frozenset(
    {
        APPROVAL_STATUS_PENDING,
        APPROVAL_STATUS_APPROVED,
        APPROVAL_STATUS_REJECTED,
    },
)


@dataclass(frozen=True)
class ApprovalCategoryRecord:
    """One approval category row."""

    category_id: str
    category: str


@dataclass(frozen=True)
class ApprovalRecord:
    """One approval row for the owner DataTable."""

    approval_id: str
    client_id: str
    category_id: str
    title: str
    description: str
    created_at: str
    updated_at: str
    status: str = APPROVAL_STATUS_PENDING
    topic_id: str | None = None
    rejection_reason: str | None = None
