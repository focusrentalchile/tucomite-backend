"""HTTP schemas for multifamily approvals."""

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


class ApprovalListResponse(BaseModel):
    """Approval collection for one building."""

    items: list[ApprovalResponse] = Field(default_factory=list)
