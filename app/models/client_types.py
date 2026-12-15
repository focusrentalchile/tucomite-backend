"""Catalog of platform client kinds (residential, multifamily, …)."""

from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

# Stable primary keys used in seeds and foreign keys.
RESIDENTIAL_CLIENT_TYPE_ID = "residential"
MULTIFAMILY_CLIENT_TYPE_ID = "multifamily"

RESIDENTIAL_CLIENT_TYPE_KEY = "residential"
MULTIFAMILY_CLIENT_TYPE_KEY = "multifamily"


class ClientTypeModel(Base):
    """One client kind selectable when the super admin creates a building."""

    __tablename__ = "client_types"

    client_type_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    client_type: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
