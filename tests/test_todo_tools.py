from pycode.core.context import SessionContext
from pycode.tools.todo_tools import TodoInput, _update_todos


def _ctx(tmp_path):
    return SessionContext(workspace=tmp_path)


def test_update_and_render(tmp_path):
    ctx = _ctx(tmp_path)
    out = _update_todos(ctx, [
        TodoInput(content="Read calc.py", status="completed"),
        TodoInput(content="Add divide()", status="in_progress"),
        TodoInput(content="Write tests", status="pending"),
    ])
    assert out == "[x] Read calc.py\n[>] Add divide()\n[ ] Write tests\n(1/3 done)"
    assert len(ctx.todos) == 3


def test_rejects_two_in_progress(tmp_path):
    ctx = _ctx(tmp_path)
    out = _update_todos(ctx, [
        TodoInput(content="A", status="in_progress"),
        TodoInput(content="B", status="in_progress"),
    ])
    assert "only one task" in out
    assert ctx.todos == []  # list unchanged


def test_rejects_too_many(tmp_path):
    ctx = _ctx(tmp_path)
    items = [TodoInput(content=f"Task {i}", status="pending") for i in range(21)]
    assert "20 items or fewer" in _update_todos(ctx, items)


def test_blank_items_are_dropped(tmp_path):
    ctx = _ctx(tmp_path)
    _update_todos(ctx, [
        TodoInput(content="Real task", status="pending"),
        TodoInput(content="   ", status="pending"),
    ])
    assert [t.content for t in ctx.todos] == ["Real task"]


def test_empty_list_clears_todos(tmp_path):
    ctx = _ctx(tmp_path)
    _update_todos(ctx, [TodoInput(content="A", status="pending")])
    assert _update_todos(ctx, []) == "No to-dos."