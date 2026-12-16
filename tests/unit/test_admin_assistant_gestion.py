"""Admin assistant shares the administrator Gestión inbox and is not assignable."""

from types import SimpleNamespace

from app.api.v1.endpoints.management import _filter_tasks_for_admin_assistant


def test_filter_tasks_for_admin_assistant_keeps_only_administrator_assignees(monkeypatch) -> None:
    tasks = [
        SimpleNamespace(id="1", client_id="c1", assignee_user_id="admin-1"),
        SimpleNamespace(id="2", client_id="c1", assignee_user_id="caretaker-1"),
        SimpleNamespace(id="3", client_id="c1", assignee_user_id=None),
        SimpleNamespace(id="4", client_id="c2", assignee_user_id="admin-2"),
    ]

    def fake_admins(_db, client_id):
        return {"admin-1"} if client_id == "c1" else {"admin-2"}

    monkeypatch.setattr(
        "app.api.v1.endpoints.management._administrator_user_ids_for_client",
        fake_admins,
    )
    filtered = _filter_tasks_for_admin_assistant(object(), tasks)
    assert [item.id for item in filtered] == ["1", "4"]
