"""To-do tool: the team's visible checklist, like Claude Code's TodoWrite.

The agent always sends the WHOLE list. Simple for the model, and the
terminal UI reads the same list from SessionContext to show progress.
"""
from __future__ import annotations

from typing import Literal

from agents import RunContextWrapper, function_tool
from pydantic import BaseModel, Field

from pycode.core.context import SessionContext, TodoItem

MAX_TODOS = 20
ICONS = {"pending": "[ ]", "in_progress": "[>]", "completed": "[x]"}


class TodoInput(BaseModel):
    """One to-do as the model sends it."""
    content: str = Field(description="Short task, e.g. 'Write tests for calc.add'")
    status: Literal["pending", "in_progress", "completed"]


def render_todos(todos: list[TodoItem]) -> str:
    """Plain-text checklist, used for the model's reply and the terminal."""
    if not todos:
        return "No to-dos."
    done = sum(t.status == "completed" for t in todos)
    lines = [f"{ICONS[t.status]} {t.content}" for t in todos]
    return "\n".join(lines) + f"\n({done}/{len(todos)} done)"


def _update_todos(ctx: SessionContext, todos: list[TodoInput]) -> str:
    if len(todos) > MAX_TODOS:
        return f"Error: keep the list to {MAX_TODOS} items or fewer."
    if sum(t.status == "in_progress" for t in todos) > 1:
        return "Error: only one task can be in_progress at a time."
    ctx.todos = [
        TodoItem(content=t.content.strip(), status=t.status)
        for t in todos
        if t.content.strip()  # drop blank items
    ]
    return render_todos(ctx.todos)


@function_tool
def update_todos(ctx: RunContextWrapper[SessionContext], todos: list[TodoInput]) -> str:
    """Replace the whole to-do list. Mark a task in_progress before starting it and completed when done."""
    return _update_todos(ctx.context, todos)


TODO_TOOLS = [update_todos]