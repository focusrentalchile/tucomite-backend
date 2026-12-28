"""Unit tests for @mention matching in topic opinions."""

from app.domain.email_templates import EMAIL_TEMPLATE_KEYS, TEMPLATE_TOPIC_MENTION
from app.domain.opinion_mentions import mentioned_user_ids
from app.services.email_template_defaults import DEFAULT_TEMPLATES


PEOPLE = [
    ("u-jorge", "Don Jorge Pérez"),
    ("u-ana", "Ana Soto"),
    ("u-dona", "Dona Luz"),
]


def test_full_name_mention_matches_case_insensitively() -> None:
    assert mentioned_user_ids("Hola @don jorge pérez, ¿qué opinas?", PEOPLE) == ["u-jorge"]


def test_unique_prefix_mention_matches_partial_name() -> None:
    assert mentioned_user_ids("Necesito la opinión de @don jorge", PEOPLE) == ["u-jorge"]


def test_ambiguous_prefix_does_not_guess() -> None:
    people = [("a", "Don Jorge Pérez"), ("b", "Don Jorge Soto")]
    assert mentioned_user_ids("Hola @don jorge", people) == []


def test_author_style_at_without_known_person_is_ignored() -> None:
    assert mentioned_user_ids("correo@tucomite.cl", PEOPLE) == []
    assert mentioned_user_ids("sin menciones", PEOPLE) == []


def test_topic_mention_template_is_registered() -> None:
    assert TEMPLATE_TOPIC_MENTION == "topic_mention"
    assert TEMPLATE_TOPIC_MENTION in EMAIL_TEMPLATE_KEYS
    defaults = DEFAULT_TEMPLATES[TEMPLATE_TOPIC_MENTION]
    assert "{{opinion_body}}" in defaults["html_body"]
    assert "Solicitaron tu opinión" in defaults["html_body"]
    assert "email-shell-v3" in defaults["html_body"]
    assert all("email-shell-v3" in item["html_body"] for item in DEFAULT_TEMPLATES.values())
