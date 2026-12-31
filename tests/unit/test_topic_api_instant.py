"""UTC instants leave the topics API with a timezone marker."""

from app.api.v1.endpoints.topics import _api_instant


def test_api_instant_marks_naive_utc() -> None:
    assert _api_instant("2026-12-31T03:38:00") == "2026-12-31T03:38:00Z"


def test_api_instant_keeps_existing_zone() -> None:
    assert _api_instant("2026-12-31T03:38:00Z") == "2026-12-31T03:38:00Z"
    assert _api_instant("2026-12-31T00:38:00-03:00") == "2026-12-31T00:38:00-03:00"
