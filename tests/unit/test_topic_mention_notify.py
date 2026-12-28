"""Mention notices email the tagged person on every opinion."""

from unittest.mock import MagicMock, patch

import app.services.topic_notification_email as topic_mail
from app.domain.email_templates import TEMPLATE_TOPIC_MENTION
from app.domain.topics import TopicRecord


def _topic() -> TopicRecord:
    return TopicRecord(
        id="topic-1",
        title="Ascensor",
        description="No sube.",
        category_key="maintenance",
        attachment_name="",
        decision="¿Reparamos?",
        status_id=2,
        priority_id=2,
        client_id="client-1",
    )


def test_notify_topic_mentions_emails_the_tagged_person() -> None:
    jorge = MagicMock()
    jorge.id = "jorge"
    jorge.full_name = "Don Jorge Pérez"
    jorge.email = "jorge@example.com"
    jorge.client_id = "client-1"
    jorge.account_closed_at = None
    resident = MagicMock()
    resident.id = "resident"
    resident.full_name = "Don Jorge Pérez"
    resident.email = "resident@example.com"
    resident.client_id = "client-1"
    resident.account_closed_at = None
    access = MagicMock()
    access.list_users.return_value = [jorge, resident]
    access.get_user.return_value = jorge
    mailer = MagicMock()
    mailer.send_by_key.return_value = True

    with (
        patch.object(topic_mail, "SqlAccessRepository", return_value=access),
        patch(
            "app.services.opinion_mention_people.list_opinion_mention_people",
            return_value=[jorge],
        ),
        patch.object(topic_mail, "_add_in_app_notices", return_value=1) as notices,
        patch.object(
            topic_mail,
            "_smtp_and_mailer",
            return_value=(MagicMock(), "https://tucomite.cl", "https://tucomite.cl/logo-email.png", mailer),
        ),
        patch.object(topic_mail, "_building_name", return_value="Edificio Norte"),
    ):
        sent = topic_mail.notify_topic_mentions(
            MagicMock(),
            topic=_topic(),
            author_id="ana",
            author_name="Ana",
            client_id="client-1",
            opinion_body="Necesito la opinión de @don jorge",
        )

    assert sent == 2
    assert notices.call_args.kwargs["kind"] == "topic_mention"
    assert notices.call_args.kwargs["user_ids"] == ["jorge"]
    assert mailer.send_by_key.call_args.kwargs["template_key"] == TEMPLATE_TOPIC_MENTION
    assert mailer.send_by_key.call_args.kwargs["to_email"] == "jorge@example.com"
    assert "don jorge" in mailer.send_by_key.call_args.kwargs["opinion_body"]
