"""Administrator and assistant share Gestión tasks assigned to either role."""

from types import SimpleNamespace

from app.api.v1.endpoints.management import _filter_tasks_for_admin_assistant, _task_response


def test_filter_tasks_for_admin_assistant_keeps_administrator_and_assistant_assignees(
    monkeypatch,
) -> None:
    tasks = [
        SimpleNamespace(id="1", client_id="c1", assignee_user_id="admin-1"),
        SimpleNamespace(id="2", client_id="c1", assignee_user_id="caretaker-1"),
        SimpleNamespace(id="3", client_id="c1", assignee_user_id=None),
        SimpleNamespace(id="4", client_id="c2", assignee_user_id="admin-2"),
        SimpleNamespace(id="5", client_id="c1", assignee_user_id="assistant-1"),
    ]

    def fake_inbox(_db, client_id):
        if client_id == "c1":
            return {"admin-1", "assistant-1"}
        return {"admin-2"}

    monkeypatch.setattr(
        "app.api.v1.endpoints.management._shared_inbox_user_ids_for_client",
        fake_inbox,
    )
    filtered = _filter_tasks_for_admin_assistant(object(), tasks)
    assert [item.id for item in filtered] == ["1", "4", "5"]


def test_management_task_response_names_who_must_do_the_work() -> None:
    ticket = SimpleNamespace(
        id="t1",
        client_id="c1",
        client_name="Cliente de prueba",
        created_by_user_id="owner",
        created_by_name="Dueño",
        subject="Reparar bomba",
        status="todo",
        priority_id=2,
        due_date=None,
        assignee_user_id="assistant-1",
        topic_id="topic-1",
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
        messages=[],
        attachments=[],
    )
    payload = _task_response(
        ticket,
        assignee_name="Karla Asistente",
        assignee_role_key="admin_assistant",
    )
    assert payload.assignee_name == "Karla Asistente"
    assert payload.assignee_role_key == "admin_assistant"
