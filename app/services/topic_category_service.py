"""Building-defined multifamily topic categories with nested subcategories."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.multifamily_topics import new_custom_category_id
from app.models.recurring_topics import RecurringTopicModel
from app.models.topic_categories import TopicCategoryModel, TopicSubcategoryModel
from app.models.topics import TopicModel

# Legacy ids (maintenance, expense, rotation, collection) stay so existing Temas keep their category.
DEFAULT_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("infrastructure", "Infraestructura"),
    ("repairs", "Reparaciones"),
    ("maintenance", "Mantenciones"),
    ("expense", "Gasto"),
    ("rotation", "Rotación"),
    ("collection", "Cobranza"),
    ("commercial", "Comercial"),
    ("improvement", "Mejora"),
)

RETIRED_DEFAULT_CATEGORIES: tuple[tuple[str, str], ...] = (("price", "Precio"),)
RENAMED_DEFAULT_CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("maintenance", "Mantención", "Mantenciones"),
)


class TopicCategoryNotFound(Exception):
    """Raised when the category does not exist in the building."""


class TopicSubcategoryNotFound(Exception):
    """Raised when the subcategory does not exist in the building."""


class DuplicateCategoryName(Exception):
    """Raised when another active item already uses the same name."""


class CategoryInUse(Exception):
    """Raised when deleting a category or subcategory that Temas still use."""


class InvalidCategoryName(Exception):
    """Raised when the name is empty after trimming."""


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _clean_name(name: str) -> str:
    cleaned = " ".join((name or "").split())[:80]
    if not cleaned:
        raise InvalidCategoryName()
    return cleaned


class TopicCategoryService:
    """CRUD for categories and subcategories of one multifamily building."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def ensure_defaults(self, client_id: str) -> None:
        """Add default categories the building never had (deleted ones stay deleted)."""
        rows = self._db.scalars(
            select(TopicCategoryModel).where(TopicCategoryModel.client_id == client_id),
        ).all()
        known_ids = {row.category_id for row in rows}
        active_names = {row.name.casefold() for row in rows if row.deleted_at is None}
        missing = [
            (order, category_id, name)
            for order, (category_id, name) in enumerate(DEFAULT_CATEGORIES)
            if category_id not in known_ids and name.casefold() not in active_names
        ]
        if not missing:
            return
        now = _now()
        for order, category_id, name in missing:
            self._db.add(
                TopicCategoryModel(
                    client_id=client_id,
                    category_id=category_id,
                    name=name,
                    sort_order=order,
                    created_at=now,
                    updated_at=now,
                ),
            )
        self._db.commit()

    def migrate_default_catalog(self) -> None:
        """Rename and retire old defaults in every building that still has them untouched."""
        now = _now()
        for category_id, old_name, new_name in RENAMED_DEFAULT_CATEGORIES:
            for row in self._db.scalars(
                select(TopicCategoryModel).where(
                    TopicCategoryModel.category_id == category_id,
                    TopicCategoryModel.name == old_name,
                    TopicCategoryModel.deleted_at.is_(None),
                ),
            ).all():
                row.name = new_name
                row.updated_at = now
        for category_id, name in RETIRED_DEFAULT_CATEGORIES:
            for row in self._db.scalars(
                select(TopicCategoryModel).where(
                    TopicCategoryModel.category_id == category_id,
                    TopicCategoryModel.name == name,
                    TopicCategoryModel.deleted_at.is_(None),
                ),
            ).all():
                if not self._category_in_use(row.client_id, category_id):
                    row.deleted_at = now
        self._db.commit()
        client_ids = self._db.scalars(select(TopicCategoryModel.client_id).distinct()).all()
        for client_id in client_ids:
            self.ensure_defaults(client_id)

    def _category_in_use(self, client_id: str, category_id: str) -> bool:
        topics_using = self._db.scalar(
            select(func.count()).select_from(TopicModel).where(
                TopicModel.client_id == client_id,
                TopicModel.category_key == category_id,
                TopicModel.deleted_at.is_(None),
            ),
        )
        rules_using = self._db.scalar(
            select(func.count()).select_from(RecurringTopicModel).where(
                RecurringTopicModel.client_id == client_id,
                RecurringTopicModel.category_id == category_id,
                RecurringTopicModel.deleted_at.is_(None),
            ),
        )
        return bool(topics_using or rules_using)

    def list_for_client(self, client_id: str) -> list[dict]:
        """Active categories with their active subcategories, in display order."""
        self.ensure_defaults(client_id)
        categories = self._db.scalars(
            select(TopicCategoryModel)
            .where(
                TopicCategoryModel.client_id == client_id,
                TopicCategoryModel.deleted_at.is_(None),
            )
            .order_by(TopicCategoryModel.sort_order, TopicCategoryModel.created_at),
        ).all()
        subcategories = self._db.scalars(
            select(TopicSubcategoryModel)
            .where(
                TopicSubcategoryModel.client_id == client_id,
                TopicSubcategoryModel.deleted_at.is_(None),
            )
            .order_by(TopicSubcategoryModel.name),
        ).all()
        by_category: dict[str, list[dict]] = {}
        for item in subcategories:
            by_category.setdefault(item.category_id, []).append(
                {"subcategory_id": item.subcategory_id, "name": item.name},
            )
        return [
            {
                "category_id": item.category_id,
                "name": item.name,
                "subcategories": by_category.get(item.category_id, []),
            }
            for item in categories
        ]

    def names_for_client(self, client_id: str) -> dict[str, str]:
        """Category id -> name, including deleted rows so old Temas keep a label."""
        rows = self._db.scalars(
            select(TopicCategoryModel).where(TopicCategoryModel.client_id == client_id),
        ).all()
        return {row.category_id: row.name for row in rows}

    def is_active_category(self, client_id: str, category_id: str) -> bool:
        """True when the building has this category and it is not deleted."""
        return self._active_category(client_id, category_id) is not None

    def subcategory_matches(self, client_id: str, category_id: str, subcategory_id: str) -> bool:
        """True when the subcategory is active and belongs to the category."""
        row = self._active_subcategory(client_id, subcategory_id)
        return row is not None and row.category_id == category_id

    def create_category(self, client_id: str, name: str) -> dict:
        self.ensure_defaults(client_id)
        cleaned = _clean_name(name)
        self._ensure_unique_category(client_id, cleaned)
        next_order = self._db.scalar(
            select(func.coalesce(func.max(TopicCategoryModel.sort_order), -1)).where(
                TopicCategoryModel.client_id == client_id,
            ),
        )
        now = _now()
        row = TopicCategoryModel(
            client_id=client_id,
            category_id=new_custom_category_id(),
            name=cleaned,
            sort_order=int(next_order) + 1,
            created_at=now,
            updated_at=now,
        )
        self._db.add(row)
        self._db.commit()
        return {"category_id": row.category_id, "name": row.name, "subcategories": []}

    def rename_category(self, client_id: str, category_id: str, name: str) -> None:
        row = self._active_category(client_id, category_id)
        if row is None:
            raise TopicCategoryNotFound()
        cleaned = _clean_name(name)
        self._ensure_unique_category(client_id, cleaned, skip_id=category_id)
        row.name = cleaned
        row.updated_at = _now()
        self._db.commit()

    def delete_category(self, client_id: str, category_id: str) -> None:
        row = self._active_category(client_id, category_id)
        if row is None:
            raise TopicCategoryNotFound()
        if self._category_in_use(client_id, category_id):
            raise CategoryInUse()
        now = _now()
        row.deleted_at = now
        for item in self._db.scalars(
            select(TopicSubcategoryModel).where(
                TopicSubcategoryModel.client_id == client_id,
                TopicSubcategoryModel.category_id == category_id,
                TopicSubcategoryModel.deleted_at.is_(None),
            ),
        ).all():
            item.deleted_at = now
        self._db.commit()

    def create_subcategory(self, client_id: str, category_id: str, name: str) -> dict:
        if self._active_category(client_id, category_id) is None:
            raise TopicCategoryNotFound()
        cleaned = _clean_name(name)
        self._ensure_unique_subcategory(client_id, category_id, cleaned)
        now = _now()
        row = TopicSubcategoryModel(
            subcategory_id=str(uuid.uuid4()),
            client_id=client_id,
            category_id=category_id,
            name=cleaned,
            created_at=now,
            updated_at=now,
        )
        self._db.add(row)
        self._db.commit()
        return {"subcategory_id": row.subcategory_id, "name": row.name}

    def rename_subcategory(self, client_id: str, subcategory_id: str, name: str) -> None:
        row = self._active_subcategory(client_id, subcategory_id)
        if row is None:
            raise TopicSubcategoryNotFound()
        cleaned = _clean_name(name)
        self._ensure_unique_subcategory(client_id, row.category_id, cleaned, skip_id=subcategory_id)
        row.name = cleaned
        row.updated_at = _now()
        self._db.commit()

    def delete_subcategory(self, client_id: str, subcategory_id: str) -> None:
        row = self._active_subcategory(client_id, subcategory_id)
        if row is None:
            raise TopicSubcategoryNotFound()
        topics_using = self._db.scalar(
            select(func.count()).select_from(TopicModel).where(
                TopicModel.client_id == client_id,
                TopicModel.subcategory_id == subcategory_id,
                TopicModel.deleted_at.is_(None),
            ),
        )
        if topics_using:
            raise CategoryInUse()
        row.deleted_at = _now()
        self._db.commit()

    def _active_category(self, client_id: str, category_id: str) -> TopicCategoryModel | None:
        self.ensure_defaults(client_id)
        return self._db.scalar(
            select(TopicCategoryModel).where(
                TopicCategoryModel.client_id == client_id,
                TopicCategoryModel.category_id == (category_id or "").strip().casefold(),
                TopicCategoryModel.deleted_at.is_(None),
            ),
        )

    def _active_subcategory(self, client_id: str, subcategory_id: str) -> TopicSubcategoryModel | None:
        return self._db.scalar(
            select(TopicSubcategoryModel).where(
                TopicSubcategoryModel.client_id == client_id,
                TopicSubcategoryModel.subcategory_id == (subcategory_id or "").strip(),
                TopicSubcategoryModel.deleted_at.is_(None),
            ),
        )

    def _ensure_unique_category(self, client_id: str, name: str, skip_id: str | None = None) -> None:
        rows = self._db.scalars(
            select(TopicCategoryModel).where(
                TopicCategoryModel.client_id == client_id,
                TopicCategoryModel.deleted_at.is_(None),
            ),
        ).all()
        if any(row.name.casefold() == name.casefold() and row.category_id != skip_id for row in rows):
            raise DuplicateCategoryName()

    def _ensure_unique_subcategory(
        self,
        client_id: str,
        category_id: str,
        name: str,
        skip_id: str | None = None,
    ) -> None:
        rows = self._db.scalars(
            select(TopicSubcategoryModel).where(
                TopicSubcategoryModel.client_id == client_id,
                TopicSubcategoryModel.category_id == category_id,
                TopicSubcategoryModel.deleted_at.is_(None),
            ),
        ).all()
        if any(row.name.casefold() == name.casefold() and row.subcategory_id != skip_id for row in rows):
            raise DuplicateCategoryName()
