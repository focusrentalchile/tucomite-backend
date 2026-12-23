"""Schedule rules for multifamily recurring topics."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone

MONTH_STEP: dict[str, int] = {
    "monthly": 1,
    "bimonthly": 2,
    "quarterly": 3,
    "semiannual": 6,
    "annual": 12,
}
FREQUENCIES = frozenset({"daily", "weekly", *MONTH_STEP})
MAX_CATCH_UP = 90


def chile_today() -> date:
    """Current calendar date in Chile."""
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("America/Santiago")).date()
    except Exception:
        return (datetime.now(timezone.utc) - timedelta(hours=3)).date()


def next_occurrence(
    after: date,
    frequency: str,
    *,
    weekday: int | None = None,
    month_day: int | None = None,
) -> date:
    """First scheduled date strictly after ``after``."""
    if frequency == "daily":
        return after + timedelta(days=1)
    if frequency == "weekly":
        target = 0 if weekday is None else int(weekday)
        delta = (target - after.weekday()) % 7
        if delta == 0:
            delta = 7
        return after + timedelta(days=delta)
    if frequency in MONTH_STEP:
        wanted = month_day or after.day
        year, month = _add_months(after.year, after.month, MONTH_STEP[frequency])
        return _month_date(year, month, wanted)
    raise ValueError("Unknown recurrence frequency.")


def occurrence_on_or_after(
    start: date,
    frequency: str,
    *,
    weekday: int | None = None,
    month_day: int | None = None,
) -> date:
    """First scheduled date on ``start`` or after it."""
    if frequency == "daily":
        return start
    if frequency == "weekly":
        target = start.weekday() if weekday is None else int(weekday)
        return start + timedelta(days=(target - start.weekday()) % 7)
    if frequency in MONTH_STEP:
        wanted = month_day or start.day
        candidate = _month_date(start.year, start.month, wanted)
        if candidate >= start:
            return candidate
        return next_occurrence(start, frequency, month_day=wanted)
    raise ValueError("Unknown recurrence frequency.")


def _add_months(year: int, month: int, step: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + step
    return total // 12, (total % 12) + 1


def _month_date(year: int, month: int, day: int) -> date:
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(max(1, day), last))


def due_date_for_occurrence(occurrence: date, offset_days: int) -> date:
    """Shift the original deadline by the same distance from its creation date."""
    return occurrence + timedelta(days=offset_days)
