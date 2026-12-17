"""HTTP schemas for multifamily approvals."""

from typing import Literal

from pydantic import BaseModel, Field


class ApprovalResponse(BaseModel):
    """One approval for the admin DataTable."""

    approval_id: str
    client_id: str
    category_id: str
    title: str
    description: str = ""
    created_at: str
    updated_at: str
    status: Literal["pending", "approved", "rejected"] = "pending"
    topic_id: str | None = None


class ApprovalListResponse(BaseModel):
    """Approval collection for one building."""

    items: list[ApprovalResponse] = Field(default_factory=list)
