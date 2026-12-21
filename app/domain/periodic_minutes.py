"""Period rules, codes, and labels for multifamily monthly and annual minutes."""

from __future__ import annotations

from datetime import date

KIND_MONTHLY = "monthly"
KIND_ANNUAL = "annual"
# Catch-up window: if the scheduler was down on the 1st, still issue the minutes this week.
GENERATION_WINDOW_DAYS = 7

MONTH_NAMES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def previous_month(today: date) -> tuple[int, int]:
    """(year, month) of the month that ended before ``today``'s month."""
    if today.month == 1:
        return today.year - 1, 12
    return today.year, today.month - 1


def month_bounds(year: int, month: int) -> tuple[date, date]:
    """First day of the month and first day of the next month."""
    start = date(year, month, 1)
    end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return start, end


def year_bounds(year: int) -> tuple[date, date]:
    """First day of the year and first day of the next year."""
    return date(year, 1, 1), date(year + 1, 1, 1)


def monthly_key(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def annual_key(year: int) -> str:
    return f"{year:04d}"


def monthly_code(year: int, month: int, number: int) -> str:
    """Stable document code, e.g. MF-M-202612-007."""
    return f"MF-M-{year:04d}{month:02d}-{number:03d}"


def annual_code(year: int, number: int) -> str:
    """Stable annual document code, e.g. MF-Y-2026-008."""
    return f"MF-Y-{year:04d}-{number:03d}"


def monthly_title(year: int, month: int) -> str:
    """User-facing Spanish title."""
    return f"Acta mensual de {MONTH_NAMES[month - 1]} de {year}"


def annual_title(year: int) -> str:
    """User-facing Spanish title."""
    return f"Acta anual {year}"


def month_label(year: int, month: int) -> str:
    name = MONTH_NAMES[month - 1]
    return f"{name[0].upper()}{name[1:]} {year}"


def within_generation_window(today: date) -> bool:
    """Minutes are issued on the 1st; later days of the first week only catch up."""
    return 1 <= today.day <= GENERATION_WINDOW_DAYS
