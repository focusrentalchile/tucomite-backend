"""Issue monthly (and on January, annual) minutes for every multifamily building."""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, time, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.periodic_minutes import (
    KIND_ANNUAL,
    KIND_MONTHLY,
    annual_code,
    annual_key,
    annual_title,
    month_bounds,
    month_label,
    monthly_code,
    monthly_key,
    monthly_title,
    previous_month,
    within_generation_window,
    year_bounds,
)
from app.domain.recurring_topics import chile_today
from app.domain.topics import CLOSED_STATUS_ID, DOING_STATUS_ID, OPEN_STATUS_ID, WAITING_STATUS_ID
from app.models.access import ClientModel
from app.models.approvals import ApprovalModel
from app.models.client_types import MULTIFAMILY_CLIENT_TYPE_ID
from app.models.periodic_minutes import PeriodicMinutesModel
from app.models.recurring_topics import RecurringTopicModel, RecurringTopicOccurrenceModel
from app.models.topics import TopicModel
from app.services.multifamily_notices import (
    add_bell_notices,
    multifamily_recipients,
    send_notice_emails,
)
from app.services.topic_category_service import TopicCategoryService
from app.services.periodic_minutes_pdf_service import (
    MinutesDecisionLine,
    MinutesTopicLine,
    PeriodicMinutesContent,
    build_periodic_minutes_pdf,
)

logger = logging.getLogger(__name__)

NOTICE_KIND_PERIODIC_MINUTES = "periodic_minutes_issued"
ADMIN_MINUTES_URL = "https://admin.tucomite.cl/agreements"

CATEGORY_LABELS = {
    "price": "Precio",
    "expense": "Gasto",
    "collection": "Cobranza",
    "rotation": "Rotación",
    "maintenance": "Mantenciones",
    "infrastructure": "Infraestructura",
    "repairs": "Reparaciones",
    "commercial": "Comercial",
    "improvement": "Mejora",
}
STATUS_LABELS = {
    OPEN_STATUS_ID: "Abierto",
    WAITING_STATUS_ID: "Esperando decisión",
    DOING_STATUS_ID: "En ejecución",
    CLOSED_STATUS_ID: "Cerrado",
}
DECISION_LABELS = {"approved": "Aprobado", "rejected": "Rechazado"}


class PeriodicMinutesNotFound(LookupError):
    """Minutes id does not exist for this building."""


def _fmt(value: date | datetime | None) -> str:
    return value.strftime("%d/%m/%Y") if value else "—"


def _start(value: date) -> datetime:
    return datetime.combine(value, time.min)


class PeriodicMinutesService:
    """Builds, stores, lists, and serves formal periodic minutes."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # --- scheduling -------------------------------------------------

    def issue_due_minutes(self, today: date | None = None) -> int:
        """Issue missing minutes for the month (and year) that just ended. Returns count issued."""
        current = today or chile_today()
        if not within_generation_window(current):
            return 0
        year, month = previous_month(current)
        clients = self._session.scalars(
            select(ClientModel).where(ClientModel.client_type_id == MULTIFAMILY_CLIENT_TYPE_ID),
        ).all()
        issued = 0
        for client in clients:
            if self.issue_monthly(client, year, month, current) is not None:
                issued += 1
            # January 1st closes the year too: December first, then the annual minutes.
            if current.month == 1 and self.issue_annual(client, year, current) is not None:
                issued += 1
        self._session.flush()
        return issued

    def issue_monthly(
        self,
        client: ClientModel,
        year: int,
        month: int,
        issued_on: date,
    ) -> PeriodicMinutesModel | None:
        """Create one month's minutes unless they already exist."""
        key = monthly_key(year, month)
        if self._exists(client.id, KIND_MONTHLY, key):
            return None
        start, end = month_bounds(year, month)
        number = self._next_number(client.id)
        return self._store(
            client,
            kind=KIND_MONTHLY,
            key=key,
            number=number,
            code=monthly_code(year, month, number),
            title=monthly_title(year, month),
            period_label=month_label(year, month),
            start=start,
            end=end,
            issued_on=issued_on,
            breakdown=[],
        )

    def issue_annual(
        self,
        client: ClientModel,
        year: int,
        issued_on: date,
    ) -> PeriodicMinutesModel | None:
        """Create one year's minutes unless they already exist."""
        key = annual_key(year)
        if self._exists(client.id, KIND_ANNUAL, key):
            return None
        start, end = year_bounds(year)
        breakdown: list[tuple[str, int, int, int]] = []
        for month in range(1, 13):
            m_start, m_end = month_bounds(year, month)
            breakdown.append(
                (
                    month_label(year, month),
                    len(self._topics_created(client.id, m_start, m_end)),
                    len(self._decisions(client.id, m_start, m_end)),
                    len(self._topics_closed(client.id, m_start, m_end)),
                ),
            )
        number = self._next_number(client.id)
        return self._store(
            client,
            kind=KIND_ANNUAL,
            key=key,
            number=number,
            code=annual_code(year, number),
            title=annual_title(year),
            period_label=f"Año {year}",
            start=start,
            end=end,
            issued_on=issued_on,
            breakdown=breakdown,
        )

    # --- reads ------------------------------------------------------

    def list_for_client(self, client_id: str) -> list[PeriodicMinutesModel]:
        return list(
            self._session.scalars(
                select(PeriodicMinutesModel)
                .where(PeriodicMinutesModel.client_id == client_id)
                .order_by(PeriodicMinutesModel.minutes_number.desc()),
            ).all(),
        )

    def get_for_client(self, client_id: str, minutes_id: str) -> PeriodicMinutesModel:
        row = self._session.get(PeriodicMinutesModel, minutes_id)
        if row is None or row.client_id != client_id:
            raise PeriodicMinutesNotFound(minutes_id)
        return row

    # --- internals --------------------------------------------------

    def _exists(self, client_id: str, kind: str, key: str) -> bool:
        return (
            self._session.scalar(
                select(PeriodicMinutesModel.id).where(
                    PeriodicMinutesModel.client_id == client_id,
                    PeriodicMinutesModel.period_kind == kind,
                    PeriodicMinutesModel.period_key == key,
                ),
            )
            is not None
        )

    def _next_number(self, client_id: str) -> int:
        current = self._session.scalar(
            select(func.max(PeriodicMinutesModel.minutes_number)).where(
                PeriodicMinutesModel.client_id == client_id,
            ),
        )
        return int(current or 0) + 1

    def _topics_created(self, client_id: str, start: date, end: date) -> list[TopicModel]:
        return list(
            self._session.scalars(
                select(TopicModel)
                .where(
                    TopicModel.client_id == client_id,
                    TopicModel.deleted_at.is_(None),
                    TopicModel.created_at >= _start(start),
                    TopicModel.created_at < _start(end),
                )
                .order_by(TopicModel.created_at),
            ).all(),
        )

    def _topics_closed(self, client_id: str, start: date, end: date) -> list[TopicModel]:
        return list(
            self._session.scalars(
                select(TopicModel)
                .where(
                    TopicModel.client_id == client_id,
                    TopicModel.deleted_at.is_(None),
                    TopicModel.status_id == CLOSED_STATUS_ID,
                    TopicModel.closed_at >= _start(start),
                    TopicModel.closed_at < _start(end),
                )
                .order_by(TopicModel.closed_at),
            ).all(),
        )

    def _decisions(self, client_id: str, start: date, end: date) -> list[ApprovalModel]:
        return list(
            self._session.scalars(
                select(ApprovalModel)
                .where(
                    ApprovalModel.client_id == client_id,
                    ApprovalModel.status.in_(tuple(DECISION_LABELS)),
                    ApprovalModel.updated_at >= _start(start),
                    ApprovalModel.updated_at < _start(end),
                )
                .order_by(ApprovalModel.updated_at),
            ).all(),
        )

    def _recurring_generated(self, client_id: str, start: date, end: date) -> int:
        return int(
            self._session.scalar(
                select(func.count(RecurringTopicOccurrenceModel.id))
                .join(
                    RecurringTopicModel,
                    RecurringTopicModel.recurring_id == RecurringTopicOccurrenceModel.recurring_id,
                )
                .where(
                    RecurringTopicModel.client_id == client_id,
                    RecurringTopicOccurrenceModel.occurrence_date >= start,
                    RecurringTopicOccurrenceModel.occurrence_date < end,
                ),
            )
            or 0,
        )

    def _overdue_open(self, client_id: str, end: date) -> int:
        return int(
            self._session.scalar(
                select(func.count(TopicModel.id)).where(
                    TopicModel.client_id == client_id,
                    TopicModel.deleted_at.is_(None),
                    TopicModel.status_id != CLOSED_STATUS_ID,
                    TopicModel.due_date.is_not(None),
                    TopicModel.due_date < end,
                ),
            )
            or 0,
        )

    def _store(
        self,
        client: ClientModel,
        *,
        kind: str,
        key: str,
        number: int,
        code: str,
        title: str,
        period_label: str,
        start: date,
        end: date,
        issued_on: date,
        breakdown: list[tuple[str, int, int, int]],
    ) -> PeriodicMinutesModel:
        created = self._topics_created(client.id, start, end)
        closed = self._topics_closed(client.id, start, end)
        decisions = self._decisions(client.id, start, end)
        approved = sum(1 for item in decisions if item.status == "approved")
        rejected = sum(1 for item in decisions if item.status == "rejected")
        labels = {**CATEGORY_LABELS, **TopicCategoryService(self._session).names_for_client(client.id)}
        last_day = date.fromordinal(end.toordinal() - 1)
        counts = [
            ("Temas registrados", len(created)),
            ("Temas generados por recurrencia", self._recurring_generated(client.id, start, end)),
            ("Aprobaciones del Owner", approved),
            ("Rechazos del Owner", rejected),
            ("Temas cerrados", len(closed)),
            ("Temas vencidos sin cerrar al cierre del período", self._overdue_open(client.id, end)),
        ]
        content = PeriodicMinutesContent(
            kind=kind,
            title=title,
            code=code,
            minutes_number=number,
            building_name=client.name or "Edificio",
            period_label=period_label,
            period_range=f"{_fmt(start)} al {_fmt(last_day)}",
            issued_on=_fmt(issued_on),
            counts=counts,
            topics_created=[self._topic_line(topic, labels) for topic in created],
            topics_closed=[self._topic_line(topic, labels) for topic in closed],
            decisions=[
                MinutesDecisionLine(
                    title=item.title,
                    decision=DECISION_LABELS.get(item.status, item.status),
                    decided_on=_fmt(item.updated_at),
                )
                for item in decisions
            ],
            monthly_breakdown=breakdown,
        )
        summary = "\n".join(
            [f"{title} · {code}", f"Período: {content.period_range}"]
            + [f"{label}: {value}" for label, value in counts],
        )
        row = PeriodicMinutesModel(
            id=str(uuid.uuid4()),
            client_id=client.id,
            period_kind=kind,
            period_key=key,
            minutes_number=number,
            code=code,
            title=title,
            summary=summary,
            pdf_name=f"{code}.pdf",
            pdf_bytes=build_periodic_minutes_pdf(content),
            created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        self._session.add(row)
        self._session.flush()
        self._notify(client.id, title=title, code=code)
        return row

    def _topic_line(self, topic: TopicModel, labels: dict[str, str]) -> MinutesTopicLine:
        return MinutesTopicLine(
            title=topic.title,
            category=labels.get(topic.category_key, topic.category_key or "—"),
            status=STATUS_LABELS.get(topic.status_id, "—"),
            due_date=_fmt(topic.due_date),
        )

    def _notify(self, client_id: str, *, title: str, code: str) -> None:
        recipients = multifamily_recipients(self._session, client_id)
        if not recipients:
            return
        body = f"Ya está disponible el {title.lower()} (código {code})."
        notice_title = "Nueva acta disponible"
        add_bell_notices(
            self._session,
            recipients,
            kind=NOTICE_KIND_PERIODIC_MINUTES,
            title=notice_title,
            body=body,
        )
        send_notice_emails(
            self._session,
            recipients,
            subject=f"{notice_title}: {title}",
            title=notice_title,
            body=body,
            detail=f"Código: {code}",
            link_url=ADMIN_MINUTES_URL,
            link_label="Ver actas en TuComité Multifamily",
        )


def run_periodic_minutes() -> int:
    """Run one minutes issuing pass in its own database session."""
    from app.core.database import SessionLocal

    session = SessionLocal()
    try:
        count = PeriodicMinutesService(session).issue_due_minutes()
        session.commit()
        return count
    except Exception:
        session.rollback()
        logger.exception("Periodic minutes failed")
        return 0
    finally:
        session.close()
