"""Multifamily Temas categories (no voting) — same ids as approval categories."""

from __future__ import annotations

from app.models.approval_categories import (
    COLLECTION_APPROVAL_CATEGORY_ID,
    EXPENSE_APPROVAL_CATEGORY_ID,
    MAINTENANCE_APPROVAL_CATEGORY_ID,
    PRICE_APPROVAL_CATEGORY_ID,
    ROTATION_APPROVAL_CATEGORY_ID,
)

# Stable category_id values stored in topics.category_key for multifamily buildings.
MULTIFAMILY_TOPIC_CATEGORY_IDS: frozenset[str] = frozenset(
    {
        PRICE_APPROVAL_CATEGORY_ID,
        EXPENSE_APPROVAL_CATEGORY_ID,
        COLLECTION_APPROVAL_CATEGORY_ID,
        ROTATION_APPROVAL_CATEGORY_ID,
        MAINTENANCE_APPROVAL_CATEGORY_ID,
    },
)

MULTIFAMILY_ONLY_CATEGORY_IDS: frozenset[str] = MULTIFAMILY_TOPIC_CATEGORY_IDS - {
    MAINTENANCE_APPROVAL_CATEGORY_ID,
}


def is_multifamily_topic_category(category_id: str) -> bool:
    """True when the id is Precio, Gasto, Cobranza, Rotación, or Mantención."""
    return (category_id or "").strip().casefold() in MULTIFAMILY_TOPIC_CATEGORY_IDS
