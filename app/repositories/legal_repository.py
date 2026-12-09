"""Persistence for building legal cases."""

from datetime import datetime, timezone
from typing import Protocol
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.legal import (
    LegalCaseAttachmentRecord,
    LegalCaseMessageRecord,
    LegalCaseRecord,
)
from app.models.legal import (
    LegalCaseAttachmentModel,
    LegalCaseMessageModel,
    LegalCaseModel,
    LegalCaseReadModel,
)


class LegalRepository(Protocol):
    """Persistence port used by the legal service."""

    def list_cases(
        self,
        client_id: str,
        *,
        created_by_user_id: str | None = None,
    ) -> list[LegalCaseRecord]:
        """Return cases for one building, newest first. Optionally only one author."""

    def list_all_cases(self) -> list[LegalCaseRecord]:
        """Return every legal case across buildings, newest first."""

    def get_case(self, case_id: str) -> LegalCaseRecord | None:
        """Return one case when present."""

    def create_case(self, case: LegalCaseRecord) -> LegalCaseRecord:
        """Insert one case."""

    def update_case(self, case: LegalCaseRecord) -> LegalCaseRecord:
        """Replace title and description on one case."""

    def delete_case(self, case_id: str) -> None:
        """Delete one case and its attachments and messages."""

    def list_attachments_for_cases(self, case_ids: list[str]) -> list[LegalCaseAttachmentRecord]:
        """Return case-level attachments (not message attachments) for the given cases."""

    def replace_attachments(
        self,
        case_id: str,
        attachments: list[LegalCaseAttachmentRecord],
    ) -> None:
        """Replace every case-level attachment for one case."""

    def list_messages(self, case_id: str) -> list[LegalCaseMessageRecord]:
        """Return messages for one case, oldest first, with their attachments."""

    def add_message(self, message: LegalCaseMessageRecord) -> LegalCaseMessageRecord:
        """Insert one message and its attachments on a case."""

    def list_latest_messages(self, case_ids: list[str]) -> dict[str, LegalCaseMessageRecord]:
        """Return the newest message per case id (without attachments)."""

    def list_last_seen_at(self, user_id: str, case_ids: list[str]) -> dict[str, str]:
        """Return ISO last-seen timestamps keyed by case id for one viewer."""

    def mark_case_seen(self, user_id: str, case_id: str) -> str:
        """Mark one case as seen now for the viewer. Returns the ISO timestamp."""


class SqlLegalRepository:
    """SQLAlchemy adapter for legal case tables."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_cases(
        self,
        client_id: str,
        *,
        created_by_user_id: str | None = None,
    ) -> list[LegalCaseRecord]:
        query = select(LegalCaseModel).where(LegalCaseModel.client_id == client_id)
        if created_by_user_id:
            query = query.where(LegalCaseModel.created_by_user_id == created_by_user_id)
        rows = self._session.execute(
            query.order_by(LegalCaseModel.created_at.desc()),
        ).scalars().all()
        return [self._case(row) for row in rows]

    def list_all_cases(self) -> list[LegalCaseRecord]:
        rows = self._session.execute(
            select(LegalCaseModel).order_by(LegalCaseModel.created_at.desc()),
        ).scalars().all()
        return [self._case(row) for row in rows]

    def get_case(self, case_id: str) -> LegalCaseRecord | None:
        row = self._session.get(LegalCaseModel, case_id)
        if row is None:
            return None
        return self._case(row)

    def create_case(self, case: LegalCaseRecord) -> LegalCaseRecord:
        created = datetime.fromisoformat(case.created_at.replace("Z", "+00:00"))
        self._session.add(
            LegalCaseModel(
                id=case.id,
                client_id=case.client_id,
                title=case.title,
                description=case.description,
                created_by_user_id=case.created_by_user_id,
                created_at=created,
            ),
        )
        self._session.flush()
        return case

    def update_case(self, case: LegalCaseRecord) -> LegalCaseRecord:
        row = self._session.get(LegalCaseModel, case.id)
        if row is None:
            raise LookupError(case.id)
        row.title = case.title
        row.description = case.description
        self._session.flush()
        return self._case(row)

    def delete_case(self, case_id: str) -> None:
        self._session.execute(
            delete(LegalCaseReadModel).where(LegalCaseReadModel.case_id == case_id),
        )
        self._session.execute(
            delete(LegalCaseAttachmentModel).where(LegalCaseAttachmentModel.case_id == case_id),
        )
        self._session.execute(
            delete(LegalCaseMessageModel).where(LegalCaseMessageModel.case_id == case_id),
        )
        row = self._session.get(LegalCaseModel, case_id)
        if row is not None:
            self._session.delete(row)
            self._session.flush()

    def list_attachments_for_cases(self, case_ids: list[str]) -> list[LegalCaseAttachmentRecord]:
        if not case_ids:
            return []
        rows = self._session.execute(
            select(LegalCaseAttachmentModel).where(
                LegalCaseAttachmentModel.case_id.in_(case_ids),
                LegalCaseAttachmentModel.message_id.is_(None),
            ),
        ).scalars().all()
        return [self._attachment(row) for row in rows]

    def replace_attachments(
        self,
        case_id: str,
        attachments: list[LegalCaseAttachmentRecord],
    ) -> None:
        self._session.execute(
            delete(LegalCaseAttachmentModel).where(
                LegalCaseAttachmentModel.case_id == case_id,
                LegalCaseAttachmentModel.message_id.is_(None),
            ),
        )
        for item in attachments:
            self._session.add(
                LegalCaseAttachmentModel(
                    id=item.id or str(uuid4()),
                    case_id=case_id,
                    message_id=None,
                    kind=item.kind,
                    name=item.name,
                    url=item.url,
                ),
            )
        self._session.flush()

    def list_messages(self, case_id: str) -> list[LegalCaseMessageRecord]:
        rows = self._session.execute(
            select(LegalCaseMessageModel)
            .where(LegalCaseMessageModel.case_id == case_id)
            .order_by(LegalCaseMessageModel.created_at.asc()),
        ).scalars().all()
        if not rows:
            return []
        message_ids = [row.id for row in rows]
        attachment_rows = self._session.execute(
            select(LegalCaseAttachmentModel).where(
                LegalCaseAttachmentModel.message_id.in_(message_ids),
            ),
        ).scalars().all()
        by_message: dict[str, list[LegalCaseAttachmentRecord]] = {message_id: [] for message_id in message_ids}
        for row in attachment_rows:
            if row.message_id:
                by_message.setdefault(row.message_id, []).append(self._attachment(row))
        return [
            self._message(row, tuple(by_message.get(row.id, [])))
            for row in rows
        ]

    def add_message(self, message: LegalCaseMessageRecord) -> LegalCaseMessageRecord:
        created = datetime.fromisoformat(message.created_at.replace("Z", "+00:00"))
        self._session.add(
            LegalCaseMessageModel(
                id=message.id,
                case_id=message.case_id,
                author_user_id=message.author_user_id,
                author_name=message.author_name,
                body=message.body,
                from_legal=message.from_legal,
                audio_url=message.audio_url,
                audio_duration_ms=message.audio_duration_ms,
                created_at=created,
            ),
        )
        for item in message.attachments:
            self._session.add(
                LegalCaseAttachmentModel(
                    id=item.id or str(uuid4()),
                    case_id=message.case_id,
                    message_id=message.id,
                    kind=item.kind,
                    name=item.name,
                    url=item.url,
                ),
            )
        self._session.flush()
        return message

    def list_latest_messages(self, case_ids: list[str]) -> dict[str, LegalCaseMessageRecord]:
        if not case_ids:
            return {}
        rows = self._session.execute(
            select(LegalCaseMessageModel)
            .where(LegalCaseMessageModel.case_id.in_(case_ids))
            .order_by(LegalCaseMessageModel.created_at.desc()),
        ).scalars().all()
        latest: dict[str, LegalCaseMessageRecord] = {}
        for row in rows:
            if row.case_id in latest:
                continue
            latest[row.case_id] = self._message(row)
        return latest

    def list_last_seen_at(self, user_id: str, case_ids: list[str]) -> dict[str, str]:
        if not case_ids:
            return {}
        rows = self._session.execute(
            select(LegalCaseReadModel).where(
                LegalCaseReadModel.user_id == user_id,
                LegalCaseReadModel.case_id.in_(case_ids),
            ),
        ).scalars().all()
        out: dict[str, str] = {}
        for row in rows:
            seen = row.last_seen_at
            if seen.tzinfo is None:
                seen = seen.replace(tzinfo=timezone.utc)
            out[row.case_id] = seen.isoformat().replace("+00:00", "Z")
        return out

    def mark_case_seen(self, user_id: str, case_id: str) -> str:
        now = datetime.now(timezone.utc)
        row = self._session.get(LegalCaseReadModel, (user_id, case_id))
        if row is None:
            self._session.add(
                LegalCaseReadModel(user_id=user_id, case_id=case_id, last_seen_at=now),
            )
        else:
            row.last_seen_at = now
        self._session.flush()
        return now.isoformat().replace("+00:00", "Z")

    def _case(self, row: LegalCaseModel) -> LegalCaseRecord:
        created = row.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return LegalCaseRecord(
            id=row.id,
            client_id=row.client_id,
            title=row.title,
            description=row.description,
            created_at=created.isoformat().replace("+00:00", "Z"),
            created_by_user_id=row.created_by_user_id,
        )

    def _attachment(self, row: LegalCaseAttachmentModel) -> LegalCaseAttachmentRecord:
        return LegalCaseAttachmentRecord(
            id=row.id,
            case_id=row.case_id,
            kind=row.kind,
            name=row.name,
            url=row.url,
            message_id=row.message_id,
        )

    def _message(
        self,
        row: LegalCaseMessageModel,
        attachments: tuple[LegalCaseAttachmentRecord, ...] = (),
    ) -> LegalCaseMessageRecord:
        created = row.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return LegalCaseMessageRecord(
            id=row.id,
            case_id=row.case_id,
            author_user_id=row.author_user_id,
            author_name=row.author_name,
            body=row.body,
            from_legal=bool(row.from_legal),
            created_at=created.isoformat().replace("+00:00", "Z"),
            attachments=attachments,
            audio_url=getattr(row, "audio_url", None),
            audio_duration_ms=getattr(row, "audio_duration_ms", None),
        )
