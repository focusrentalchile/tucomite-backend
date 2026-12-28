"""Multifamily Temas categories (no voting) — same ids as approval categories."""

from __future__ import annotations

import uuid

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
        "infrastructure",
        "repairs",
        "commercial",
        "improvement",
    },
)

MULTIFAMILY_ONLY_CATEGORY_IDS: frozenset[str] = MULTIFAMILY_TOPIC_CATEGORY_IDS - {
    MAINTENANCE_APPROVAL_CATEGORY_ID,
}


# Building-defined categories use "mf_" + 32 hex chars so they fit approvals.category_id (36).
CUSTOM_CATEGORY_PREFIX = "mf_"
_CUSTOM_CATEGORY_LENGTH = len(CUSTOM_CATEGORY_PREFIX) + 32


def new_custom_category_id() -> str:
    """Return a fresh id for a building-defined multifamily category."""
    return f"{CUSTOM_CATEGORY_PREFIX}{uuid.uuid4().hex}"


def is_custom_multifamily_category(category_id: str) -> bool:
    """True when the id has the shape of a building-defined category."""
    cleaned = (category_id or "").strip().casefold()
    return cleaned.startswith(CUSTOM_CATEGORY_PREFIX) and len(cleaned) == _CUSTOM_CATEGORY_LENGTH


def can_delete_multifamily_topic(topic, *, actor_user_id: str, owner_user_id: str | None) -> bool:
    """The Owner deletes any Tema; everyone else only the Temas they created."""
    if owner_user_id and actor_user_id == owner_user_id:
        return True
    creator = getattr(topic, "created_by_user_id", None)
    return bool(creator) and creator == actor_user_id


def is_multifamily_topic_category(category_id: str) -> bool:
    """True for Precio, Gasto, Cobranza, Rotación, Mantención, or a building-defined category."""
    cleaned = (category_id or "").strip().casefold()
    return cleaned in MULTIFAMILY_TOPIC_CATEGORY_IDS or is_custom_multifamily_category(cleaned)


def topic_is_multifamily(client_type: str | None, category_key: str | None = None) -> bool:
    """True when this Tema follows the multifamily flow.

    Mantención exists on residential and multifamily buildings, so a known
    building type decides. Category is only a fallback when the type is missing.
    """
    kind = (client_type or "").strip().casefold()
    if kind:
        return kind == "multifamily"
    cleaned = (category_key or "").strip().casefold()
    if cleaned == MAINTENANCE_APPROVAL_CATEGORY_ID:
        return False
    return is_multifamily_topic_category(cleaned)
