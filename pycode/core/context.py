"""Session state shared by the REPL, the agents and every tool.

The Agents SDK passes this object to tools as RunContextWrapper[SessionContext].
It stays local: none of it is sent to the model, so it costs no tokens.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Literal

TodoStatus = Literal["pending", "in_progress", "completed"]

if TYPE_CHECKING:
    from pycode.tools.sandbox import Sandbox

@dataclass
class TodoItem:
    content: str
    status: TodoStatus = "pending"


class PermissionMode(str, Enum):
    ASK = "ask"    # ask before every write, edit and run (default, like Claude Code)
    AUTO = "auto"  # /auto: no prompts; code still runs only inside Docker


@dataclass
class SessionContext:
    workspace: Path
    permission_mode: PermissionMode = PermissionMode.ASK
    always_allowed: set[str] = field(default_factory=set)  # tools approved with "always"
    todos: list[TodoItem] = field(default_factory=list)
    sandbox: Sandbox | None = None  # the Docker sandbox for this session
    fix_rounds: int = 0              # test-fix rounds used in the current task

    def __post_init__(self) -> None:
        self.workspace = Path(self.workspace).resolve()
        if not self.workspace.is_dir():
            raise ValueError(f"Project folder does not exist: {self.workspace}")

    def resolve_path(self, path: str) -> Path:
        """Turn a path the agent gives into an absolute path INSIDE the workspace.

        Blocks '../' tricks and absolute paths like C:/Windows, so an agent
        can never read or write files outside your project folder.
        """
        candidate = (self.workspace / path).resolve()
        if not candidate.is_relative_to(self.workspace):
            raise PermissionError(f"'{path}' is outside the project folder")
        return candidate

    def relative(self, path: Path) -> str:
        """Short path for messages to the model (fewer tokens than a full path)."""
        return path.relative_to(self.workspace).as_posix()