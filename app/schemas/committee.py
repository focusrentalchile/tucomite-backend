"""Schemas for committee membership."""

from pydantic import BaseModel, Field


class AddCommitteeMemberRequest(BaseModel):
    """User chosen for the committee."""

    user_id: str = Field(min_length=1, max_length=36)


class CommitteeMemberResponse(BaseModel):
    """One stored committee member, or a pending invitation shown in gray."""

    user_id: str
    full_name: str
    email: str
    joined: bool = True
    invitation_id: str | None = None


class CommitteeMemberListResponse(BaseModel):
    """Committee members currently stored."""

    items: list[CommitteeMemberResponse]


class CommitteeVoterSeatsResponse(BaseModel):
    """How many committee/client voters the building currently has."""

    count: int = Field(ge=0)
