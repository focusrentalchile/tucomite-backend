"""Committee seat count includes pending invites and never drops below 3."""

from datetime import datetime, timedelta, timezone

from app.domain.committee import counted_committee_seats
from app.domain.email_templates import EMAIL_TEMPLATE_KEYS, TEMPLATE_INVITATION_REMINDER
from app.services.email_template_defaults import DEFAULT_TEMPLATES
from app.services.invitation_reminder_service import reminder_due


def test_counted_seats_include_pending_invites_and_floor_of_three() -> None:
    assert counted_committee_seats(2, 0) == 3
    assert counted_committee_seats(2, 1) == 3
    assert counted_committee_seats(2, 2) == 4
    assert counted_committee_seats(4, 1) == 5


def test_invitation_reminder_waits_and_then_repeats() -> None:
    sent = datetime(2026, 12, 1, tzinfo=timezone.utc)
    assert reminder_due(sent_at=sent, reminder_times=[], now=sent + timedelta(days=1)) is False
    assert reminder_due(sent_at=sent, reminder_times=[], now=sent + timedelta(days=2)) is True
    first = sent + timedelta(days=2)
    assert reminder_due(sent_at=sent, reminder_times=[first], now=first + timedelta(days=6)) is False
    assert reminder_due(sent_at=sent, reminder_times=[first], now=first + timedelta(days=7)) is True
    assert (
        reminder_due(
            sent_at=sent,
            reminder_times=[first, first, first],
            now=first + timedelta(days=30),
        )
        is False
    )


def test_invitation_reminder_template_is_registered() -> None:
    assert TEMPLATE_INVITATION_REMINDER in EMAIL_TEMPLATE_KEYS
    defaults = DEFAULT_TEMPLATES[TEMPLATE_INVITATION_REMINDER]
    assert "sigue pendiente" in defaults["subject"]
    assert "No se te olvide" in defaults["html_body"]
    assert "{{invite_url}}" in defaults["html_body"]
    assert "email-shell-v3" in defaults["html_body"]
