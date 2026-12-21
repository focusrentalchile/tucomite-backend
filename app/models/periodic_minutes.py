"""Monthly and annual minutes generated for multifamily buildings."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGBLOB, MEDIUMTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PeriodicMinutesModel(Base):
    """Formal monthly or annual minutes with their own number, code, and PDF."""

    __tablename__ = "periodic_minutes"
    __table_args__ = (
        UniqueConstraint(
            "client_id",
            "period_kind",
            "period_key",
            name="uq_periodic_minutes_period",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    client_id: Mapped[str] = mapped_column(String(36), index=True)
    # monthly | annual
    period_kind: Mapped[str] = mapped_column(String(16))
    # YYYY-MM for monthly, YYYY for annual
    period_key: Mapped[str] = mapped_column(String(7))
    minutes_number: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(MEDIUMTEXT().with_variant(Text(), "sqlite"))
    pdf_name: Mapped[str] = mapped_column(String(255), default="")
    pdf_bytes: Mapped[bytes] = mapped_column(LONGBLOB().with_variant(LargeBinary(), "sqlite"))
    created_at: Mapped[datetime] = mapped_column(DateTime)
