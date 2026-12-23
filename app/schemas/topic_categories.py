"""Request and response schemas for multifamily topic categories."""

from pydantic import BaseModel, Field


class TopicCategoryNameRequest(BaseModel):
    """Name of a category or subcategory."""

    name: str = Field(min_length=1, max_length=80)


class TopicSubcategoryResponse(BaseModel):
    """One subcategory inside a category."""

    subcategory_id: str
    name: str


class TopicCategoryResponse(BaseModel):
    """One building category with its subcategories."""

    category_id: str
    name: str
    subcategories: list[TopicSubcategoryResponse] = []


class TopicCategoryListResponse(BaseModel):
    """Categories of the signed-in multifamily building."""

    items: list[TopicCategoryResponse]
