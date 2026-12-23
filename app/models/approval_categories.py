"""Catalog of multifamily approval categories."""

from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

# Stable primary keys used in seeds and foreign keys.
PRICE_APPROVAL_CATEGORY_ID = "price"
EXPENSE_APPROVAL_CATEGORY_ID = "expense"
COLLECTION_APPROVAL_CATEGORY_ID = "collection"
ROTATION_APPROVAL_CATEGORY_ID = "rotation"
MAINTENANCE_APPROVAL_CATEGORY_ID = "maintenance"

DEFAULT_APPROVAL_CATEGORIES: tuple[tuple[str, str], ...] = (
    (PRICE_APPROVAL_CATEGORY_ID, "price"),
    (EXPENSE_APPROVAL_CATEGORY_ID, "expense"),
    (COLLECTION_APPROVAL_CATEGORY_ID, "collection"),
    (ROTATION_APPROVAL_CATEGORY_ID, "rotation"),
    (MAINTENANCE_APPROVAL_CATEGORY_ID, "maintenance"),
)


class ApprovalCategoryModel(Base):
    """One approval category: Precio, Gasto, Cobranza, Rotación."""

    __tablename__ = "approval_categories"

    category_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    category: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
