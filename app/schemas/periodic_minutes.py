"""Response schemas for multifamily monthly and annual minutes."""

from typing import Literal

from pydantic import BaseModel


class PeriodicMinutesResponse(BaseModel):
    """One issued minutes document."""

    id: str
    period_kind: Literal["monthly", "annual"]
    period_key: str
    minutes_number: int
    code: str
    title: str
    summary: str
    pdf_name: str
    created_at: str


class PeriodicMinutesListResponse(BaseModel):
    """Minutes of the signed-in multifamily building, newest first."""

    items: list[PeriodicMinutesResponse]
