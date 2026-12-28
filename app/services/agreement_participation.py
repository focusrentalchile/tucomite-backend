"""Build acta backup lines for people who never joined or never answered."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.opinion_mentions import mentioned_user_ids
from app.domain.topics import TopicOpinionRecord
from app.models.invitation_reminders import InvitationReminderModel
from app.models.invitations import InvitationModel
from app.models.topic_mention_notices import TopicMentionNoticeModel
from app.repositories.committee_repository import SqlCommitteeRepository


def _stamp(value: datetime | None) -> str:
    if value is None:
        return "fecha no registrada"
    return value.strftime("%d/%m/%Y")


def participation_backup_notes(
    session: Session,
    *,
    client_id: str | None,
    topic_id: str,
    opinions: list[TopicOpinionRecord],
) -> list[str]:
    """Spanish acta lines: unaccepted invites, reminder emails, unanswered mentions."""
    if not client_id:
        return []
    notes: list[str] = []
    pending = SqlCommitteeRepository(session).list_pending_voter_invites(client_id)
    invites = {
        row.id: row
        for row in session.scalars(
            select(InvitationModel).where(InvitationModel.client_id == client_id),
        ).all()
    }
    for person in pending:
        invite = invites.get(person.invitation_id or "")
        sent = _stamp(invite.sent_at if invite is not None else None)
        line = (
            f"{person.full_name} ({person.email}) fue invitado al comité, cuenta como integrante "
            f"y nunca ingresó a la plataforma. La invitación se envió el {sent} al correo {person.email} "
            f"registrado en la plataforma y no hubo respuesta."
        )
        reminders = []
        if person.invitation_id:
            reminders = list(
                session.scalars(
                    select(InvitationReminderModel)
                    .where(InvitationReminderModel.invitation_id == person.invitation_id)
                    .order_by(InvitationReminderModel.sent_at),
                ).all(),
            )
        if reminders:
            dates = ", ".join(_stamp(item.sent_at) for item in reminders)
            line += f" Se enviaron recordatorios el {dates} al mismo correo."
        else:
            line += " No consta un recordatorio posterior a la invitación inicial."
        notes.append(line)

    opinion_authors = {item.author_id for item in opinions}
    mentions = session.scalars(
        select(TopicMentionNoticeModel)
        .where(TopicMentionNoticeModel.topic_id == topic_id)
        .order_by(TopicMentionNoticeModel.sent_at),
    ).all()
    logged_users: set[str] = set()
    for mention in mentions:
        logged_users.add(mention.user_id)
        if mention.user_id in opinion_authors:
            continue
        notes.append(
            f"El {_stamp(mention.sent_at)} se comentó en Opiniones sobre {mention.recipient_name} "
            f"y se envió un correo a {mention.email}. {mention.actor_name} pidió su opinión "
            f"y esa persona no respondió en el tema."
        )

    people = [(item.user_id, item.full_name) for item in pending]
    people.extend(
        (member.user_id, member.full_name)
        for member in SqlCommitteeRepository(session).list_voter_recipients(client_id)
    )
    by_id = {user_id: name for user_id, name in people}
    for opinion in opinions:
        for user_id in mentioned_user_ids(opinion.body or "", people):
            if user_id in opinion_authors or user_id in logged_users or user_id == opinion.author_id:
                continue
            logged_users.add(user_id)
            notes.append(
                f"En Opiniones, {opinion.author_name or 'un integrante'} mencionó a "
                f"{by_id.get(user_id, 'un integrante')} y esa persona no respondió en el tema."
            )
    return notes
