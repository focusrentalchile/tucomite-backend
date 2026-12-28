"""Publish closed topics as agreements with branded PDF minutes."""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate

from app.domain.agreements import (
    VOTE_RESULT_APPROVED,
    VOTE_RESULT_CUSTOM,
    VOTE_RESULT_NO_VOTES,
    VOTE_RESULT_REJECTED,
    VOTE_RESULT_TIED,
    AgreementDetailRecord,
    AgreementNotFound,
    AgreementRecord,
)
from app.domain.topics import (
    CLOSED_STATUS_ID,
    CONFIRMATION_YES,
    VOTE_TYPE_CUSTOM,
    TopicConfirmationRecord,
    TopicNotFound,
    TopicOpinionRecord,
    TopicRecord,
    TopicVoteRecord,
)
from app.repositories.agreement_repository import AgreementRepository
from app.repositories.client_repository import ClientRepository
from app.repositories.topic_repository import TopicRepository
from app.services.agreement_pdf_service import CATEGORY_LABELS, RESULT_LABELS, build_agreement_pdf

logger = logging.getLogger(__name__)


def _fallback_pdf(title: str) -> bytes:
    """Tiny branded-less PDF so failed minutes still create a listable agreement."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    safe = (title or "Acuerdo").replace("<", "").replace(">", "")[:120]
    doc.build([Paragraph(f"Acuerdo: {safe}", styles["Title"])])
    return buffer.getvalue()


class AgreementService:
    """Creates and lists agreements from closed topics."""

    def __init__(
        self,
        agreements: AgreementRepository,
        topics: TopicRepository,
        clients: ClientRepository | None = None,
        session=None,
    ) -> None:
        self._agreements = agreements
        self._topics = topics
        self._clients = clients
        self._session = session

    def list_agreements(self, *, client_id: str | None = None) -> list[AgreementRecord]:
        """Return published agreements."""
        return self._agreements.list_agreements(client_id=client_id)

    def get_agreement(self, agreement_id: str) -> AgreementDetailRecord:
        """Return one agreement with PDF bytes."""
        record = self._agreements.get(agreement_id)
        if record is None:
            raise AgreementNotFound(agreement_id)
        return record

    def get_agreement_pdf(self, agreement_id: str) -> AgreementDetailRecord:
        """Return one agreement, regenerating a formal PDF when the topic is available."""
        record = self.get_agreement(agreement_id)
        refreshed = self._refresh_pdf(record)
        return refreshed or record

    def publish_from_topic(
        self,
        topic_id: str,
        *,
        client_id: str | None,
    ) -> AgreementRecord | None:
        """Create an agreement + PDF when a topic is closed. Idempotent per topic."""
        existing = self._agreements.get_by_topic(topic_id)
        if existing is not None:
            return existing

        topic = self._topics.get_topic(topic_id)
        if topic is None:
            raise TopicNotFound()
        if topic.status_id != CLOSED_STATUS_ID:
            return None

        resolved_client = client_id or topic.client_id
        built = self._compose_from_topic(topic, client_id=resolved_client)
        agreement_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        folio = self._next_folio(resolved_client)
        pdf_bytes, pdf_name = self._render_pdf(
            topic=topic,
            built=built,
            document_id=agreement_id,
            issued_at=now,
            client_id=resolved_client,
            folio=folio,
        )
        record = AgreementDetailRecord(
            id=agreement_id,
            topic_id=topic.id,
            period_id=topic.period_id,
            client_id=resolved_client,
            title=topic.title,
            decision=topic.decision,
            description=topic.description,
            category_key=topic.category_key,
            summary=built["summary"],
            vote_yes=built["yes_count"],
            vote_no=built["no_count"],
            vote_abstain=built["abstain_count"],
            vote_result=built["vote_result"],
            closed_at=topic.closed_at,
            created_at=now,
            pdf_name=pdf_name,
            folio=folio,
            pdf_bytes=pdf_bytes,
        )
        return self._agreements.add(record)

    def backfill_missing_for_client(self, client_id: str | None) -> list[AgreementRecord]:
        """Publish agreements for closed topics that still lack minutes.

        Each publish runs in a SAVEPOINT when a SQL session is available so one
        PDF/DB failure cannot poison later publishes or list_agreements.
        """
        if not client_id:
            return []
        session = getattr(self._agreements, "_session", None)
        published: list[AgreementRecord] = []
        try:
            topics = self._topics.list_topics()
        except Exception:
            return []
        for topic in topics:
            if topic.status_id != CLOSED_STATUS_ID:
                continue
            # Closed topics with a missing client_id still belong to this building's backfill.
            if topic.client_id not in (None, client_id):
                continue
            try:
                if self._agreements.get_by_topic(topic.id) is not None:
                    continue
            except Exception:
                continue
            try:
                if session is not None:
                    with session.begin_nested():
                        item = self.publish_from_topic(topic.id, client_id=client_id)
                else:
                    item = self.publish_from_topic(topic.id, client_id=client_id)
            except Exception:
                logger.exception("Agreement backfill failed for topic %s", topic.id)
                continue
            if item is not None:
                published.append(item)
        return published

    def publish_closed_topics_for_period(
        self,
        period_id: str,
        *,
        client_id: str | None,
    ) -> list[AgreementRecord]:
        """Publish agreements for every closed topic in a period."""
        published: list[AgreementRecord] = []
        for topic in self._topics.list_topics():
            if topic.period_id != period_id or topic.status_id != CLOSED_STATUS_ID:
                continue
            item = self.publish_from_topic(topic.id, client_id=client_id or topic.client_id)
            if item is not None:
                published.append(item)
        return published

    def _refresh_pdf(self, record: AgreementDetailRecord) -> AgreementDetailRecord | None:
        topic = self._topics.get_topic(record.topic_id)
        if topic is None:
            return None
        built = self._compose_from_topic(topic, client_id=record.client_id)
        folio = int(record.folio or 0)
        if folio <= 0:
            folio = self._next_folio(record.client_id)
        pdf_bytes, pdf_name = self._render_pdf(
            topic=topic,
            built=built,
            document_id=record.id,
            issued_at=record.created_at,
            client_id=record.client_id,
            folio=folio,
        )
        updater = getattr(self._agreements, "update_pdf", None)
        if not callable(updater):
            return replace(record, pdf_name=pdf_name, pdf_bytes=pdf_bytes, folio=folio)
        return updater(record.id, pdf_name=pdf_name, pdf_bytes=pdf_bytes, folio=folio)

    def _compose_from_topic(self, topic: TopicRecord, *, client_id: str | None) -> dict:
        topic_id = topic.id
        votes = self._topics.list_votes_for_topics([topic_id])
        opinions = self._topics.list_opinions_for_topics([topic_id])
        confirmations = self._list_confirmations(topic_id)
        yes_count = sum(1 for vote in votes if vote.choice == "yes")
        no_count = sum(1 for vote in votes if vote.choice == "no")
        abstain_count = sum(1 for vote in votes if vote.choice == "abstain")
        vote_choice_labels = {
            "yes": "A favor",
            "no": "En contra",
            "abstain": "Abstención",
        }
        vote_option_counts: list[tuple[str, int]] | None = None
        if topic.vote_type == VOTE_TYPE_CUSTOM:
            vote_option_counts = []
            option_lines: list[str] = []
            for option in topic.vote_options:
                count = sum(1 for vote in votes if vote.choice == option.id)
                vote_option_counts.append((option.label, count))
                option_lines.append(f"{option.label}: {count}")
                vote_choice_labels[option.id] = option.label
            option_lines.append(f"Abstenciones: {abstain_count}")
            vote_result = VOTE_RESULT_NO_VOTES if not votes else VOTE_RESULT_CUSTOM
            summary = self._summary_custom(topic, option_lines, opinions, confirmations)
        else:
            vote_result = self._vote_result(yes_count, no_count, abstain_count)
            summary = self._summary(
                topic,
                yes_count,
                no_count,
                abstain_count,
                vote_result,
                opinions,
                confirmations,
            )
        return {
            "votes": votes,
            "opinions": opinions,
            "confirmations": confirmations,
            "yes_count": yes_count,
            "no_count": no_count,
            "abstain_count": abstain_count,
            "vote_choice_labels": vote_choice_labels,
            "vote_option_counts": vote_option_counts,
            "vote_result": vote_result,
            "summary": summary,
            "client_id": client_id or topic.client_id,
        }

    def _next_folio(self, client_id: str | None) -> int:
        next_fn = getattr(self._agreements, "next_folio", None)
        if callable(next_fn):
            return int(next_fn(client_id))
        return 1

    def _render_pdf(
        self,
        *,
        topic: TopicRecord,
        built: dict,
        document_id: str,
        issued_at: str,
        client_id: str | None,
        folio: int,
    ) -> tuple[bytes, str]:
        building_name, administrator_name = self._building_meta(client_id)
        try:
            pdf_bytes = build_agreement_pdf(
                title=topic.title,
                decision=topic.decision,
                description=topic.description,
                category_key=topic.category_key,
                vote_yes=built["yes_count"],
                vote_no=built["no_count"],
                vote_abstain=built["abstain_count"],
                vote_result=built["vote_result"],
                closed_at=topic.closed_at,
                votes=built["votes"],
                opinions=built["opinions"],
                building_name=building_name,
                vote_option_counts=built["vote_option_counts"],
                vote_choice_labels=built["vote_choice_labels"],
                completion_note=topic.completion_note,
                completion_submitted_at=topic.completion_submitted_at,
                confirmations=built["confirmations"],
                completion_rounds=list(topic.completion_rounds or ()),
                assignee_name=administrator_name,
                document_id=document_id,
                issued_at=issued_at,
                folio=folio,
                participation_notes=self._participation_notes(topic, built),
            )
        except Exception:
            logger.exception("Agreement PDF failed for topic %s; storing fallback PDF", topic.id)
            pdf_bytes = _fallback_pdf(topic.title)
        safe_title = "".join(ch if ch.isalnum() or ch in ("-", "_") else "-" for ch in topic.title)[:40]
        pdf_name = f"acuerdo-{safe_title or 'tema'}.pdf"
        return pdf_bytes, pdf_name

    def _participation_notes(self, topic: TopicRecord, built: dict) -> list[str]:
        if self._session is None:
            return []
        from app.services.agreement_participation import participation_backup_notes

        try:
            return participation_backup_notes(
                self._session,
                client_id=built.get("client_id") or topic.client_id,
                topic_id=topic.id,
                opinions=built.get("opinions") or [],
            )
        except Exception:
            logger.exception("Participation backup failed for topic %s", topic.id)
            return []

    def _list_confirmations(self, topic_id: str) -> list[TopicConfirmationRecord]:
        list_fn = getattr(self._topics, "list_confirmations_for_topics", None)
        if not callable(list_fn):
            return []
        return list(list_fn([topic_id]))

    def _building_name(self, client_id: str | None) -> str | None:
        name, _admin = self._building_meta(client_id)
        return name

    def _building_meta(self, client_id: str | None) -> tuple[str | None, str | None]:
        if not client_id or self._clients is None:
            return None, None
        client = self._clients.get_client(client_id)
        if client is None:
            return None, None
        admin = (getattr(client, "responsible_name", None) or "").strip() or None
        return client.name, admin

    def _vote_result(self, yes_count: int, no_count: int, abstain_count: int) -> str:
        if yes_count == 0 and no_count == 0 and abstain_count == 0:
            return VOTE_RESULT_NO_VOTES
        if yes_count > no_count:
            return VOTE_RESULT_APPROVED
        if no_count > yes_count:
            return VOTE_RESULT_REJECTED
        return VOTE_RESULT_TIED

    def _summary(
        self,
        topic: TopicRecord,
        yes_count: int,
        no_count: int,
        abstain_count: int,
        vote_result: str,
        opinions: list[TopicOpinionRecord],
        confirmations: list[TopicConfirmationRecord],
    ) -> str:
        category = CATEGORY_LABELS.get(topic.category_key, topic.category_key or "—")
        result = RESULT_LABELS.get(vote_result, vote_result)
        yes_ready = sum(
            1
            for item in confirmations
            if (item.choice or CONFIRMATION_YES).casefold() == CONFIRMATION_YES
        )
        no_ready = sum(1 for item in confirmations if (item.choice or "").casefold() == "no")
        lines = [
            f"Tema: {topic.title}",
            f"Categoría: {category}",
            f"Decisión: {topic.decision or '—'}",
            f"Resultado de la votación: {result} (a favor {yes_count}, en contra {no_count}, abstenciones {abstain_count}).",
            f"¿Quedó listo?: Sí {yes_ready}, No {no_ready}.",
            f"Solución: {topic.completion_note or '—'}",
            f"Descripción: {topic.description or '—'}",
            f"Comentarios registrados: {len(opinions)}.",
        ]
        return "\n".join(lines)

    def _summary_custom(
        self,
        topic: TopicRecord,
        option_lines: list[str],
        opinions: list[TopicOpinionRecord],
        confirmations: list[TopicConfirmationRecord],
    ) -> str:
        category = CATEGORY_LABELS.get(topic.category_key, topic.category_key or "—")
        result = RESULT_LABELS.get(VOTE_RESULT_CUSTOM, "OPCIONES")
        tallies = ", ".join(option_lines) if option_lines else "sin conteos"
        yes_ready = sum(
            1
            for item in confirmations
            if (item.choice or CONFIRMATION_YES).casefold() == CONFIRMATION_YES
        )
        no_ready = sum(1 for item in confirmations if (item.choice or "").casefold() == "no")
        lines = [
            f"Tema: {topic.title}",
            f"Categoría: {category}",
            f"Pregunta: {topic.decision or '—'}",
            f"Resultado de la votación: {result} ({tallies}).",
            f"¿Quedó listo?: Sí {yes_ready}, No {no_ready}.",
            f"Solución: {topic.completion_note or '—'}",
            f"Descripción: {topic.description or '—'}",
            f"Comentarios registrados: {len(opinions)}.",
        ]
        return "\n".join(lines)
