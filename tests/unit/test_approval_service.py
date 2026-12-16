"""Unit tests for multifamily approval listing."""

from app.domain.approvals import ApprovalRecord
from app.services.approval_service import ApprovalService


class _FakeRepo:
    def __init__(self, items: list[ApprovalRecord]) -> None:
        self._items = items

    def list_for_client(self, client_id: str) -> list[ApprovalRecord]:
        return [item for item in self._items if item.client_id == client_id]


def test_list_for_client_filters_by_building() -> None:
    row = ApprovalRecord(
        approval_id="a1",
        client_id="c1",
        category_id="price",
        title="Renovación",
        description="Oferta",
        created_at="2026-12-16T12:00:00",
        updated_at="2026-12-16T12:00:00",
    )
    other = ApprovalRecord(
        approval_id="a2",
        client_id="c2",
        category_id="expense",
        title="Gasto",
        description="",
        created_at="2026-12-16T12:00:00",
        updated_at="2026-12-16T12:00:00",
    )
    service = ApprovalService(_FakeRepo([row, other]))
    items = service.list_for_client("c1")
    assert [item.approval_id for item in items] == ["a1"]
    assert items[0].category_id == "price"
