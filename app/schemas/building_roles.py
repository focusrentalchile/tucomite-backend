"""Schemas for role types that a multifamily building creates for itself."""

from pydantic import BaseModel, Field


class BuildingRoleRequest(BaseModel):
    """Name and granted permission keys (module.functionality)."""

    name: str = Field(min_length=1, max_length=80)
    permissions: list[str] = Field(default_factory=list, max_length=40)


class BuildingRoleResponse(BaseModel):
    """One building role type and how many people hold it."""

    id: str
    name: str
    permissions: list[str]
    user_count: int = 0


class BuildingRoleListResponse(BaseModel):
    """Building role types plus the permissions they may grant."""

    items: list[BuildingRoleResponse]
    grantable_permissions: list[str]
